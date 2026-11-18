"""Asesor LLM que corre en la misma máquina (Ollama, /api/generate con esquema JSON forzado).

El asesor recibe solo una `Senal` (datos de mercado y de la cuenta) y devuelve un `Consejo`.
No recibe credenciales ni configuración y no puede ejecutar nada: su consejo pasa después por la
guardia de riesgo.
"""
from __future__ import annotations

import json
import time

import httpx
from pydantic import ValidationError

from .esquemas import Consejo, Senal


class AsesorCaido(RuntimeError):
    """Ollama apagado, sin el modelo o sin respuesta a tiempo."""


class ConsejoIlegible(ValueError):
    """La respuesta no es JSON, no cumple el esquema o habla de otra vela."""


INSTRUCCIONES = """Actúas como asesor de un agente académico que opera {par} en una cuenta simulada.
Con la información de la vela diaria cerrada decide: "comprar", "vender" o "esperar".
Indica tu confianza entre 0 y 1: el agente la usa para decidir qué fracción del patrimonio expone.
Si el pronóstico es débil o contradice a los indicadores, prefiere "esperar".
Contesta solo con JSON con las claves decision, confianza, vela (usa exactamente "{vela}") y razon (una frase).

Información:
{datos}"""


def armar_prompt(senal: Senal) -> str:
    return INSTRUCCIONES.format(par=senal.par, vela=senal.vela,
                                datos=json.dumps(senal.model_dump(), ensure_ascii=False, indent=1))


def interpretar(texto: str, vela_esperada: str) -> Consejo:
    try:
        consejo = Consejo.model_validate_json(texto)
    except ValidationError as e:
        raise ConsejoIlegible(f"Respuesta del LLM fuera de esquema: {str(texto)[:100]!r}") from e
    if consejo.vela != vela_esperada:
        raise ConsejoIlegible(f"El consejo es para la vela {consejo.vela}, no para {vela_esperada}.")
    return consejo


class AsesorOllama:
    def __init__(self, url: str, modelo: str, espera_s: float = 90.0,
                 transporte: httpx.AsyncBaseTransport | None = None):
        self.modelo = modelo
        self._cliente = httpx.AsyncClient(base_url=url, timeout=espera_s, transport=transporte)

    async def aconsejar(self, senal: Senal) -> tuple[Consejo, str, float]:
        cuerpo = {"model": self.modelo, "prompt": armar_prompt(senal), "stream": False,
                  "format": Consejo.model_json_schema(), "options": {"temperature": 0.1, "seed": 7}}
        inicio = time.perf_counter()
        try:
            resp = await self._cliente.post("/api/generate", json=cuerpo)
            resp.raise_for_status()
            texto = resp.json()["response"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise AsesorCaido(f"Ollama no respondió ({e.__class__.__name__}).") from e
        demora = time.perf_counter() - inicio
        return interpretar(texto, senal.vela), texto, demora

    async def diagnostico(self) -> dict:
        try:
            version = (await self._cliente.get("/api/version")).json().get("version")
            locales = [m.get("name") for m in (await self._cliente.get("/api/tags")).json().get("models", [])]
        except (httpx.HTTPError, ValueError) as e:
            raise AsesorCaido(f"Ollama no está disponible ({e.__class__.__name__}).") from e
        return {"ollama": version, "modelo": self.modelo, "descargado": self.modelo in locales}

    async def cerrar(self) -> None:
        await self._cliente.aclose()
