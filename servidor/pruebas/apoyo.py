"""Dobles de prueba: MEXC y Ollama simulados con httpx.MockTransport."""
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agente_eth.ajustes import Ajustes  # noqa: E402
from agente_eth.almacen import Almacen  # noqa: E402
from agente_eth.asesor_llm import AsesorOllama  # noqa: E402
from agente_eth.mercado import FuenteMEXC  # noqa: E402
from agente_eth.motor import Motor  # noqa: E402
from agente_eth.pronostico import SinModelo  # noqa: E402

UN_DIA = 86_400_000
RELOJ = 1_763_424_000_000 + 9 * 3_600_000       # 2025-11-18 09:00 UTC
TOKEN = "token-de-pruebas-0123456789abcdef"


def klines(dias=90, base=3_000.0, tendencia=0.004):
    hoy = RELOJ - RELOJ % UN_DIA
    filas, p = [], base
    for i in range(dias, -1, -1):
        abre = hoy - i * UN_DIA
        cierre = p * (1 + tendencia if i % 4 else 1 - tendencia)
        filas.append([abre, str(p), str(max(p, cierre) * 1.01), str(min(p, cierre) * 0.99), str(cierre), "1000", abre + UN_DIA - 1, "0"])
        p = cierre
    return filas


def mexc_falso(codigo=200, filas=None, caida=False):
    def responder(req: httpx.Request):
        if caida:
            raise httpx.ConnectError("sin red")
        if req.url.path == "/api/v3/klines":
            return httpx.Response(codigo, json=klines() if filas is None else filas)
        if req.url.path == "/api/v3/exchangeInfo":
            return httpx.Response(200, json={"symbols": [{"symbol": "ETHUSDT", "baseAssetPrecision": 4, "quoteAmountPrecision": "5"}]})
        return httpx.Response(404)
    return httpx.MockTransport(responder)


def ollama_falso(decision="comprar", confianza=0.6, crudo=None, apagado=False, espia=None):
    def responder(req: httpx.Request):
        if apagado:
            raise httpx.ConnectError("Ollama apagado")
        if req.url.path == "/api/generate":
            cuerpo = json.loads(req.content)
            if espia is not None:
                espia.append(cuerpo)
            vela = cuerpo["prompt"].split('usa exactamente "')[1][:10]
            texto = crudo if crudo is not None else json.dumps(
                {"decision": decision, "confianza": confianza, "vela": vela, "razon": "Tendencia favorable."})
            return httpx.Response(200, json={"response": texto})
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.6.8"})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.1:8b"}]})
        return httpx.Response(404)
    return httpx.MockTransport(responder)


def ajustes(tmp_path, **cambios):
    base = dict(token=TOKEN, ruta_bd=str(tmp_path / "agente.db"), ruta_modelo=str(tmp_path / "sin_modelo"),
                intervalo_revision_s=0.05, slippage=0.001)
    return Ajustes(**(base | cambios))


def motor(aj, mexc=None, ollama=None, modelo=None, almacen=None):
    return Motor(aj, almacen or Almacen(aj.ruta_bd), FuenteMEXC(aj.mexc_base, transporte=mexc or mexc_falso(), intentos=1),
                 AsesorOllama(aj.llm_url, aj.llm_modelo, transporte=ollama or ollama_falso()),
                 modelo or Positivo(), marca_tiempo_ms=lambda: RELOJ)


class Positivo(SinModelo):
    """Modelo de prueba que siempre pronostica +0.5 %."""
    etiqueta = "Modelo de prueba (+0.5 %)"

    def __call__(self, rezagos):
        return 0.005
