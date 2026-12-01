# agente-eth-mexc · v0.1.0

Agente de trading **ETH/USDT** que combina un pronóstico de red neuronal con el criterio de un **LLM ejecutado localmente** y opera una **cuenta simulada** sobre datos públicos de MEXC.
## Arquitectura del Sistema por Capas

```mermaid
flowchart LR
    subgraph C1["1. Datos de Mercado"]
        A["<b>MEXC Public API</b><br/>Velas cerradas ETH/USDT<br/>Temporalidad OHLCV"]
    end

    subgraph C2["2. Predicción ML"]
        B["<b>Modelo MLP + RSI14</b><br/>NumPy 2.5.5<br/>Pronóstico y dirección"]
    end

    subgraph C3["3. Gestión de Riesgo"]
        C["<b>Reglas Deterministas</b><br/>Paper Trading: 50,000<br/>SL: 8% | Pérdida día: 4%<br/>Exposición máx: 80%"]
    end

    subgraph C4["4. Asesor IA Local (LLM)"]
        D["<b>Ollama (llama3.1:8b)</b><br/>Validación contextual<br/>Veto de seguridad vinculante<br/>Salida estructurada JSON"]
    end

    subgraph C5["5. Ejecución y Alertas"]
        E["<b>FastAPI 0.115.12 + Uvicorn</b><br/>Persistencia: SQLite 3<br/>Alertas: Telegram Bot"]
    end

    C1 --> C2 --> C3 --> C4 --> C5

    style C1 fill:#e3f2fd,stroke:#1565c0,stroke-width:2px,color:#0d47a1
    style C2 fill:#ede7f6,stroke:#4527a0,stroke-width:2px,color:#311b92
    style C3 fill:#fff3e0,stroke:#ef6c00,stroke-width:2px,color:#e65100
    style C4 fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1b5e20
    style C5 fill:#eceff1,stroke:#37474f,stroke-width:2px,color:#263238
```

> **Stack y Versiones:** `Python 3.12.13` • `FastAPI 0.115.12` • `Uvicorn 0.34.2` • `Pydantic 2.11.4` • `NumPy 2.5.5` • `HTTPX 0.28.1` • `python-dotenv 1.1.0` • `Ollama (llama3.1:8b)` • `SQLite 3`

- **Autor:** Francisco Emiliano Guillén Calderón
- **Materia:** Deep Learning para Finanzas, Prof. Rubén Miguel Rodríguez Rangel
- **Carrera:** Ingeniería en Inteligencia Artificial, Universidad Iberoamericana León
- **Estado:** v0.1.0, primera entrega. Solo opera en modo Paper (cuenta simulada propia y, de forma opcional, la cuenta demo de Alpaca): no existe ningún camino de código que envíe órdenes reales.

![Panel del agente con datos simulados](docs/panel.png)

---

## ¿Qué hace?

Cada `INTERVALO_REVISION_S` segundos, el agente comprueba si MEXC ya cerró una nueva vela diaria de ETHUSDT. Si la hay, ejecuta **un único ciclo** para esa vela:

```
velas MEXC ──► indicadores ──► MLP (pronóstico t+1) ──► asesor LLM local ──► guardia de riesgo ──► cuenta Paper ──► SQLite
                (rend 1d/7d,                              {decision,              (stop-loss, veto,      (apertura t+1,
                 RSI14, vol20)                             confianza, razon}       pérdida diaria, tope)  slippage)
```

En qué se diferencia de un bot de compra/venta binaria:
- **Tamaño según la confianza.** El LLM indica una confianza entre 0 y 1, y el agente lleva la exposición a `min(confianza, EXPOSICION_TOPE)` del patrimonio. Puede quedar comprado en 40 %, 70 %, etc.
- **El LLM no manda solo.** Si recomienda comprar pero el MLP pronostica un rendimiento ≤ 0, la guardia veta la compra.
- **Stop-loss automático.** Si el precio cae `STOP_LOSS` bajo el costo promedio, se vende todo, diga lo que diga el LLM.
- **Ciclo atómico.** El ciclo, la orden y el nuevo estado de la cuenta se guardan en una sola transacción de SQLite. Un reinicio no deja la cuenta a medias ni repite la vela.

## Stack

