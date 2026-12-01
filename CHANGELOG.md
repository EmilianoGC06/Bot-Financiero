# Cambios

## Sin publicar
- Avisos por Telegram al cerrar cada ciclo (compra, venta, stop-loss, señal bloqueada o sin oportunidad).
- Espejo opcional de las órdenes en la cuenta demo de Alpaca (`BROKER=ALPACA_PAPER`), restringido al host paper.
- Rutas `GET /v1/broker` y `POST /v1/telegram/probar`; 12 pruebas nuevas (36 en total).

## v0.1.0 — 2026-11-17
Primera versión entregable del agente ETH/USDT.

- Servidor FastAPI asíncrono organizado por capas: mercado, pronóstico, asesor LLM, guardia de riesgo, cuenta Paper, almacén y motor.
- Pronóstico con un MLP entrenado sobre ETH-USD en Colab (caps. 7–8) y exportado a NumPy (`.npz` + `.json`).
- Asesor LLM local (Ollama, `/api/generate`) con esquema JSON forzado: decisión, confianza, vela y razón.
- Guardia de riesgo con stop-loss, veto por pronóstico negativo, pérdida diaria máxima y exposición escalonada según la confianza.
- Cuenta Paper con posiciones parciales y costo promedio; cada ciclo se guarda en una sola transacción de SQLite.
- API `/v1` con token Bearer y panel en Vue 3 + Vite + TypeScript.
- 24 pruebas con pytest.
