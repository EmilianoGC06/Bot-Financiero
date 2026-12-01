"""Espejo de las órdenes en la cuenta DEMO (paper) de Alpaca.

La cuenta Paper local sigue siendo la fuente de verdad del agente (guardia de riesgo, stop-loss,
exposición). Cuando un ciclo termina con una orden, este módulo la repite en Alpaca paper.
Solo acepta el host paper-api.alpaca.markets: no existe forma de apuntarlo a dinero real.
"""
from __future__ import annotations

from urllib.parse import urlparse

import httpx

from .esquemas import Orden

HOST_PAPER = "paper-api.alpaca.markets"


class BrokerNoDisponible(RuntimeError):
    """Alpaca no respondió o rechazó la orden."""


class AlpacaPaper:
    def __init__(self, key: str, secreto: str, base: str = f"https://{HOST_PAPER}", simbolo: str = "ETH/USD",
                 espera_s: float = 15.0, transporte: httpx.AsyncBaseTransport | None = None):
        u = urlparse(base)
        if u.scheme != "https" or u.hostname != HOST_PAPER:
            raise ValueError(f"Solo se admite https://{HOST_PAPER} (cuenta demo).")
        self.simbolo = simbolo
        self._posicion = simbolo.replace("/", "")                    # ETH/USD → ETHUSD
        self._cliente = httpx.AsyncClient(
            base_url=base.rstrip("/"), timeout=espera_s, transport=transporte,
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secreto})

    async def _pedir(self, metodo: str, ruta: str, **kw) -> httpx.Response:
        try:
            return await self._cliente.request(metodo, ruta, **kw)
        except httpx.HTTPError as e:
            raise BrokerNoDisponible(f"sin conexión con Alpaca ({e.__class__.__name__})") from None

    @staticmethod
    def _verificar(resp: httpx.Response) -> dict:
        if not resp.is_success:
            raise BrokerNoDisponible(f"Alpaca respondió HTTP {resp.status_code}: {resp.text[:120]}")
        try:
            return resp.json()
        except ValueError:
            raise BrokerNoDisponible("Alpaca devolvió una respuesta ilegible") from None

    async def cuenta(self) -> dict:
        d = self._verificar(await self._pedir("GET", "/v2/account"))
        return {"estado": d.get("status"), "patrimonio": float(d.get("equity", 0)), "efectivo": float(d.get("cash", 0))}

    async def espejar(self, orden: Orden) -> str:
        """Repite la orden local en Alpaca y devuelve una línea para el aviso."""
        if orden.lado == "compra":
            d = self._verificar(await self._pedir("POST", "/v2/orders", json={
                "symbol": self.simbolo, "side": "buy", "type": "market",
                "time_in_force": "gtc", "qty": f"{orden.cantidad:.4f}"}))
            return f"Alpaca demo: compra de {orden.cantidad:.4f} ETH enviada ({d.get('status', '?')})"
        resp = await self._pedir("DELETE", f"/v2/positions/{self._posicion}")   # vende toda la posición
        if resp.status_code == 404:
            return "Alpaca demo: no había posición que vender"
        self._verificar(resp)
        return "Alpaca demo: posición cerrada"

    async def cerrar(self) -> None:
        await self._cliente.aclose()