- **Servidor:** Python 3.11+, FastAPI 0.115 (asíncrono), Uvicorn 0.34, Pydantic 2.11, HTTPX 0.28 (cliente asíncrono), NumPy.
- **Persistencia:** SQLite en modo WAL.
- **LLM:** Ollama en `localhost`, modelo `llama3.1:8b` por defecto. Se le exige un esquema JSON con `format`.
- **Modelo de pronóstico:** MLP de 20 rezagos entrenado en Google Colab (GPU T4) con PyTorch y exportado a `.npz`. La inferencia en el servidor es con NumPy, sin PyTorch.
- **Panel:** Vue 3.5 + Vite 7 + TypeScript 5.9, con componentes y un composable de estado.
- **Pruebas:** pytest 8.

## Relación con la práctica (capítulos 7 a 10)

| Capítulo | Qué se usa en el agente |
|---|---|
| 7: ML para series de tiempo | Objetivo `y = P(t+1)/P(t) − 1`, 20 rezagos, separación TR/VA/TE y la **referencia cero**, que se usa si falta el modelo |
| 8: Redes neuronales | MLP con 16, 32 o 64 neuronas elegido por RMSE de VA. Escalador ajustado solo con TR |
| 9: Validación y umbrales | El veto por pronóstico ≤ 0 es un umbral fijo antes de operar. Ejecución en la apertura de t+1 |
| 10: Aprendizaje por refuerzo | Estado (indicadores + exposición + P&L abierto), acciones restringidas (sin cortos ni apalancamiento) y recompensa = cambio de patrimonio después de costos |

## Seguridad

1. **Ninguna credencial llega al LLM.** El asesor solo recibe un objeto `Senal` (precio, indicadores, pronóstico, exposición y P&L). No hay forma de que el token o la configuración entren al prompt, y una prueba (`test_prompt_sin_secretos`) lo comprueba.
2. **LLM únicamente local.** `LLM_URL` debe ser `localhost` o una IP de loopback; si no, el servidor no arranca.
3. **Sin llaves de exchange real.** Los datos salen de endpoints públicos de MEXC (`/api/v3/klines` y `/api/v3/exchangeInfo`). Opcionalmente se pueden usar llaves de la cuenta **demo** de Alpaca: `ALPACA_BASE` solo admite `paper-api.alpaca.markets` (se valida al arrancar y en el cliente), y las llaves y el token de Telegram nunca se imprimen ni llegan al LLM.
4. **Token Bearer** para toda la API excepto `/v1/salud`. Se compara en tiempo constante y nunca se imprime en registros.
5. **`.env` fuera de Git.** Solo se versiona `.env.example`.

## Puesta en marcha

```bash
# Ollama (en la misma máquina)
ollama pull llama3.1:8b

# Configuración
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(24))"   # copiar en AGENTE_TOKEN

# Servidor
cd servidor
python -m venv .venv && source .venv/bin/activate        # Python 3.12 o 3.13 (con 3.14 falla pydantic-core)
                                                         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn agente_eth.api:crear_app --factory --host 127.0.0.1 --port 8080

# Panel (otra terminal)
cd ui
npm install
npm run dev        # http://127.0.0.1:5180
```

En el panel, pega el `AGENTE_TOKEN` y presiona **Arrancar**. **Evaluar vela** fuerza la revisión inmediata y no repite una vela ya evaluada. **Pausar** congela el ciclo y **Apagar** detiene la tarea del motor.

**Modelo:** coloca `mlp_eth.npz` y `mlp_eth.json` en `modelo/` (ver [modelo/LEEME.md](modelo/LEEME.md)).

## Guía paso a paso (cada persona usa sus propias credenciales)

