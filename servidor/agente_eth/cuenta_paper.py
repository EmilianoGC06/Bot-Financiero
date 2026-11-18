"""Cuenta simulada en USDT/ETH con posiciones parciales y costo promedio."""
from __future__ import annotations

import math

from pydantic import BaseModel

from .esquemas import Orden, ReglasMercado


class FondosInsuficientes(RuntimeError):
    """La orden queda por debajo del monto mínimo del par o supera el saldo disponible."""


class CuentaPaper(BaseModel):
    usdt: float
    eth: float = 0.0
    costo_promedio: float = 0.0
    pnl_realizado: float = 0.0
    dia_referencia: str = ""
    patrimonio_referencia: float = 0.0

    def valor(self, precio: float) -> float:
        return self.usdt + self.eth * precio

    def exposicion(self, precio: float) -> float:
        v = self.valor(precio)
        return 0.0 if v <= 0 else self.eth * precio / v

    def pnl_abierto(self, precio: float) -> float:
        return 0.0 if self.eth == 0 else precio / self.costo_promedio - 1


def _truncar(x: float, decimales: int) -> float:
    f = 10 ** decimales
    return math.floor(x * f + 1e-9) / f


def comprar(cuenta: CuentaPaper, monto_usdt: float, precio_ref: float, reglas: ReglasMercado,
            slippage: float, comision: float, motivo: str) -> Orden:
    precio = precio_ref * (1 + slippage)
    cantidad = _truncar(min(monto_usdt, cuenta.usdt) / (precio * (1 + comision)), reglas.decimales_cantidad)
    bruto = cantidad * precio
    if cantidad <= 0 or bruto < reglas.monto_minimo:
        raise FondosInsuficientes(f"Compra de {bruto:.2f} USDT por debajo del mínimo de {reglas.monto_minimo} USDT.")
    fee = bruto * comision
    if bruto + fee > cuenta.usdt + 1e-9:
        raise FondosInsuficientes("La compra supera el USDT disponible (no hay apalancamiento).")
    cuenta.costo_promedio = (cuenta.costo_promedio * cuenta.eth + bruto) / (cuenta.eth + cantidad)
    cuenta.eth += cantidad
    cuenta.usdt -= bruto + fee
    return Orden(lado="compra", cantidad=cantidad, precio=precio, comision=fee, motivo=motivo)


def vender_todo(cuenta: CuentaPaper, precio_ref: float, slippage: float, comision: float, motivo: str) -> Orden:
    if cuenta.eth <= 0:
        raise FondosInsuficientes("No hay ETH para vender (no se permiten ventas en corto).")
    precio = precio_ref * (1 - slippage)
    bruto = cuenta.eth * precio
    fee = bruto * comision
    orden = Orden(lado="venta", cantidad=cuenta.eth, precio=precio, comision=fee, motivo=motivo)
    cuenta.pnl_realizado += bruto - fee - cuenta.costo_promedio * cuenta.eth
    cuenta.usdt += bruto - fee
    cuenta.eth, cuenta.costo_promedio = 0.0, 0.0
    return orden
