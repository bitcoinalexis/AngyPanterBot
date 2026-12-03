# ACTUALIZACIÓN 03/12/2026
Anexo DB 1DBPumpOpenLongs.db sqlite, no es la DB original de dicho script, pero funciona para visualizar y encontrar el patrón 3 soldados blancos.

# AngyPanterBot - PanterAgentTrading (ModelPamv2Agent)

Bot de trading automatico para **Bybit Futures (USDT Perpetual)** que detecta *pumps* (subidas bruscas de precio) y abre posiciones **SHORT** buscando la reversion del movimiento.

> **Aviso:** Este proyecto es experimental y educativo. Operar con apalancamiento implica alto riesgo de perdida. Úsalo bajo tu propia responsabilidad y prueba primero con `EXECUTE_REAL_TRADES=false` o en testnet, el branch Main son los archivos aprobados, no recomendamos utilizar los archivos de branch Tesnet dichos archivos están en fase de desarrollo y prueba. 

---

## Como funciona

El bot escanea continuamente todos los pares USDT de Bybit y cada senal pasa por una cadena de filtros. Solo si supera **todos** se abre la operacion.

```
Escaneo de mercado (cada ~8 s)
        |
        v
1. Detector de pumps  ->  cambio 24h, volumen, RSI, order book, patron de velas, pump score
        |
        v
2. BybitFixedFilter   ->  modelo RandomForest (strategies/bybit_fixed_bot.py), exige confianza minima (~81.5 %)
        |
        v
3. Agentes de IA      ->  FundingRateTrendAgent + MarketContextAgent + DualAgentDecisionMaker
        |
        v
4. AdaptiveRiskFilter ->  liquidez, volatilidad, estructura y sentimiento segun regimen de mercado
        |
        v
5. TradingMLFilter    ->  filtro ML opcional (aprueba por defecto si no hay modelo entrenado)
        |
        v
6. MarketStructureAgent -> analisis de estructura de mercado (agents/MarketStructureAgent.py)
        |
        v
   Apertura SHORT con Take Profit automatico
```

### Parametros de trading por defecto

| Parametro | Valor |
|---|---|
| Direccion | SHORT |
| Apalancamiento | 3x |
| Margen | ISOLATED |
| Valor por orden | 8 USDT |
| Posiciones abiertas maximas | 2 |
| Take Profit | 0.37 % - 0.5 % |
| Stop Loss | Desactivado por defecto (5 % si se activa) |
| Cooldown por par | 72 horas |
| Volumen minimo 24h | 70,000 USDT |

Los valores se pueden ajustar en `ModelPamv2Agent.py` (diccionario `self.config`) y en `data/bot_config.json`, que se crea automaticamente en la primera ejecucion.

---

## Estructura del proyecto

```
.
|-- ModelPamv2Agent.py          Script principal (deteccion, filtros, agentes y ejecucion)
|-- config_local.py             Carga credenciales y opciones desde .env
|-- .env.example                Plantilla de variables de entorno
|-- bot_config.example.json     Ejemplo de configuracion dinamica
|-- requirements.txt
|-- agents/
|   `-- MarketStructureAgent.py
|-- filters/
|   `-- bybit_fixed_filter.py
|-- strategies/
|   `-- bybit_fixed_bot.py
|-- assets/sounds/              Sonido de alerta opcional
`-- data/                       Bases de datos SQLite y config generadas en ejecucion (ignoradas por git)
```

---

## Instalacion

Requisitos: Python 3.10 o superior.

```bash
git clone https://github.com/bitcoinalexis/AngyPanterBot.git
cd AngyPanterBot
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate
pip install -r requirements.txt
```

> En Windows clona el repositorio en una ruta corta (por ejemplo `D:\AngyPanterBot`) para evitar el error `Filename too long`.

## Configuracion

1. Copia `.env.example` a `.env`.
2. Completa tus datos:

```env
BYBIT_API_KEY=tu_api_key
BYBIT_API_SECRET=tu_api_secret
BYBIT_TESTNET=false
EXECUTE_REAL_TRADES=false
PLAY_NOTIFICATION_SOUND=false
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```

- `EXECUTE_REAL_TRADES=false`: el bot solo detecta y registra senales, **no** abre ordenes.
- `EXECUTE_REAL_TRADES=true`: el bot opera con dinero real.
- Telegram es opcional; si los campos estan vacios no se envian notificaciones.
- Crea la API key en Bybit con permisos de **Contract Trading** y, por seguridad, **sin permisos de retiro** y restringida a tu IP.

**Nunca subas tu archivo `.env` a GitHub** (ya esta incluido en `.gitignore`).

## Ejecucion

```bash
python ModelPamv2Agent.py
```

Las senales, decisiones de los agentes y posiciones se guardan en `data/DBModelPamv2Agent.db` y `data/DBRegistrosPamv2Agent.db`.

---

## Resultados (winrate)

Resultados reales en cuenta de Bybit entre el **23 y el 29 de enero de 2026**:

| Metrica | Valor |
|---|---|
| Operaciones cerradas | 41 |
| Ganadoras | 31 |
| Perdedoras | 10 |
| **Winrate** | **75.6 %** |
| Ganancia media por operacion ganadora | +0.52 % (sobre precio, sin apalancamiento) |
| Perdida media por operacion perdedora | -3.10 % (sobre precio, sin apalancamiento) |
| Resultado neto acumulado | -14.75 % (sin apalancamiento) |
| Resultado neto sin la peor operacion | +13.44 % |

**Lectura honesta de los datos:** el winrate es alto, pero el bot gana poco en cada acierto (TP pequeno) y, al no tener Stop Loss activado, una sola operacion (CLANKERUSDT, -28 %) borro todas las ganancias del periodo. Una muestra de 41 operaciones en 6 dias es pequena y no garantiza resultados futuros.

---

## Que falta por mejorar

- [ ] **Gestion de riesgo:** activar Stop Loss dinamico (por ATR o estructura) o un trailing stop; es la mejora mas urgente.
- [ ] **Relacion riesgo/beneficio:** el TP de ~0.4 % frente a perdidas sin limite hace que el sistema dependa de un winrate muy alto.
- [ ] **Backtesting:** crear un modulo de backtest reproducible con datos historicos antes de operar en real.
- [ ] **Filtro de pumps extremos:** detectar continuaciones fuertes (listados nuevos, noticias, short squeeze) y evitar entrar en contra.
- [ ] **Modelo ML:** entrenar y versionar `trading_model.pkl` con el historial de operaciones; actualmente el filtro ML aprueba por defecto.
- [ ] **Codigo:** dividir `ModelPamv2Agent.py` (mas de 5,000 lineas) en modulos (deteccion, agentes, ejecucion, persistencia).
- [ ] **Notificaciones:** reactivar la notificacion de apertura por Telegram (actualmente solo se notifica el cierre).
- [ ] **Configuracion:** mover todos los parametros de trading a un unico archivo de configuracion.
- [ ] **Panel de control:** dashboard web para ver senales, posiciones y metricas en tiempo real.
- [ ] **Tests automatizados** y soporte completo para testnet.

---

## Colaborar

Si quieres aportar ideas, mejoras o reportar resultados, unete al grupo de Telegram:

**https://t.me/+if5QgjMlfFtkNjkx**

Tambien puedes abrir un *issue* o enviar un *pull request* en este repositorio.
