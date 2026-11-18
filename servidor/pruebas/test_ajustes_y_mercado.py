import asyncio

import pytest

from agente_eth.ajustes import Ajustes
from agente_eth.mercado import FuenteMEXC, FuenteNoDisponible, VelaVencida, partir

from apoyo import RELOJ, TOKEN, UN_DIA, mexc_falso


def test_solo_modo_paper():
    with pytest.raises(ValueError):
        Ajustes(token=TOKEN, modo="LIVE")


def test_llm_remoto_rechazado():
    with pytest.raises(ValueError, match="esta máquina"):
        Ajustes(token=TOKEN, llm_url="http://10.0.0.5:11434")


def test_token_de_ejemplo_rechazado():
    with pytest.raises(ValueError):
        Ajustes(token="reemplaza-por-un-token-largo-aqui")


def test_apalancamiento_rechazado():
    with pytest.raises(ValueError):
        Ajustes(token=TOKEN, exposicion_tope=1.5)


def test_mexc_429():
    f = FuenteMEXC("https://api.mexc.com", transporte=mexc_falso(codigo=429), intentos=1)
    with pytest.raises(FuenteNoDisponible, match="429"):
        asyncio.run(f.historial("ETHUSDT", "1d"))


def test_mexc_sin_red():
    f = FuenteMEXC("https://api.mexc.com", transporte=mexc_falso(caida=True), intentos=1)
    with pytest.raises(FuenteNoDisponible, match="sin conexión"):
        asyncio.run(f.historial("ETHUSDT", "1d"))


def test_vela_vencida():
    velas = asyncio.run(FuenteMEXC("https://api.mexc.com", transporte=mexc_falso(), intentos=1).historial("ETHUSDT", "1d"))
    cerradas, viva = partir(velas, RELOJ, 26)
    assert viva is not None and cerradas[-1].cierra_ms < RELOJ
    with pytest.raises(VelaVencida):
        partir(velas, RELOJ + 3 * UN_DIA, 26)
