"""Indicadores y pronóstico del rendimiento de ETH a un día.

El MLP se entrena en Colab con los notebooks de la práctica (caps. 7–8) usando ETH-USD y se
exporta con `herramientas/exportar_mlp_eth.py` a dos archivos:
  modelo/mlp_eth.npz   → pesos (W0, b0, W1, b1, …) y escalador (mu_x, sd_x)
  modelo/mlp_eth.json  → metadatos (neuronas, media y desviación del objetivo, RMSE de VA, fecha)
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

REZAGOS = 20


class PronosticoInvalido(ValueError):
    pass


def indicadores(cierres: np.ndarray) -> dict:
    c = np.asarray(cierres, dtype=float)
    if c.size < 30:
        raise PronosticoInvalido(f"Se requieren al menos 30 cierres; llegaron {c.size}.")
    if (~np.isfinite(c)).any() or (c <= 0).any():
        raise PronosticoInvalido("Serie de cierres con valores no válidos.")
    r = np.diff(c) / c[:-1]
    dif = np.diff(c[-15:])
    sube, baja = dif.clip(min=0).mean(), (-dif).clip(min=0).mean()
    rsi = 100.0 if baja == 0 else 100 - 100 / (1 + sube / baja)
    return {
        "rezagos": r[-REZAGOS:][::-1].copy(),               # r_t primero, igual que lag_0 en Colab
        "rend_1d": float(r[-1]),
        "rend_7d": float(c[-1] / c[-8] - 1),
        "rsi14": float(rsi),
        "volatilidad20": float(r[-20:].std(ddof=1)),
    }


class MLPNumpy:
    def __init__(self, pesos: list[tuple[np.ndarray, np.ndarray]], mu_x, sd_x, mu_y: float, sd_y: float, meta: dict):
        self.pesos, self.mu_x, self.sd_x, self.mu_y, self.sd_y, self.meta = pesos, mu_x, sd_x, mu_y, sd_y, meta
        if mu_x.shape != (REZAGOS,) or pesos[0][0].shape[1] != REZAGOS or pesos[-1][0].shape[0] != 1:
            raise PronosticoInvalido("El modelo no corresponde a 20 rezagos con una salida.")

    @property
    def etiqueta(self) -> str:
        return self.meta.get("etiqueta", "MLP")

    def __call__(self, rezagos: np.ndarray) -> float:
        z = (np.asarray(rezagos, float) - self.mu_x) / self.sd_x
        if z.shape != (REZAGOS,):
            raise PronosticoInvalido(f"Se esperaban {REZAGOS} rezagos; llegaron {z.shape}.")
        for k, (W, b) in enumerate(self.pesos):
            z = W @ z + b
            if k < len(self.pesos) - 1:
                z = np.maximum(z, 0)
        y = float(z[0]) * self.sd_y + self.mu_y
        if not np.isfinite(y):
            raise PronosticoInvalido("El modelo produjo un valor no finito.")
        return y


class SinModelo:
    """Referencia del cap. 7: pronosticar rendimiento cero."""
    etiqueta = "Referencia cero (falta modelo/mlp_eth.npz)"
    meta: dict = {}

    def __call__(self, rezagos) -> float:
        return 0.0


def abrir_modelo(prefijo: Path) -> MLPNumpy | SinModelo:
    npz, js = prefijo.with_suffix(".npz"), prefijo.with_suffix(".json")
    if not (npz.exists() and js.exists()):
        return SinModelo()
    try:
        arr = np.load(npz)
        meta = json.loads(js.read_text(encoding="utf-8"))
        n = sum(1 for k in arr.files if k.startswith("W"))
        pesos = [(arr[f"W{i}"], arr[f"b{i}"]) for i in range(n)]
        return MLPNumpy(pesos, arr["mu_x"], arr["sd_x"], float(meta["mu_y"]), float(meta["sd_y"]), meta)
    except (KeyError, ValueError, OSError) as e:
        raise PronosticoInvalido(f"No se pudo abrir el modelo {prefijo}: {e}") from e
