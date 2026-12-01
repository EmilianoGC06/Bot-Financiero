"""Motor asíncrono del agente.

Estados: apagado → activo ⇄ en_pausa → apagado.
Mientras está activo, cada INTERVALO_REVISION_S segundos busca una vela diaria nueva y, si la hay,
ejecuta un ciclo: indicadores → MLP → asesor LLM → guardia de riesgo → cuenta Paper → almacén.
La orden decidida con la vela cerrada en t se ejecuta al precio de apertura de la vela en curso (t+1).
"""
from __future__ import annotations

import asyncio
import time
from typing import Callable

import numpy as np

from .ajustes import Ajustes
from .almacen import Almacen, CicloRepetido
from .alpaca import AlpacaPaper, BrokerNoDisponible
from .asesor_llm import AsesorCaido, AsesorOllama, ConsejoIlegible
from .cuenta_paper import FondosInsuficientes, comprar, vender_todo
from .esquemas import Orden, ReglasMercado, Senal
from .mercado import FuenteMEXC, FuenteNoDisponible, VelaVencida, partir
from .pronostico import PronosticoInvalido, indicadores
from .riesgo import evaluar
from .telegram import Telegram, TelegramCaido, redactar


class Motor:
    def __init__(self, aj: Ajustes, almacen: Almacen, fuente: FuenteMEXC, asesor: AsesorOllama, modelo,
                 marca_tiempo_ms: Callable[[], int] = lambda: time.time_ns() // 1_000_000,
                 telegram: Telegram | None = None, broker: AlpacaPaper | None = None):
        self.aj, self.almacen, self.fuente, self.asesor, self.modelo = aj, almacen, fuente, asesor, modelo
        self.telegram, self.broker = telegram, broker           # salidas opcionales: avisos y espejo en demo
        self.marca_tiempo_ms = marca_tiempo_ms
        self.estado = "apagado"
        self.cuenta = almacen.cuenta(aj.saldo_inicial)          # se recupera tras un reinicio
        previos = almacen.ciclos(1)
        self.ultimo: dict | None = previos[0] if previos else None   # tras un reinicio se muestra el último ciclo
        self._tarea: asyncio.Task | None = None
        self._turno = asyncio.Lock()
        self._reglas: ReglasMercado | None = None

    # ---------------- control ----------------
    def arrancar(self) -> str:
        if self.estado == "en_pausa":
            self.estado = "activo"
        elif self.estado == "apagado":
            self.estado = "activo"
            self._tarea = asyncio.get_running_loop().create_task(self._latido(), name="latido-agente")
        self.almacen.evento("info", "control", f"estado → {self.estado}")
        return self.estado

    def pausar(self) -> str:
        if self.estado == "activo":
            self.estado = "en_pausa"
            self.almacen.evento("info", "control", "estado → en_pausa")
        return self.estado

    async def apagar(self) -> str:
        self.estado = "apagado"
        if self._tarea:
            self._tarea.cancel()
            try:
                await self._tarea
            except asyncio.CancelledError:
                pass
            self._tarea = None
        self.almacen.evento("info", "control", "estado → apagado")
        return self.estado

    async def _latido(self) -> None:
        while self.estado != "apagado":
            if self.estado == "activo":
                try:
                    await self.evaluar()
                except Exception as e:                       # registrar y seguir: el latido no se cae
                    self.almacen.evento("error", "latido", f"{e.__class__.__name__}: {e}")
            await asyncio.sleep(self.aj.intervalo_revision_s)

    # ---------------- ciclo ----------------
    async def _reglas_par(self) -> ReglasMercado:
        if self._reglas is None:
            try:
                self._reglas = await self.fuente.reglas(self.aj.par)
            except FuenteNoDisponible as e:
                self.almacen.evento("aviso", "mercado", f"{e}; se usan reglas por defecto")
                return ReglasMercado()
        return self._reglas

    async def evaluar(self) -> dict:
        async with self._turno:                              # nunca dos ciclos a la vez
            return await self._evaluar()

    async def _evaluar(self) -> dict:
        aj, par = self.aj, self.aj.par
        try:
            velas = await self.fuente.historial(par, aj.temporalidad)
            cerradas, viva = partir(velas, self.marca_tiempo_ms(), aj.vela_vieja_h)
        except (FuenteNoDisponible, VelaVencida) as e:
            self.almacen.evento("error", "mercado", str(e))
            return {"resultado": "omitido", "detalle": str(e)}
        vela = cerradas[-1]
        if self.almacen.vela_registrada(par, vela.dia):
            return {"resultado": "vela ya evaluada", "vela": vela.dia}

        try:
            ind = indicadores(np.array([v.cierre for v in cerradas]))
            pron = self.modelo(ind["rezagos"])
        except PronosticoInvalido as e:
            self.almacen.evento("error", "pronostico", str(e))
            return {"resultado": "omitido", "detalle": str(e)}

        cuenta = self.cuenta.model_copy()
        if cuenta.dia_referencia != vela.dia:
            cuenta.dia_referencia, cuenta.patrimonio_referencia = vela.dia, cuenta.valor(vela.cierre)
        senal = Senal(par=par, vela=vela.dia, precio_cierre=vela.cierre, rend_1d=round(ind["rend_1d"], 5),
                      rend_7d=round(ind["rend_7d"], 5), rsi14=round(ind["rsi14"], 1),
                      volatilidad20=round(ind["volatilidad20"], 5), pronostico_1d=round(pron, 5),
                      exposicion_actual=round(cuenta.exposicion(vela.cierre), 3),
                      pnl_no_realizado=round(cuenta.pnl_abierto(vela.cierre), 4))

        consejo, crudo, demora = None, None, None
        try:
            consejo, crudo, demora = await self.asesor.aconsejar(senal)
        except AsesorCaido as e:
            self.almacen.evento("error", "llm", str(e))
        except ConsejoIlegible as e:
            self.almacen.evento("error", "llm", f"consejo rechazado: {e}")

        plan = evaluar(consejo, cuenta, vela.cierre, pron, aj)
        precio_ejec = viva.apertura if viva else vela.cierre
        orden, aprobado, motivo = None, plan.aprobado, plan.motivo
        try:
            if plan.accion == "compra":
                orden = comprar(cuenta, plan.monto_usdt, precio_ejec, await self._reglas_par(), aj.slippage, aj.comision, plan.motivo)
            elif plan.accion == "venta":
                orden = vender_todo(cuenta, precio_ejec, aj.slippage, aj.comision, plan.motivo)
        except FondosInsuficientes as e:
            self.almacen.evento("aviso", "riesgo", str(e))
            aprobado, motivo = False, str(e)

        registro = dict(par=par, vela=vela.dia, pronostico=pron, senal=senal.model_dump(),
                        consejo=consejo.model_dump() if consejo else None, respuesta_cruda=crudo, demora_s=demora,
                        plan=plan.accion if orden else "ninguna", aprobado=int(aprobado), motivo=motivo,
                        precio_valoracion=precio_ejec, patrimonio=cuenta.valor(precio_ejec))
        try:
            self.almacen.cerrar_ciclo(registro, orden, cuenta)
        except CicloRepetido as e:
            self.almacen.evento("aviso", "ciclo", str(e))
            return {"resultado": "vela ya evaluada", "vela": vela.dia}
        self.cuenta = cuenta
        self.ultimo = registro | {"orden": orden.model_dump() if orden else None}
        await self._publicar(registro, orden)                # el ciclo ya está guardado: un fallo aquí no lo deshace
        return {"resultado": "ciclo registrado", **self.ultimo}

    async def _publicar(self, registro: dict, orden: Orden | None) -> None:
        """Espeja la orden en Alpaca demo (si está activo) y avisa por Telegram. Nunca lanza."""
        espejo = None
        if orden and self.broker:
            try:
                espejo = await self.broker.espejar(orden)
            except BrokerNoDisponible as e:
                self.almacen.evento("error", "broker", str(e))
                espejo = f"⚠️ Alpaca demo: {e}"
        if self.telegram:
            texto = redactar(registro, orden, espejo, self.aj.telegram_solo_operaciones)
            if texto:
                try:
                    await self.telegram.enviar(texto)
                except TelegramCaido as e:
                    self.almacen.evento("aviso", "telegram", str(e))

    async def cerrar_salidas(self) -> None:
        for salida in (self.telegram, self.broker):
            if salida:
                await salida.cerrar()

    def foto(self) -> dict:
        precio = self.ultimo["precio_valoracion"] if self.ultimo else None
        if precio is None:
            curva = self.almacen.curva()
            patrimonio = curva[-1]["patrimonio"] if curva else self.cuenta.valor(0)
        else:
            patrimonio = self.cuenta.valor(precio)
        return {"estado": self.estado, "par": self.aj.par, "modo": self.aj.modo,
                "modelo": {"etiqueta": self.modelo.etiqueta, "meta": self.modelo.meta},
                "asesor": self.asesor.modelo, "salidas": {"telegram": self.telegram is not None, "broker": self.aj.broker},
                "cuenta": self.cuenta.model_dump(), "patrimonio": patrimonio,
                "saldo_inicial": self.aj.saldo_inicial,
                "limites": {"exposicion_tope": self.aj.exposicion_tope, "stop_loss": self.aj.stop_loss,
                            "perdida_dia_tope": self.aj.perdida_dia_tope, "vela_vieja_h": self.aj.vela_vieja_h,
                            "slippage": self.aj.slippage, "comision": self.aj.comision},
                "ultimo": self.ultimo}
