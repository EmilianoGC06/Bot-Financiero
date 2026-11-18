import json

import numpy as np
import pytest

from agente_eth.cuenta_paper import CuentaPaper, FondosInsuficientes, comprar, vender_todo
from agente_eth.esquemas import Consejo, ReglasMercado
from agente_eth.pronostico import abrir_modelo, indicadores
from agente_eth.riesgo import evaluar

from apoyo import ajustes


def consejo(decision, confianza=0.6):
    return Consejo(decision=decision, confianza=confianza, vela="2025-11-17", razon="prueba")


def test_compra_parcial_por_confianza(tmp_path):
    aj = ajustes(tmp_path)
    plan = evaluar(consejo("comprar", 0.5), CuentaPaper(usdt=50_000), 3_000, 0.004, aj)
    assert plan.accion == "compra" and plan.monto_usdt == pytest.approx(25_000)


def test_confianza_acotada_por_tope(tmp_path):
    aj = ajustes(tmp_path, exposicion_tope=0.8)
    plan = evaluar(consejo("comprar", 1.0), CuentaPaper(usdt=50_000), 3_000, 0.004, aj)
    assert plan.monto_usdt == pytest.approx(40_000)


def test_veto_si_pronostico_negativo(tmp_path):
    plan = evaluar(consejo("comprar", 0.9), CuentaPaper(usdt=50_000), 3_000, -0.002, ajustes(tmp_path))
    assert plan.accion == "ninguna" and "veto" in plan.motivo


def test_stop_loss_manda_sobre_el_llm(tmp_path):
    c = CuentaPaper(usdt=10_000, eth=10, costo_promedio=3_000)
    plan = evaluar(consejo("comprar", 0.9), c, 2_700, 0.01, ajustes(tmp_path, stop_loss=0.08))
    assert plan.accion == "venta" and "stop-loss" in plan.motivo


def test_perdida_del_dia_bloquea_compras(tmp_path):
    c = CuentaPaper(usdt=47_000, patrimonio_referencia=50_000)
    plan = evaluar(consejo("comprar", 0.6), c, 3_000, 0.01, ajustes(tmp_path, perdida_dia_tope=0.04))
    assert not plan.aprobado and "bloqueadas" in plan.motivo


def test_sin_ventas_en_corto(tmp_path):
    plan = evaluar(consejo("vender"), CuentaPaper(usdt=50_000), 3_000, 0.0, ajustes(tmp_path))
    assert not plan.aprobado
    with pytest.raises(FondosInsuficientes):
        vender_todo(CuentaPaper(usdt=1), 3_000, 0.001, 0.0, "x")


def test_saldo_insuficiente():
    with pytest.raises(FondosInsuficientes, match="mínimo"):
        comprar(CuentaPaper(usdt=3), 3, 3_000, ReglasMercado(decimales_cantidad=4, monto_minimo=5), 0.001, 0.0, "x")


def test_costo_promedio_y_pnl():
    c = CuentaPaper(usdt=10_000)
    reglas = ReglasMercado(decimales_cantidad=4, monto_minimo=5)
    comprar(c, 3_000, 3_000, reglas, 0.0, 0.0, "a"); comprar(c, 3_000, 2_000, reglas, 0.0, 0.0, "b")
    assert c.costo_promedio == pytest.approx(6_000 / c.eth)
    vender_todo(c, 2_500, 0.0, 0.0, "c")
    assert c.eth == 0 and c.usdt == pytest.approx(10_000 + c.pnl_realizado)


def test_modelo_npz_igual_a_calculo_manual(tmp_path):
    rng = np.random.default_rng(1)
    W0, b0, W1, b1, W2, b2 = rng.normal(size=(8, 20)), rng.normal(size=8), rng.normal(size=(8, 8)), rng.normal(size=8), rng.normal(size=(1, 8)), rng.normal(size=1)
    mu, sd = rng.normal(size=20) * 0.01, np.full(20, 0.03)
    np.savez(tmp_path / "m.npz", W0=W0, b0=b0, W1=W1, b1=b1, W2=W2, b2=b2, mu_x=mu, sd_x=sd)
    (tmp_path / "m.json").write_text(json.dumps({"etiqueta": "MLP8", "mu_y": 0.002, "sd_y": 0.04}))
    x = rng.normal(size=20) * 0.03
    z = (x - mu) / sd
    esperado = (W2 @ np.maximum(W1 @ np.maximum(W0 @ z + b0, 0) + b1, 0) + b2)[0] * 0.04 + 0.002
    assert abs(abrir_modelo(tmp_path / "m")(x) - esperado) < 1e-12


def test_rezagos_en_orden_de_colab():
    c = np.linspace(100, 140, 41)
    assert indicadores(c)["rezagos"][0] == pytest.approx(c[-1] / c[-2] - 1)
