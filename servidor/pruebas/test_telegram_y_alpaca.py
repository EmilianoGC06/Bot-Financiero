import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from agente_eth.ajustes import Ajustes
from agente_eth.alpaca import AlpacaPaper
from agente_eth.api import crear_app
from agente_eth.telegram import Telegram

from apoyo import TOKEN, ajustes, motor, ollama_falso

TG_TOKEN = "123456:TOKEN-SECRETO-DE-PRUEBA"
ALPACA_KEY, ALPACA_SECRETO = "PKTESTKEY123", "secreto-alpaca-de-prueba"


class Espias:
    """Telegram y Alpaca simulados: guardan lo que se les envía."""
    def __init__(self, telegram_caido=False, alpaca_codigo=200):
        self.mensajes, self.alpaca = [], []
        self.telegram_caido, self.alpaca_codigo = telegram_caido, alpaca_codigo

    def tg(self):
        def responder(req: httpx.Request):
            if self.telegram_caido:
                raise httpx.ConnectError("sin red")
            self.mensajes.append(json.loads(req.content)["text"])
            return httpx.Response(200, json={"ok": True})
        return Telegram(TG_TOKEN, "999", transporte=httpx.MockTransport(responder))

    def broker(self):
        def responder(req: httpx.Request):
            assert req.headers["APCA-API-KEY-ID"] == ALPACA_KEY
            self.alpaca.append((req.method, req.url.path, json.loads(req.content) if req.content else None))
            if self.alpaca_codigo != 200:
                return httpx.Response(self.alpaca_codigo, json={"message": "insufficient"})
            return httpx.Response(200, json={"status": "accepted"})
        return AlpacaPaper(ALPACA_KEY, ALPACA_SECRETO, transporte=httpx.MockTransport(responder))


def con_salidas(tmp_path, esp, **kw):
    m = motor(ajustes(tmp_path, **kw.pop("aj", {})), **kw)
    m.telegram, m.broker = esp.tg(), esp.broker()
    return m


def test_compra_avisa_por_telegram_y_espeja_en_alpaca(tmp_path):
    esp = Espias()
    m = con_salidas(tmp_path, esp)
    r = asyncio.run(m.evaluar())
    assert r["orden"]["lado"] == "compra"
    assert len(esp.mensajes) == 1 and "OPORTUNIDAD DE COMPRA" in esp.mensajes[0]
    metodo, ruta, cuerpo = esp.alpaca[0]
    assert (metodo, ruta) == ("POST", "/v2/orders")
    assert cuerpo["side"] == "buy" and cuerpo["symbol"] == "ETH/USD" and float(cuerpo["qty"]) == pytest.approx(r["orden"]["cantidad"], abs=1e-4)
    assert "Alpaca demo" in esp.mensajes[0]


def test_venta_cierra_posicion_en_alpaca(tmp_path):
    esp = Espias()
    m = con_salidas(tmp_path, esp, ollama=ollama_falso(decision="vender"))
    m.cuenta.eth, m.cuenta.costo_promedio, m.cuenta.usdt = 1.0, 3_000.0, 40_000.0   # ya hay posición
    r = asyncio.run(m.evaluar())
    assert r["orden"]["lado"] == "venta"
    assert esp.alpaca[0][:2] == ("DELETE", "/v2/positions/ETHUSD")
    assert "OPORTUNIDAD DE VENTA" in esp.mensajes[0]


def test_esperar_avisa_solo_si_no_se_filtra(tmp_path):
    esp = Espias()
    asyncio.run(con_salidas(tmp_path, esp, ollama=ollama_falso(decision="esperar")).evaluar())
    assert "Sin oportunidad" in esp.mensajes[0] and esp.alpaca == []

    esp2 = Espias()
    m = con_salidas(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path, esp2,
                    ollama=ollama_falso(decision="esperar"), aj=dict(telegram_solo_operaciones=True))
    asyncio.run(m.evaluar())
    assert esp2.mensajes == []


