# Modelo del agente

El agente busca dos archivos con el prefijo `modelo/mlp_eth`:

- `mlp_eth.npz`: pesos `W0, b0, W1, b1, W2, b2` y el escalador de entradas `mu_x`, `sd_x`, ajustado solo con TR.
- `mlp_eth.json`: etiqueta, media y desviación del objetivo (`mu_y`, `sd_y`), configuración, RMSE de validación y fecha.

**Cómo generarlos:**
1. Ejecuta en Colab, con GPU T4, los notebooks de la práctica (avances 1 y 2) cambiando `TICKER = "ETH-USD"`.
2. Al final del avance 2, en la misma sesión, ejecuta `herramientas/exportar_mlp_eth.py`. Elige el mejor MLP (16, 32 o 64 neuronas) por RMSE de VA, verifica que NumPy reproduce a PyTorch y descarga los dos archivos.
3. Cópialos a esta carpeta y haz commit.

Sin estos archivos, el agente usa la referencia del capítulo 7 (pronóstico cero). Con esa referencia, la guardia veta todas las compras.