### Requisitos
- Python **3.12 o 3.13** (con 3.14 falla la instalación de `pydantic-core`). Con conda: `conda create -n agente python=3.12 -y && conda activate agente`
- [Ollama](https://ollama.com) instalado y abierto, y el modelo: `ollama pull llama3.1:8b`
- Node.js (solo para el panel web)

## Versiones de Frameworks y Tecnologías Utilizadas

* **Lenguaje:** Python `3.12.13`
* **Framework Web / API REST:** FastAPI `0.115.12`
* **Servidor ASGI:** Uvicorn `0.34.2`
* **Validación de Datos:** Pydantic `2.11.4`
* **Cálculo Numérico y Modelo Predictivo (MLP):** NumPy `2.5.5`
* **Cliente HTTP (Conexión MEXC, Ollama y Telegram):** HTTPX `0.28.1`
* **Gestión de Configuración (.env):** python-dotenv `1.1.0`
* **Motor LLM Local:** Ollama (`llama3.1:8b`)
* **Base de Datos:** SQLite 3

## Capturas de Pantalla del Sistema

### 1. Documentación y Endpoints de la API REST (Swagger UI)
![Interfaz Swagger UI](swagger_ui.png)

### 2. Notificaciones en Tiempo Real (Telegram Bot)
![Notificaciones en Telegram](telegram_bot.JPG)


### 1. Instalar
```bash
git clone https://github.com/EmilianoGC06/Bot-Financiero.git
cd Bot-Financiero/servidor
pip install -r requirements.txt
python -m pytest -q pruebas        # deben pasar todas
```

### 2. Crear tu configuración
```bash
cd ..
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(24))"
```
Abre `.env` y pega ese resultado en `AGENTE_TOKEN=`. **El archivo `.env` es solo tuyo: nunca lo subas ni compartas capturas donde se vean tus llaves.**

### 3. Tu bot de Telegram (para recibir los avisos)
1. En Telegram habla con **@BotFather** → `/newbot` → elige nombre y un usuario que termine en `bot`.
2. Copia el token que te da → `TELEGRAM_TOKEN=` en tu `.env`.
3. Abre tu bot nuevo y mándale un mensaje (por ejemplo «hola»).
4. En el navegador abre `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`, copia el número de `"chat":{"id":...}` → `TELEGRAM_CHAT_ID=`.

### 4. Tu cuenta demo de Alpaca (opcional)
1. Crea una cuenta en Alpaca y cambia a **Paper Trading** (dinero ficticio).
2. Menú arriba a la izquierda → **Settings → API** → genera las llaves. El *Secret* solo se muestra una vez.
3. Pon `ALPACA_KEY=` y `ALPACA_SECRETO=`, y en `SALDO_INICIAL=` el patrimonio de tu cuenta demo.
4. `BROKER=NINGUNO` solo te avisa por Telegram. `BROKER=ALPACA_PAPER` además opera en tu cuenta demo.

### 5. Arrancar
```bash
cd servidor
uvicorn agente_eth.api:crear_app --factory --host 127.0.0.1 --port 8080
```
Abre `http://127.0.0.1:8080/docs`, pulsa **Authorize**, pega tu `AGENTE_TOKEN` y ejecuta `POST /v1/telegram/probar`: debe llegarte un mensaje a Telegram.
Después ejecuta `POST /v1/agente/arrancar` y `POST /v1/agente/evaluar` (o usa el panel) para registrar tu primer ciclo.

Cada vez que cambies el `.env`, reinicia el servidor (Ctrl+C y volver a lanzarlo).

### Problemas frecuentes
| Síntoma | Causa y solución |
|---|---|
| `Failed building wheel for pydantic-core` | Usas Python 3.14. Crea un entorno con Python 3.12. |
| El servidor no arranca y nombra una variable | Falta o está mal esa línea del `.env` (por ejemplo, `TELEGRAM_TOKEN` sin `TELEGRAM_CHAT_ID`). |
| «Telegram no está configurado» | Llena las dos variables de Telegram y reinicia el servidor. |
| El bot nunca compra | Revisa que existan `modelo/mlp_eth.npz` y `modelo/mlp_eth.json`. Sin ellos la guardia veta toda compra. |

## Avisos por Telegram y cuenta demo de Alpaca

Ambos son opcionales y se configuran en `.env` (ver `.env.example`).

- **Telegram:** con `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID` el agente avisa al cerrar cada ciclo: oportunidad de compra, de venta, stop-loss, señal bloqueada por la guardia, o «sin oportunidad hoy» (se omite con `TELEGRAM_SOLO_OPERACIONES=true`). `POST /v1/telegram/probar` envía un mensaje de prueba.
- **Alpaca demo:** con `BROKER=ALPACA_PAPER`, cada orden de la cuenta Paper local se repite en Alpaca paper (compra por cantidad, venta cerrando la posición). La cuenta local sigue decidiendo; si Alpaca o Telegram fallan, el ciclo ya guardado no se deshace y el fallo queda en `/v1/eventos`. `GET /v1/broker` muestra el estado de la cuenta demo. Conviene igualar `SALDO_INICIAL` al patrimonio de la cuenta demo.

## API v1

Documentación interactiva: `http://127.0.0.1:8080/docs`

```
GET  /v1/salud                 versión, modo y par (pública)
GET  /v1/estado                foto completa: estado, cuenta, límites, último ciclo
POST /v1/agente/arrancar       también reanuda desde pausa
POST /v1/agente/pausar
POST /v1/agente/apagar
POST /v1/agente/evaluar        evalúa la vela ahora (409 si el agente no está activo)
GET  /v1/broker                estado de la cuenta demo de Alpaca (si BROKER=ALPACA_PAPER)
POST /v1/telegram/probar       mensaje de prueba a Telegram
GET  /v1/asesor                versión de Ollama y si el modelo está descargado
GET  /v1/ciclos | /v1/ordenes | /v1/eventos | /v1/curva
```

## Parámetros de riesgo

Están en `.env` y se validan al arrancar.

- `EXPOSICION_TOPE=0.8`: nunca más de 80 % del patrimonio en ETH.
- `STOP_LOSS=0.08`: venta forzada si el precio cae 8 % bajo el costo promedio.
- `PERDIDA_DIA_TOPE=0.04`: si el patrimonio cae 4 % frente al inicio de la vela, no se compra.
- `VELA_VIEJA_H=26`: una vela cerrada con más de 26 h de antigüedad no se usa.
- `SLIPPAGE=0.001` y `COMISION=0`: la compra se ejecuta 0.1 % más cara y la venta 0.1 % más barata.
- Precisión de cantidad y monto mínimo: se leen de `exchangeInfo` de MEXC; si no responde, se usan 4 decimales y 5 USDT.

## Pruebas

```bash
cd servidor && python -m pytest -q pruebas
```

Son 36 pruebas que incluyen los escenarios de falla del protocolo:
- MEXC sin red o con HTTP 429
- Vela vencida
- Ollama apagado
- Respuesta fuera de esquema
- Token inválido
- Monto bajo el mínimo
- Vela repetida
- Reinicio con recuperación de la cuenta
- Telegram o Alpaca caídos o rechazando (el ciclo guardado no se deshace)
- Alpaca restringido al host demo y llaves que nunca llegan al LLM
- Apagado del motor

También cubren el stop-loss, el veto, la exposición escalonada y la equivalencia exacta entre el MLP exportado y NumPy.

## Organización

```
servidor/agente_eth/
  ajustes.py       configuración validada (Pydantic)
  esquemas.py      Vela, Senal, Consejo, Orden
  mercado.py       MEXC asíncrono + control de frescura
  pronostico.py    indicadores y MLP en NumPy
  asesor_llm.py    Ollama /api/generate con esquema JSON
  telegram.py      avisos por Telegram (solo salida)
  alpaca.py        espejo de órdenes en la cuenta demo de Alpaca
  riesgo.py        guardia: stop-loss, veto, pérdida diaria, tamaño
  cuenta_paper.py  posiciones parciales y costo promedio
  almacen.py       SQLite transaccional
  motor.py         tarea asyncio: arrancar / pausar / apagar
  api.py           rutas /v1 con token Bearer
servidor/pruebas/  pytest
ui/                panel Vue + Vite + TS
herramientas/      exportador del MLP desde Colab
modelo/            pesos versionados del MLP
```

## Hoja de ruta

- **v0.2:**
  - Validar el MLP con el histórico de ETHUSDT de MEXC (se entrenó con ETH-USD de Yahoo).
  - Registrar 20 o más ciclos reales.
  - Comparar contra el MLP sin LLM y contra comprar y mantener.
- **v0.3:**
  - Proxy autenticado delante de Ollama.
  - Evaluar Polymarket como mercado alternativo.

## Licencia

MIT © 2026 Francisco Emiliano Guillén Calderón. Proyecto académico, no es asesoría financiera.