def test_veto_se_avisa_sin_operar(tmp_path):
    esp = Espias()
    class Negativo:
        etiqueta, meta = "neg", {}
        def __call__(self, rezagos): return -0.01
    m = con_salidas(tmp_path, esp, modelo=Negativo())
    r = asyncio.run(m.evaluar())
    assert r["orden"] is None and "bloqueada" in esp.mensajes[0] and esp.alpaca == []


def test_telegram_caido_no_rompe_el_ciclo(tmp_path):
    esp = Espias(telegram_caido=True)
    m = con_salidas(tmp_path, esp)
    r = asyncio.run(m.evaluar())
    assert r["resultado"] == "ciclo registrado" and len(m.almacen.ordenes(10)) == 1
    assert any(e["origen"] == "telegram" for e in m.almacen.eventos(10))
    assert TG_TOKEN not in json.dumps(m.almacen.eventos(10))


def test_alpaca_rechaza_no_rompe_el_ciclo_y_se_avisa(tmp_path):
    esp = Espias(alpaca_codigo=403)
    m = con_salidas(tmp_path, esp)
    r = asyncio.run(m.evaluar())
    assert r["resultado"] == "ciclo registrado" and len(m.almacen.ordenes(10)) == 1
    assert any(e["origen"] == "broker" for e in m.almacen.eventos(10))
    assert "HTTP 403" in esp.mensajes[0]


def test_alpaca_solo_acepta_cuenta_demo():
    with pytest.raises(ValueError):
        AlpacaPaper("k", "s", base="https://api.alpaca.markets")
    with pytest.raises(ValueError):
        Ajustes(token=TOKEN, alpaca_base="https://api.alpaca.markets")


def test_ajustes_exigen_pares_completos():
    with pytest.raises(ValueError):
        Ajustes(token=TOKEN, telegram_token=TG_TOKEN)                       # falta chat_id
    with pytest.raises(ValueError):
        Ajustes(token=TOKEN, broker="ALPACA_PAPER")                         # faltan llaves
    a = Ajustes(token=TOKEN, broker="alpaca_paper", alpaca_key="k", alpaca_secreto="s")
    assert a.broker == "ALPACA_PAPER" and "secreto" not in repr(a).replace("alpaca_secreto", "")


def test_llaves_no_llegan_al_llm(tmp_path):
    espia = []
    esp = Espias()
    m = con_salidas(tmp_path, esp, ollama=ollama_falso(espia=espia))
    asyncio.run(m.evaluar())
    enviado = json.dumps(espia)
    assert espia and TG_TOKEN not in enviado and ALPACA_SECRETO not in enviado and ALPACA_KEY not in enviado


def test_rutas_telegram_probar_y_broker(tmp_path):
    esp = Espias()
    aj = ajustes(tmp_path)
    h = {"Authorization": f"Bearer {TOKEN}"}

    def fabrica(a):
        m = motor(a)
        m.telegram, m.broker = esp.tg(), esp.broker()
        return m

    with TestClient(crear_app(aj, fabrica=fabrica)) as cli:
        assert cli.post("/v1/telegram/probar").status_code == 401           # exige token
        assert cli.post("/v1/telegram/probar", headers=h).json() == {"enviado": True}
        assert "conectado" in esp.mensajes[0]
        assert cli.get("/v1/estado", headers=h).json()["salidas"]["telegram"] is True


def test_rutas_sin_salidas_configuradas(tmp_path):
    h = {"Authorization": f"Bearer {TOKEN}"}
    with TestClient(crear_app(ajustes(tmp_path), fabrica=lambda a: motor(a))) as cli:
        assert cli.post("/v1/telegram/probar", headers=h).status_code == 409
        assert cli.get("/v1/broker", headers=h).json() == {"broker": "NINGUNO"}


def test_ruta_broker_alpaca_caido(tmp_path):
    esp = Espias(alpaca_codigo=500)
    h = {"Authorization": f"Bearer {TOKEN}"}

    def fabrica(a):
        m = motor(a)
        m.broker = esp.broker()
        return m

    with TestClient(crear_app(ajustes(tmp_path), fabrica=fabrica)) as cli:
        assert cli.get("/v1/broker", headers=h).status_code == 503
