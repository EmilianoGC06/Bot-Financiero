"""Avisos por Telegram (solo salida: el bot envía mensajes, no recibe órdenes).

El token viaja en la URL de la API de Telegram, así que los errores nunca se propagan con el
texto original de httpx (que incluiría la URL): solo se informa el tipo de fallo.
"""
from __future__ import annotations

import httpx

from .esquemas import Orden


class TelegramCaido(RuntimeError):
    """No se pudo entregar el mensaje (sin red, token/chat inválido o límite de Telegram)."""


class Telegram:
    def __init__(self, token: str, chat_id: str, espera_s: float = 10.0,
                 transporte: httpx.AsyncBaseTransport | None = None):
        self._ruta = f"/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._cliente = httpx.AsyncClient(base_url="https://api.telegram.org", timeout=espera_s, transport=transporte)

    async def enviar(self, texto: str) -> None:
        try:
            resp = await self._cliente.post(self._ruta, json={"chat_id": self._chat_id, "text": texto[:4000]})
        except httpx.HTTPError as e:
            raise TelegramCaido(f"sin conexión con Telegram ({e.__class__.__name__})") from None
        if not resp.is_success:
            raise TelegramCaido(f"Telegram respondió HTTP {resp.status_code}")

    async def cerrar(self) -> None:
        await self._cliente.aclose()


def redactar(registro: dict, orden: Orden | None, espejo: str | None, solo_operaciones: bool) -> str | None:
    """Arma el mensaje del ciclo. Devuelve None si no hay nada que avisar."""
    consejo = registro["consejo"]
    senal = registro["senal"]
    datos = (f"Vela {registro['vela']} · ETH {registro['precio_valoracion']:,.2f}\n"
             f"Pronóstico MLP: {registro['pronostico']:+.2%} · RSI14: {senal['rsi14']:.0f}\n")
    if consejo:
        datos += f"LLM: {consejo['decision']} (confianza {consejo['confianza']:.0%})\n«{consejo['razon']}»\n"
    pie = (f"Exposición: {senal['exposicion_actual']:.0%} · Patrimonio demo: {registro['patrimonio']:,.2f}\n"
           f"Motivo: {registro['motivo']}")
    if espejo:
        pie += f"\n{espejo}"

    if orden:
        if orden.lado == "compra":
            titulo = f"🟢 OPORTUNIDAD DE COMPRA (demo): {orden.cantidad:.4f} ETH a {orden.precio:,.2f}"
        elif orden.motivo.startswith("stop-loss"):
            titulo = f"🛑 STOP-LOSS (demo): vendido {orden.cantidad:.4f} ETH a {orden.precio:,.2f}"
        else:
            titulo = f"🔴 OPORTUNIDAD DE VENTA (demo): {orden.cantidad:.4f} ETH a {orden.precio:,.2f}"
    elif consejo is None:
        titulo = "⚠️ Sin consejo válido del LLM: no se operó"
    elif not registro["aprobado"]:
        titulo = f"⛔ Señal de {consejo['decision']} bloqueada por la guardia de riesgo"
    elif solo_operaciones:
        return None
    else:
        titulo = "⚪ Sin oportunidad hoy: se mantiene la posición"
    return f"{titulo}\n\n{datos}{pie}"
