"""Guardia de riesgo: convierte el consejo del LLM en un plan ejecutable o lo rechaza.

Orden de las reglas:
1. Stop-loss: si el cierre cae STOP_LOSS bajo el costo promedio, se vende todo aunque el LLM diga otra cosa.
2. Sin consejo válido → no se opera.
3. Comprar: vetado si el pronóstico del MLP no es positivo o si ya se tocó la pérdida diaria máxima.
   El tamaño es (confianza acotada por EXPOSICION_TOPE) − exposición actual: posiciones parciales.
4. Vender: solo si hay ETH (sin cortos).
"""
from __future__ import annotations

from dataclasses import dataclass

from .ajustes import Ajustes
from .cuenta_paper import CuentaPaper
from .esquemas import Consejo


@dataclass(frozen=True)
class Plan:
    accion: str            # "compra", "venta" o "ninguna"
    aprobado: bool
    motivo: str
    monto_usdt: float = 0.0


def evaluar(consejo: Consejo | None, cuenta: CuentaPaper, precio: float, pronostico: float, aj: Ajustes) -> Plan:
    if cuenta.eth > 0 and precio <= cuenta.costo_promedio * (1 - aj.stop_loss):
        return Plan("venta", True, f"stop-loss: {cuenta.pnl_abierto(precio):.2%} contra el costo promedio")
    if consejo is None:
        return Plan("ninguna", False, "sin consejo válido del LLM")
    if consejo.decision == "esperar":
        return Plan("ninguna", True, "el asesor recomienda esperar")
    if consejo.decision == "vender":
        if cuenta.eth <= 0:
            return Plan("ninguna", False, "vender sin posición está prohibido (sin cortos)")
        return Plan("venta", True, "venta recomendada por el asesor")

    # comprar
    if pronostico <= 0:
        return Plan("ninguna", False, f"veto: el MLP pronostica {pronostico:+.3%}, no respalda la compra")
    if cuenta.patrimonio_referencia > 0:
        caida = 1 - cuenta.valor(precio) / cuenta.patrimonio_referencia
        if caida >= aj.perdida_dia_tope:
            return Plan("ninguna", False, f"compras bloqueadas: pérdida del día {caida:.2%}")
    objetivo = min(consejo.confianza, aj.exposicion_tope)
    actual = cuenta.exposicion(precio)
    if objetivo - actual < 0.01:
        return Plan("ninguna", True, f"exposición {actual:.0%} ya cubre el objetivo {objetivo:.0%}")
    return Plan("compra", True, f"subir exposición de {actual:.0%} a {objetivo:.0%}",
                monto_usdt=(objetivo - actual) * cuenta.valor(precio))
