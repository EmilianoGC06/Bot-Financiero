"""Fuente de datos: API pública spot v3 de MEXC (asíncrona).

Solo lectura. Este módulo no conoce claves ni firma peticiones.
"""
from __future__ import annotations

import asyncio

import httpx

from .esquemas import ReglasMercado, Vela


class FuenteNoDisponible(RuntimeError):
    """MEXC no respondió, limitó las solicitudes o devolvió algo ilegible."""


class VelaVencida(RuntimeError):
    """La vela cerrada más reciente es demasiado antigua para decidir."""


class FuenteMEXC:
    def __init__(self, base: str, espera_s: float = 8.0, intentos: int = 3,
                 transporte: httpx.AsyncBaseTransport | None = None):
        self._cliente = httpx.AsyncClient(base_url=base, timeout=espera_s, transport=transporte)
        self._intentos = max(1, intentos)

    async def _pedir(self, ruta: str, **params):
        motivo = "sin detalle"
        for n in range(self._intentos):
            try:
                resp = await self._cliente.get(ruta, params=params)
            except httpx.TransportError as e:
                motivo = f"sin conexión ({e.__class__.__name__})"
            else:
                if resp.status_code == 429:
                    motivo = "límite de solicitudes (HTTP 429)"
                elif resp.is_success:
                    try:
                        return resp.json()
                    except ValueError:
                        motivo = "respuesta que no es JSON"
                        break
                else:
                    motivo = f"HTTP {resp.status_code}"
                    break
            if n < self._intentos - 1:
                await asyncio.sleep(0.5 * 2 ** n)
        raise FuenteNoDisponible(f"MEXC {ruta}: {motivo}")

    async def historial(self, par: str, temporalidad: str, cuantas: int = 90) -> list[Vela]:
        crudo = await self._pedir("/api/v3/klines", symbol=par, interval=temporalidad, limit=cuantas)
        try:
            velas = [Vela(abre_ms=int(k[0]), apertura=float(k[1]), maximo=float(k[2]), minimo=float(k[3]),
                          cierre=float(k[4]), volumen=float(k[5]), cierra_ms=int(k[6])) for k in crudo]
        except (TypeError, ValueError, IndexError) as e:
            raise FuenteNoDisponible(f"Formato de vela inesperado: {e}") from e
        if not velas:
            raise FuenteNoDisponible(f"Sin velas para {par}")
        return sorted(velas, key=lambda v: v.abre_ms)

    async def reglas(self, par: str) -> ReglasMercado:
        info = await self._pedir("/api/v3/exchangeInfo", symbol=par)
        for s in info.get("symbols", []) if isinstance(info, dict) else []:
            if s.get("symbol") == par:
                return ReglasMercado(decimales_cantidad=int(s.get("baseAssetPrecision", 4)),
                                     monto_minimo=float(s.get("quoteAmountPrecision", 5.0)))
        raise FuenteNoDisponible(f"Reglas de {par} no encontradas")

    async def cerrar(self) -> None:
        await self._cliente.aclose()


def partir(velas: list[Vela], ahora_ms: int, max_horas: float) -> tuple[list[Vela], Vela | None]:
    """Separa velas cerradas de la vela en curso y verifica que el dato esté fresco."""
    cerradas = [v for v in velas if v.cierra_ms < ahora_ms]
    viva = next((v for v in reversed(velas) if v.abre_ms <= ahora_ms <= v.cierra_ms), None)
    if not cerradas:
        raise VelaVencida("No hay ninguna vela cerrada.")
    horas = (ahora_ms - cerradas[-1].cierra_ms) / 3.6e6
    if horas > max_horas:
        raise VelaVencida(f"La vela {cerradas[-1].dia} cerró hace {horas:.1f} h (máximo {max_horas} h).")
    return cerradas, viva
