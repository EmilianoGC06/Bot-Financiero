"""Ajustes del agente leídos desde `.env` y validados con Pydantic.

Los límites de riesgo se fijan aquí al arrancar. El asesor LLM no tiene forma de cambiarlos.
"""
from __future__ import annotations

import ipaddress
import os
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

RAIZ_REPO = Path(__file__).resolve().parents[2]
load_dotenv(RAIZ_REPO / ".env")


class AjustesInvalidos(ValueError):
    pass


class Ajustes(BaseModel):
    modo: str = "PAPER"
    par: str = "ETHUSDT"
    temporalidad: str = "1d"
    mexc_base: str = "https://api.mexc.com"

    llm_url: str = "http://localhost:11434"
    llm_modelo: str = "llama3.1:8b"
    llm_espera_s: float = 90.0

    token: str = Field(default="", repr=False)              # nunca se imprime
    ruta_bd: str = "datos/agente.db"
    ruta_modelo: str = "modelo/mlp_eth"                     # se esperan .npz y .json con ese prefijo

    saldo_inicial: float = 50_000.0
    comision: float = 0.0
    slippage: float = 0.001
    exposicion_tope: float = 0.8                            # máximo 80 % del patrimonio en ETH
    stop_loss: float = 0.08                                 # venta forzada si cae 8 % bajo el costo promedio
    perdida_dia_tope: float = 0.04
    vela_vieja_h: float = 26.0
    intervalo_revision_s: float = 120.0

    telegram_token: str = Field(default="", repr=False)     # nunca se imprime
    telegram_chat_id: str = ""
    telegram_solo_operaciones: bool = False                 # True: no avisa los días sin oportunidad

    broker: str = "NINGUNO"                                 # NINGUNO | ALPACA_PAPER (cuenta demo)
    alpaca_key: str = Field(default="", repr=False)
    alpaca_secreto: str = Field(default="", repr=False)
    alpaca_base: str = "https://paper-api.alpaca.markets"
    alpaca_simbolo: str = "ETH/USD"

    @field_validator("modo")
    @classmethod
    def _solo_paper(cls, v: str) -> str:
        if v.upper() != "PAPER":
            raise AjustesInvalidos("Esta versión solo admite MODO=PAPER: no hay ejecución real.")
        return "PAPER"

    @field_validator("llm_url")
    @classmethod
    def _llm_local(cls, v: str) -> str:
        host = urlparse(v).hostname or ""
        local = host == "localhost"
        try:
            local = local or ipaddress.ip_address(host).is_loopback
        except ValueError:
            pass
        if not local:
            raise AjustesInvalidos(f"El LLM debe correr en esta máquina (loopback); se recibió '{host}'.")
        return v.rstrip("/")

    @field_validator("token")
    @classmethod
    def _token_fuerte(cls, v: str) -> str:
        if len(v) < 24 or v.lower().startswith("reemplaza"):
            raise AjustesInvalidos("AGENTE_TOKEN debe tener al menos 24 caracteres y no ser el de ejemplo.")
        return v

    @field_validator("broker")
    @classmethod
    def _broker_valido(cls, v: str) -> str:
        v = v.upper()
        if v not in {"NINGUNO", "ALPACA_PAPER"}:
            raise AjustesInvalidos("BROKER debe ser NINGUNO o ALPACA_PAPER.")
        return v

    @field_validator("alpaca_base")
    @classmethod
    def _alpaca_solo_demo(cls, v: str) -> str:
        u = urlparse(v)
        if u.scheme != "https" or u.hostname != "paper-api.alpaca.markets":
            raise AjustesInvalidos("ALPACA_BASE solo puede ser https://paper-api.alpaca.markets (cuenta demo).")
        return v.rstrip("/")

    @model_validator(mode="after")
    def _salidas(self):
        if bool(self.telegram_token) != bool(self.telegram_chat_id):
            raise AjustesInvalidos("TELEGRAM_TOKEN y TELEGRAM_CHAT_ID deben definirse juntos.")
        if self.broker == "ALPACA_PAPER" and not (self.alpaca_key and self.alpaca_secreto):
            raise AjustesInvalidos("BROKER=ALPACA_PAPER requiere ALPACA_KEY y ALPACA_SECRETO.")
        return self

    @model_validator(mode="after")
    def _limites(self):
        if not 0 < self.exposicion_tope <= 1:
            raise AjustesInvalidos("EXPOSICION_TOPE debe estar en (0, 1]: sin apalancamiento.")
        for nombre in ("stop_loss", "perdida_dia_tope"):
            if not 0 < getattr(self, nombre) < 1:
                raise AjustesInvalidos(f"{nombre.upper()} debe estar en (0, 1).")
        return self

    def ruta(self, valor: str) -> Path:
        p = Path(valor)
        return p if p.is_absolute() else RAIZ_REPO / p


VARIABLES = {
    "modo": "MODO", "par": "PAR", "temporalidad": "TEMPORALIDAD", "mexc_base": "MEXC_BASE",
    "llm_url": "LLM_URL", "llm_modelo": "LLM_MODELO", "llm_espera_s": "LLM_ESPERA_S", "token": "AGENTE_TOKEN",
    "ruta_bd": "RUTA_BD", "ruta_modelo": "RUTA_MODELO", "saldo_inicial": "SALDO_INICIAL", "comision": "COMISION",
    "slippage": "SLIPPAGE", "exposicion_tope": "EXPOSICION_TOPE", "stop_loss": "STOP_LOSS",
    "perdida_dia_tope": "PERDIDA_DIA_TOPE", "vela_vieja_h": "VELA_VIEJA_H", "intervalo_revision_s": "INTERVALO_REVISION_S",
    "telegram_token": "TELEGRAM_TOKEN", "telegram_chat_id": "TELEGRAM_CHAT_ID",
    "telegram_solo_operaciones": "TELEGRAM_SOLO_OPERACIONES", "broker": "BROKER",
    "alpaca_key": "ALPACA_KEY", "alpaca_secreto": "ALPACA_SECRETO", "alpaca_base": "ALPACA_BASE",
    "alpaca_simbolo": "ALPACA_SIMBOLO",
}


def desde_entorno(**sobrescribir) -> Ajustes:
    valores = {campo: os.environ[env] for campo, env in VARIABLES.items() if env in os.environ}
    try:
        return Ajustes(**(valores | sobrescribir))
    except ValidationError as e:                     # mensaje corto y sin valores (no imprime el token)
        raise AjustesInvalidos("; ".join(err["msg"].removeprefix("Value error, ") for err in e.errors())) from None
