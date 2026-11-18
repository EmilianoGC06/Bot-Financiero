"""Exporta el mejor MLP de ETH a modelo/mlp_eth.npz + modelo/mlp_eth.json.

Uso: pegar en una celda AL FINAL del notebook del avance 2 ejecutado con TICKER = "ETH-USD"
(misma sesión de Colab: usa exp, RES, SEED, X_va, predecir y OUT del notebook).
"""
import json
import datetime as dt

import numpy as np
import torch

assert TICKER == "ETH-USD", "Este exportador es para el modelo entrenado con ETH-USD"
candidatos = exp[(exp["modelo"] == "MLP") & (exp["semilla"] == SEED) & (exp["fase"] == "configuracion")]
mejor = candidatos.sort_values("RMSE_VA").iloc[0]
res = RES[("MLP", int(mejor["neuronas"]), float(mejor["lr"]), SEED)]
capas = [m for m in res["model"].net if isinstance(m, torch.nn.Linear)]

tensores = {"mu_x": res["xs"].mean_, "sd_x": res["xs"].scale_}
for i, capa in enumerate(capas):
    tensores[f"W{i}"] = capa.weight.detach().cpu().numpy()
    tensores[f"b{i}"] = capa.bias.detach().cpu().numpy()
meta = {
    "etiqueta": f"MLP{int(mejor['neuronas'])} · ETH-USD",
    "mu_y": float(res["mu"]), "sd_y": float(res["sd"]),
    "neuronas": int(mejor["neuronas"]), "lr": float(mejor["lr"]), "semilla": SEED,
    "rmse_va": float(mejor["RMSE_VA"]), "mae_va": float(mejor["MAE_VA"]),
    "entradas": "20 rendimientos diarios, lag_0 = más reciente",
    "exportado_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
}

def adelante(x):                                    # mismo cálculo que agente_eth/pronostico.py
    z = (x - tensores["mu_x"]) / tensores["sd_x"]
    for i in range(len(capas)):
        z = z @ tensores[f"W{i}"].T + tensores[f"b{i}"]
        if i < len(capas) - 1:
            z = np.maximum(z, 0)
    return z[:, 0] * meta["sd_y"] + meta["mu_y"]

assert np.allclose(adelante(X_va[:64]), predecir(res, X_va[:64]), atol=1e-6), "NumPy no reproduce a PyTorch"
np.savez(f"{OUT}/mlp_eth.npz", **tensores)
json.dump(meta, open(f"{OUT}/mlp_eth.json", "w"), indent=2, ensure_ascii=False)
print("Exportado:", meta["etiqueta"], "| RMSE VA", round(meta["rmse_va"], 6))
try:
    from google.colab import files
    files.download(f"{OUT}/mlp_eth.npz"); files.download(f"{OUT}/mlp_eth.json")
except ImportError:
    pass
