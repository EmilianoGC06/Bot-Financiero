# Modelo del agente

**Modelo incluido:** `MLP16 · ETH-USD` (16 neuronas, lr 0.001, semilla 42), RMSE de validación 0.0378. Entrenado con ETH-USD de Yahoo Finance; con rendimientos diarios queda cerca de la media, así que sus pronósticos son pequeños.

El agente busca dos archivos con el prefijo `modelo/mlp_eth`:

- `mlp_eth.npz`: pesos `W0, b0, W1, b1, W2, b2` y el escalador de entradas `mu_x`, `sd_x`, ajustado solo con TR.
- `mlp_eth.json`: etiqueta, media y desviación del objetivo (`mu_y`, `sd_y`), configuración, RMSE de validación y fecha.

**Cómo generarlos:**
1. Ejecuta en Colab, con GPU T4, los notebooks de la práctica (avances 1 y 2) cambiando `TICKER = "ETH-USD"`. Si ya corriste los notebooks con otro activo (por ejemplo BTC), usa una carpeta de Drive distinta (`BASE = ".../DL_Finanzas_ETH"`): el avance 2 compara sus particiones con las del avance 1 y falla si no coinciden.
2. Al final del avance 2, en la misma sesión, ejecuta `herramientas/exportar_mlp_eth.py`. Elige el mejor MLP (16, 32 o 64 neuronas) por RMSE de VA, verifica que NumPy reproduce a PyTorch y descarga los dos archivos. Si el navegador bloquea la segunda descarga, bájala desde Drive (`avance2/`).
3. Cópialos a esta carpeta y haz commit.

Sin estos archivos, el agente usa la referencia del capítulo 7 (pronóstico cero). Con esa referencia, la guardia veta todas las compras.
