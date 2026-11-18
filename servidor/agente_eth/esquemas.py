"""Tipos de datos compartidos entre capas."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Vela(BaseModel):
    model_config = ConfigDict(frozen=True)
    abre_ms: int
    apertura: float
    maximo: float
    minimo: float
    cierre: float
    volumen: float
    cierra_ms: int

    @property
    def dia(self) -> str:
        return datetime.fromtimestamp(self.abre_ms / 1000, tz=timezone.utc).date().isoformat()


class ReglasMercado(BaseModel):
    decimales_cantidad: int = 4
    monto_minimo: float = 5.0


class Senal(BaseModel):
    """Lo que ve el asesor LLM. Solo datos de mercado y de la cuenta: ningún secreto."""
    par: str
    vela: str
    precio_cierre: float
    rend_1d: float
    rend_7d: float
    rsi14: float
    volatilidad20: float
    pronostico_1d: float
    exposicion_actual: float
    pnl_no_realizado: float


class Consejo(BaseModel):
    """Respuesta que se exige al LLM (esquema JSON forzado en Ollama)."""
    decision: Literal["comprar", "vender", "esperar"]
    confianza: float = Field(ge=0, le=1)
    vela: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    razon: str = Field(min_length=3, max_length=400)


class Orden(BaseModel):
    lado: Literal["compra", "venta"]
    cantidad: float
    precio: float
    comision: float
    motivo: str
