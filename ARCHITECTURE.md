# Arquitectura del Sistema — AngyPanterBot

## 1. Propósito

Este documento describe la arquitectura del sistema de trading automatizado AngyPanterBot, enfocado en futuros USDT de Bybit y metales preciosos (XAUUSD) mediante MT5/Exness. El sistema detecta señales de reversión de pumps y ejecuta operaciones SHORT/LONG con gestión de riesgo parametrizable.

Estado: **en migración desde arquitectura monolítica hacia diseño modular por capas.**

---

## 2. Estado Actual

El componente principal, `ModelPamv2Agent.py`, concentra 5.313 líneas que incluyen:

- Adquisición de datos de mercado (Bybit API).
- Detección de pumps y cálculo de pump score.
- Filtros (BybitFixedFilter, AdaptiveRiskFilter, TradingMLFilter).
- Agentes de IA (FundingRateTrendAgent, MarketContextAgent, DualAgentDecisionMaker, MarketStructureAgent).
- Ejecución de órdenes, Take Profit, Stop Loss.
- Persistencia SQLite, notificaciones Telegram y sonido.
- Bucle principal de monitoreo.

Esta concentración de responsabilities genera alto acoplamiento y dificulta la realización de pruebas automatizadas y la optimización de parámetros.

---

## 3. Arquitectura Objetivo

El sistema se organiza en capas con dependencias hacia el interior:

```
src/
├── core/            # Modelos de datos, configuración, contratos
├── brokers/         # Clientes de exchanges (Bybit, MT5/Exness)
├── market_data/     # Proveedores de datos históricos y en tiempo real
├── strategies/      # Lógica de detección y generación de señales
├── risk/            # Gestión de riesgo, TP/SL, position sizing
├── execution/       # Ejecución de órdenes
├── persistence/     # Repositorios de datos (SQLite)
├── notifications/   # Telegram y alertas sonoras
└── orchestration/   # Coordinación del flujo y bucle principal
```

### 3.1 Regla de dependencias

- Las capas externas dependen de las internas.
- La lógica de negocio no depende de frameworks ni de clientes HTTP concretos.
- Los agentes y filtros consumen interfaces, no implementaciones.

---

## 4. Componentes Implementados

### 4.1 Capa Core (`core/models.py`)

- `TradingConfig`: configuración tipada por símbolo y estrategia.
- `Signal`: representación de una señal generada.
- `Trade`: representación de una operación.
- `Candle`: vela OHLCV.
- `ConfigLoader`: carga parámetros óptimos desde `config/strategy_params.json`.

### 4.2 Capa Brokers (`brokers/bybit_client.py`)

- `BybitClient`: abstracción para obtención de tickers y klines históricos de Bybit, con paginación por `endTime`.

### 4.3 Capa Persistence (`persistence/repository.py`)

- `SignalRepository`: almacenamiento y consulta de señales y operaciones en SQLite.

### 4.4 Capa Strategies (`strategies/dual_strategy.py`)

Dos estrategias seleccionables mediante switch:

| Estrategia | Características |
|------------|-----------------|
| `PUMP_REVERSAL` | Pocas señales, alto filtro, SHORT, timeframes 4h/1h |
| `SCALPING_MULTI_TF` | Alta frecuencia, SHORT/LONG, confirmación multi-timeframe |

`SignalDetector` evalúa cada vela y retorna señal, dirección, score y metadata.

### 4.5 Configuración de Parámetros (`config/strategy_params.json`)

Parámetros óptimos calculados mediante backtesting con datos históricos reales:

| Símbolo | Estrategia | Timeframe | TP | SL | PF | PnL |
|---------|------------|-----------|-----|-----|-----|-----|
| BTCUSDT | PUMP_REVERSAL | 4h | 0.1% | 0.25% | 3.351 | +135.2% |
| BTCUSDT | SCALPING_MULTI_TF | 1h | 0.2% | 0.5% | 1.095 | +111.0% |
| XAUUSDT | SCALPING_MULTI_TF | 1h | 0.5% | 0.2% | 1.242 | +68.0% |
| XAUUSDT | SCALPING_MULTI_TF | 15m | 0.5% | 0.5% | 1.147 | +96.5% |

---

## 5. Backtesting

Los módulos de backtesting en `backtest/` utilizan datos históricos reales de Binance (BTCUSDT) y Bybit (XAUUSDT), sin look-ahead, e incluyen:

- Indicadores: EMA, MACD, Squeeze Momentum, Bollinger Bands, RSI.
- Conceptos de price action: Order Blocks, FVG, IFVG, Liquidity Sweeps.
- Simulación de entradas TP/SL y cálculo de métricas: winrate, profit factor, expectancy, total PnL y max drawdown.
- Optimización de parámetros mediante grid search con reutilización de datos descargados.

Los resultados se documentan en `.agents/findings/`.

---

## 6. Estados y Convenciones

### 6.1 Ramas (GitFlow)

- `main`: producción (tags de versión).
- `Develop`: integración.
- `feature/*`: desarrolladas desde `Develop`, integradas vía PR.
- `release/*`: preparación de versiones.
- `hotfix/*`: correcciones sobre `main`.
- `Tesnet`: entorno de pruebas.

### 6.2 Seguridad

- Las credenciales se obtienen desde variables de entorno (`.env`).
- `.env` y bases de datos están excluidos por `.gitignore`.
- No existen claves API hardcodeadas en el repositorio.

---

## 7. Trabajo Pendiente

1. Migración incremental de `ModelPamv2Agent.py` hacia los módulos `brokers`, `market_data`, `risk`, `execution`, `persistence` y `orchestration`.
2. Integración de MT5/Exness para validación con spreads y comisiones reales.
3. Optimización del max drawdown en XAUUSD (actualmente 81.5% en 15m y 15% en 1h).
4. Implementación de position sizing con riesgo fijo por operación.
5. Validación walk-forward para reducir riesgo de sobreajuste.
6. Pruebas automatizadas y CI.
