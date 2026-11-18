import asyncio
import json

from fastapi.testclient import TestClient

from agente_eth.almacen import Almacen
from agente_eth.api import crear_app

from apoyo import TOKEN, ajustes, motor, ollama_falso


def test_ciclo_compra_y_no_repite_vela(tmp_path):
    async def correr():
        m = motor(ajustes(tmp_path))
        r1 = await m.evaluar(); r2 = await m.evaluar()
        return m, r1, r2
    m, r1, r2 = asyncio.run(correr())
    assert r1["resultado"] == "ciclo registrado" and r1["orden"]["lado"] == "compra"
    assert r2["resultado"] == "vela ya evaluada" and len(m.almacen.ordenes(10)) == 1


def test_ollama_apagado_no_opera(tmp_path):
    m = motor(ajustes(tmp_path), ollama=ollama_falso(apagado=True))
    r = asyncio.run(m.evaluar())
    assert r["orden"] is None and not r["aprobado"]
    assert any(e["origen"] == "llm" for e in m.almacen.eventos(10))


def test_json_fuera_de_esquema(tmp_path):
    m = motor(ajustes(tmp_path), ollama=ollama_falso(crudo='{"decision": "apalancar"}'))
    r = asyncio.run(m.evaluar())
    assert r["orden"] is None and any("rechazado" in e["detalle"] for e in m.almacen.eventos(10))


def test_prompt_sin_secretos(tmp_path):
    espia = []
    aj = ajustes(tmp_path)
    asyncio.run(motor(aj, ollama=ollama_falso(espia=espia)).evaluar())
    enviado = json.dumps(espia)
    assert espia and TOKEN not in enviado and "token" not in espia[0]["prompt"].lower()


def test_reinicio_recupera_cuenta_y_no_duplica(tmp_path):
    aj = ajustes(tmp_path)
    m1 = motor(aj); asyncio.run(m1.evaluar())
    m2 = motor(aj, almacen=Almacen(aj.ruta_bd))
    assert m2.cuenta == m1.cuenta
    assert asyncio.run(m2.evaluar())["resultado"] == "vela ya evaluada"
    assert len(m2.almacen.ordenes(10)) == 1


def test_arrancar_pausar_apagar(tmp_path):
    async def correr():
        m = motor(ajustes(tmp_path))
        assert m.arrancar() == "activo"
        await asyncio.sleep(0.15)
        assert m.pausar() == "en_pausa"
        assert await m.apagar() == "apagado"
        return m
    m = asyncio.run(correr())
    assert m._tarea is None and len(m.almacen.ciclos(10)) == 1


def test_api_token_bearer(tmp_path):
    aj = ajustes(tmp_path)
    with TestClient(crear_app(aj, fabrica=lambda a: motor(a))) as cli:
        assert cli.get("/v1/salud").status_code == 200
        assert cli.get("/v1/estado").status_code == 401
        assert cli.get("/v1/estado", headers={"Authorization": "Bearer otro-token"}).status_code == 401
        h = {"Authorization": f"Bearer {TOKEN}"}
        assert cli.post("/v1/agente/evaluar", headers=h).status_code == 409
        assert cli.post("/v1/agente/arrancar", headers=h).json()["estado"] == "activo"
        assert cli.post("/v1/agente/evaluar", headers=h).status_code == 200
        assert cli.get("/v1/estado", headers=h).json()["par"] == "ETHUSDT"
        assert cli.post("/v1/agente/apagar", headers=h).json()["estado"] == "apagado"
