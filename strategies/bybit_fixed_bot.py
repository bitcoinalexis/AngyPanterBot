"""
Bot de Trading para Bybit - Versión Corregida
Prueba diferentes categorías y parámetros automáticamente
"""

import asyncio
import aiohttp
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler
import warnings
warnings.filterwarnings('ignore')
from decimal import Decimal

class BybitFixedAPI:
    """Cliente corregido para Bybit API V5"""
    
    def __init__(self, testnet: bool = False):
        self.testnet = testnet
        
        if testnet:
            self.base_url = "https://api-testnet.bybit.com"
        else:
            self.base_url = "https://api.bybit.com"
            
        self.session = None
        
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
        
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
            
    async def get_ticker(self, symbol: str, categories: list | None = None) -> dict:
        """Obtener información del ticker actual, probando categorías en orden preferido."""
        try:
            url = f"{self.base_url}/v5/market/tickers"
            
            # Probar diferentes categorías
            categories = categories or ['linear', 'spot', 'inverse']
            
            for category in categories:
                params = {
                    'category': category,
                    'symbol': symbol
                }
                
                # print(f"DEBUG: Trying ticker with category: {category}")
                
                async with self.session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get('retCode') == 0 and data['result']['list']:
                            # print(f"SUCCESS: Ticker found with category: {category}")
                            return data['result']['list'][0]
                        # else:
                        #     print(f"DEBUG: Category {category} failed: {data.get('retMsg')}")
                    # else:
                    #     print(f"DEBUG: Category {category} HTTP error: {response.status}")
                        
            return {}
                    
        except Exception as e:
            print(f"ERROR: Error obteniendo ticker: {e}")
            return {}
            
    async def get_klines(self, symbol: str, interval: str, limit: int = 200, categories: list | None = None) -> list:
        """Obtener datos históricos de klines, probando categorías/variantes."""
        try:
            url = f"{self.base_url}/v5/market/kline"
            
            # Probar diferentes combinaciones
            preferred = categories or ['linear', 'spot', 'inverse']
            test_configs = [
                *[{'category': c, 'symbol': symbol, 'interval': interval, 'limit': limit} for c in preferred],
                # Probar con diferentes intervalos
                *[{'category': c, 'symbol': symbol, 'interval': '60', 'limit': limit} for c in preferred if c in ('linear','spot','inverse')],
                # Probar con símbolo diferente
                {'category': 'linear', 'symbol': 'BTCUSDT', 'interval': interval, 'limit': limit},
                {'category': 'spot', 'symbol': 'BTCUSDT', 'interval': interval, 'limit': limit},
            ]
            
            for i, params in enumerate(test_configs):
                # print(f"DEBUG: Trying config {i+1}: {params}")
                
                async with self.session.get(url, params=params) as response:
                    # print(f"DEBUG: Response status: {response.status}")
                    
                    if response.status == 200:
                        data = await response.json()
                        # print(f"DEBUG: Response retCode: {data.get('retCode')}")
                        # print(f"DEBUG: Response retMsg: {data.get('retMsg')}")
                        
                        if data.get('retCode') == 0:
                            klines = data['result']['list']
                            # print(f"SUCCESS: Got {len(klines)} klines with config {i+1}")
                            
                            if len(klines) > 0:
                                # print(f"SUCCESS: First kline: {klines[0]}")
                                return klines
                            # else:
                            #     print(f"WARNING: Config {i+1} returned 0 klines")
                        # else:
                        #     print(f"ERROR: Config {i+1} API error: {data.get('retMsg')}")
                    # else:
                    #     text = await response.text()
                    #     print(f"ERROR: Config {i+1} HTTP {response.status}: {text[:200]}")
                        
            print("ERROR: All configurations failed")
            return []
                    
        except Exception as e:
            print(f"ERROR: Exception in get_klines: {e}")
            import traceback
            traceback.print_exc()
            return []

    async def get_orderbook(self, symbol: str, limit: int = 50, categories: list | None = None) -> dict:
        """Obtener orderbook probando categorías comunes (linear, spot, inverse)."""
        try:
            url = f"{self.base_url}/v5/market/orderbook"
            categories = categories or ['linear', 'spot', 'inverse']
            for category in categories:
                params = {
                    'category': category,
                    'symbol': symbol,
                    'limit': limit
                }
                async with self.session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get('retCode') == 0 and 'result' in data and data['result']:
                            result = data['result']
                            return {
                                'category': category,
                                'b': result.get('b', []),
                                'a': result.get('a', [])
                            }
            return {}
        except Exception as e:
            print(f"ERROR: Exception in get_orderbook: {e}")
            import traceback
            traceback.print_exc()
            return {}

    async def get_instrument_info(self, symbol: str, categories: list | None = None) -> dict:
        """Obtener metadatos del instrumento (incluye tickSize)."""
        try:
            url = f"{self.base_url}/v5/market/instruments-info"
            categories = categories or ['linear', 'spot', 'inverse']
            for category in categories:
                params = {
                    'category': category,
                    'symbol': symbol
                }
                async with self.session.get(url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        if data.get('retCode') == 0 and data.get('result') and data['result'].get('list'):
                            info = data['result']['list'][0]
                            info['category'] = category
                            return info
            return {}
        except Exception as e:
            print(f"ERROR: Exception in get_instrument_info: {e}")
            import traceback
            traceback.print_exc()
            return {}

class TechnicalIndicators:
    """Indicadores técnicos manuales"""
    
    @staticmethod
    def calculate_rsi(prices: np.ndarray, period: int = 14) -> np.ndarray:
        """Calcular RSI"""
        try:
            deltas = np.diff(prices)
            gains = np.where(deltas > 0, deltas, 0)
            losses = np.where(deltas < 0, -deltas, 0)
            
            avg_gains = np.convolve(gains, np.ones(period), 'valid') / period
            avg_losses = np.convolve(losses, np.ones(period), 'valid') / period
            
            rs = avg_gains / (avg_losses + 1e-10)
            rsi = 100 - (100 / (1 + rs))
            
            rsi_full = np.full(len(prices), np.nan)
            rsi_full[period:] = rsi
            
            return rsi_full
        except:
            return np.full(len(prices), 50.0)
            
    @staticmethod
    def calculate_macd(prices: np.ndarray, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple:
        """Calcular MACD"""
        try:
            ema_fast = TechnicalIndicators.calculate_ema(prices, fast)
            ema_slow = TechnicalIndicators.calculate_ema(prices, slow)
            macd_line = ema_fast - ema_slow
            signal_line = TechnicalIndicators.calculate_ema(macd_line, signal)
            histogram = macd_line - signal_line
            
            return macd_line, signal_line, histogram
        except:
            return np.zeros(len(prices)), np.zeros(len(prices)), np.zeros(len(prices))
            
    @staticmethod
    def calculate_ema(prices: np.ndarray, period: int) -> np.ndarray:
        """Calcular EMA"""
        try:
            alpha = 2.0 / (period + 1)
            ema = np.zeros_like(prices)
            ema[0] = prices[0]
            
            for i in range(1, len(prices)):
                ema[i] = alpha * prices[i] + (1 - alpha) * ema[i-1]
                
            return ema
        except:
            return prices
            
    @staticmethod
    def calculate_bollinger_bands(prices: np.ndarray, period: int = 20, std_dev: float = 2.0) -> tuple:
        """Calcular Bollinger Bands"""
        try:
            sma = np.convolve(prices, np.ones(period), 'valid') / period
            std = np.array([np.std(prices[i:i+period]) for i in range(len(prices)-period+1)])
            
            upper_band = sma + (std * std_dev)
            lower_band = sma - (std * std_dev)
            
            upper_full = np.full(len(prices), np.nan)
            lower_full = np.full(len(prices), np.nan)
            sma_full = np.full(len(prices), np.nan)
            
            upper_full[period-1:] = upper_band
            lower_full[period-1:] = lower_band
            sma_full[period-1:] = sma
            
            return upper_full, sma_full, lower_full
        except:
            return prices, prices, prices

    @staticmethod
    def calculate_atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> np.ndarray:
        """Calcular Average True Range (ATR)"""
        try:
            prev_close = np.roll(close, 1)
            prev_close[0] = close[0]
            tr_1 = high - low
            tr_2 = np.abs(high - prev_close)
            tr_3 = np.abs(low - prev_close)
            true_range = np.maximum(tr_1, np.maximum(tr_2, tr_3))
            atr = np.zeros_like(true_range)
            atr[:period] = np.nan
            if len(true_range) > period:
                atr[period] = np.mean(true_range[1:period+1])
                for i in range(period+1, len(true_range)):
                    atr[i] = (atr[i-1] * (period - 1) + true_range[i]) / period
            return atr
        except:
            return np.full(len(close), np.nan)

    @staticmethod
    def calculate_adx(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> tuple:
        """Calcular ADX y +/-DI"""
        try:
            up_move = high - np.roll(high, 1)
            down_move = np.roll(low, 1) - low
            up_move[0] = 0
            down_move[0] = 0

            plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
            minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)

            tr = TechnicalIndicators.calculate_atr(high, low, close, period)
            tr_safe = np.where(np.isnan(tr) | (tr == 0), 1e-10, tr)

            plus_di = 100 * TechnicalIndicators._ema(plus_dm, period) / tr_safe
            minus_di = 100 * TechnicalIndicators._ema(minus_dm, period) / tr_safe
            dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di + 1e-10)
            adx = TechnicalIndicators._ema(dx, period)
            return adx, plus_di, minus_di
        except:
            length = len(close)
            return np.full(length, np.nan), np.full(length, np.nan), np.full(length, np.nan)

    @staticmethod
    def calculate_stochastic(high: np.ndarray, low: np.ndarray, close: np.ndarray, k_period: int = 14, d_period: int = 3) -> tuple:
        """Calcular Stochastic Oscillator (%K, %D)"""
        try:
            highest_high = np.array([np.max(high[max(0, i-k_period+1):i+1]) for i in range(len(high))])
            lowest_low = np.array([np.min(low[max(0, i-k_period+1):i+1]) for i in range(len(low))])
            denom = (highest_high - lowest_low)
            denom = np.where(denom == 0, 1e-10, denom)
            k = 100 * (close - lowest_low) / denom
            d = TechnicalIndicators._sma(k, d_period)
            return k, d
        except:
            length = len(close)
            return np.full(length, np.nan), np.full(length, np.nan)

    @staticmethod
    def calculate_vwap(high: np.ndarray, low: np.ndarray, close: np.ndarray, volume: np.ndarray) -> np.ndarray:
        """Calcular VWAP (Volume Weighted Average Price)"""
        try:
            typical_price = (high + low + close) / 3.0
            cum_tp_vol = np.cumsum(typical_price * volume)
            cum_vol = np.cumsum(volume)
            vwap = cum_tp_vol / np.where(cum_vol == 0, 1e-10, cum_vol)
            return vwap
        except:
            return close

    @staticmethod
    def _ema(values: np.ndarray, period: int) -> np.ndarray:
        alpha = 2.0 / (period + 1)
        ema = np.zeros_like(values, dtype=float)
        ema[0] = values[0]
        for i in range(1, len(values)):
            ema[i] = alpha * values[i] + (1 - alpha) * ema[i-1]
        return ema

    @staticmethod
    def _sma(values: np.ndarray, period: int) -> np.ndarray:
        if period <= 1:
            return values
        kernel = np.ones(period) / period
        sma = np.convolve(values, kernel, mode='same')
        return sma

class PricePredictor:
    """Predictor de precios usando Random Forest"""
    
    def __init__(self):
        self.model = RandomForestRegressor(n_estimators=100, random_state=42)
        self.scaler = StandardScaler()
        self.is_trained = False
        
    def prepare_features(self, df: pd.DataFrame) -> np.ndarray:
        """Preparar características para el modelo"""
        try:
            close_prices = df['close'].values
            
            rsi = TechnicalIndicators.calculate_rsi(close_prices)
            macd, macd_signal, macd_hist = TechnicalIndicators.calculate_macd(close_prices)
            bb_upper, bb_middle, bb_lower = TechnicalIndicators.calculate_bollinger_bands(close_prices)
            ema_9 = TechnicalIndicators.calculate_ema(close_prices, 9)
            ema_21 = TechnicalIndicators.calculate_ema(close_prices, 21)
            
            price_change = np.diff(close_prices, prepend=close_prices[0])
            volume_change = np.diff(df['volume'].values, prepend=df['volume'].values[0])
            
            features = np.column_stack([
                close_prices,
                rsi,
                macd,
                macd_signal,
                bb_upper,
                bb_middle,
                bb_lower,
                ema_9,
                ema_21,
                price_change,
                volume_change,
                df['volume'].values
            ])
            
            valid_mask = ~np.isnan(features).any(axis=1)
            features = features[valid_mask]
            
            return features, valid_mask
            
        except Exception as e:
            print(f"ERROR: Error preparando características: {e}")
            return np.array([]), np.array([])
            
    def train(self, df: pd.DataFrame) -> bool:
        """Entrenar el modelo"""
        try:
            if len(df) < 50:
                print("WARNING: Datos insuficientes para entrenar el modelo")
                return False
                
            features, valid_mask = self.prepare_features(df)
            
            if len(features) < 20:
                print("WARNING: Características insuficientes después de limpieza")
                return False
                
            close_prices = df['close'].values[valid_mask]
            target = close_prices[1:]
            features = features[:-1]
            
            if len(features) < 10:
                print("WARNING: Datos insuficientes después de crear target")
                return False
                
            features_scaled = self.scaler.fit_transform(features)
            self.model.fit(features_scaled, target)
            self.is_trained = True
            
            # print(f"OK: Modelo entrenado con {len(features)} muestras")
            return True
            
        except Exception as e:
            print(f"ERROR: Error entrenando modelo: {e}")
            return False
            
    def predict(self, df: pd.DataFrame) -> dict:
        """Hacer predicción"""
        try:
            if not self.is_trained:
                print("WARNING: Modelo no entrenado")
                return None
                
            features, valid_mask = self.prepare_features(df)
            
            if len(features) == 0:
                print("WARNING: No se pudieron preparar características")
                return None
                
            last_features = features[-1:].reshape(1, -1)
            last_features_scaled = self.scaler.transform(last_features)
            
            predicted_price = self.model.predict(last_features_scaled)[0]
            current_price = df['close'].iloc[-1]
            
            tree_predictions = [tree.predict(last_features_scaled)[0] for tree in self.model.estimators_]
            confidence = 1.0 - (np.std(tree_predictions) / np.mean(tree_predictions))
            confidence = max(0.0, min(1.0, confidence))
            
            if predicted_price > current_price * 1.001:
                direction = "BUY"
            elif predicted_price < current_price * 0.999:
                direction = "SELL"
            else:
                direction = "HOLD"
                
            return {
                'predicted_price': predicted_price,
                'current_price': current_price,
                'direction': direction,
                'confidence': confidence,
                'price_change_percent': ((predicted_price - current_price) / current_price) * 100
            }
            
        except Exception as e:
            print(f"ERROR: Error haciendo predicción: {e}")
            return None

class BybitFixedStrategy:
    """Estrategia de análisis para Bybit (versión corregida)"""
    
    def __init__(self, testnet: bool = False):
        self.api = BybitFixedAPI(testnet)
        self.predictor = PricePredictor()
        self.tick_size = None
        self.price_decimals = 2

    async def _resolve_precision(self, symbol: str, categories: list | None = None) -> None:
        """Resuelve y guarda `tick_size` y `price_decimals` del símbolo."""
        try:
            async with self.api:
                info = await self.api.get_instrument_info(symbol, categories)
            if not info:
                return
            # Bybit V5 price filter: may come under priceFilter or directly tickSize
            tick = None
            price_filter = info.get('priceFilter') or {}
            if isinstance(price_filter, dict):
                tick = price_filter.get('tickSize') or price_filter.get('tick_size')
            if not tick:
                tick = info.get('tickSize') or info.get('quotePrecision')
            if not tick:
                return
            try:
                d = Decimal(str(tick))
                self.tick_size = float(d)
                self.price_decimals = max(0, -d.as_tuple().exponent)
                # Cap a razonable máximo para impresión
                if self.price_decimals > 20:
                    self.price_decimals = 20
            except Exception:
                pass
        except Exception as e:
            print(f"WARNING: No se pudo resolver precisión: {e}")

    def _round_to_tick(self, value: float) -> float:
        if not self.tick_size or self.tick_size <= 0:
            return value
        # Redondear al múltiplo más cercano del tick
        ticks = round(value / self.tick_size)
        return ticks * self.tick_size

    def _fmt_price(self, value: float) -> str:
        rounded = self._round_to_tick(float(value))
        return f"{rounded:,.{self.price_decimals}f}"
        
    async def get_current_price(self, symbol: str, categories: list | None = None) -> float:
        """Obtener precio actual"""
        try:
            async with self.api:
                ticker = await self.api.get_ticker(symbol, categories)
                if ticker and 'lastPrice' in ticker:
                    return float(ticker['lastPrice'])
                return 0.0
        except Exception as e:
            print(f"ERROR: Error obteniendo precio: {e}")
            return 0.0
            
    async def get_historical_data(self, symbol: str, interval: str = '1h', limit: int = 100, categories: list | None = None) -> pd.DataFrame:
        """Obtener datos históricos"""
        try:
            async with self.api:
                klines = await self.api.get_klines(symbol, interval, limit, categories)
                
                if not klines:
                    print("ERROR: No se pudieron obtener datos históricos")
                    return pd.DataFrame()
                    
                # print(f"DEBUG: Processing {len(klines)} klines")
                
                data = []
                for kline in klines:
                    try:
                        data.append({
                            'timestamp': float(kline[0]) / 1000,
                            'open': float(kline[1]),
                            'high': float(kline[2]),
                            'low': float(kline[3]),
                            'close': float(kline[4]),
                            'volume': float(kline[5])
                        })
                    except (IndexError, ValueError) as e:
                        # print(f"WARNING: Error procesando kline: {kline}, Error: {e}")
                        continue
                    
                if not data:
                    print("ERROR: No se pudieron procesar los datos de klines")
                    return pd.DataFrame()
                    
                df = pd.DataFrame(data)
                df = df.sort_values('timestamp').reset_index(drop=True)
                # print(f"OK: Obtenidos {len(df)} datos históricos para {symbol}")
                return df
                
        except Exception as e:
            print(f"ERROR: Error obteniendo datos históricos: {e}")
            import traceback
            traceback.print_exc()
            return pd.DataFrame()
            
    def calculate_indicators(self, df: pd.DataFrame) -> dict:
        """Calcular indicadores técnicos"""
        try:
            if len(df) < 50:
                return {}
                
            close_prices = df['close'].values
            high_prices = df['high'].values
            low_prices = df['low'].values
            volume = df['volume'].values
            
            rsi = TechnicalIndicators.calculate_rsi(close_prices)
            macd, macd_signal, macd_hist = TechnicalIndicators.calculate_macd(close_prices)
            bb_upper, bb_middle, bb_lower = TechnicalIndicators.calculate_bollinger_bands(close_prices)
            ema_9 = TechnicalIndicators.calculate_ema(close_prices, 9)
            ema_21 = TechnicalIndicators.calculate_ema(close_prices, 21)
            atr = TechnicalIndicators.calculate_atr(high_prices, low_prices, close_prices)
            adx, plus_di, minus_di = TechnicalIndicators.calculate_adx(high_prices, low_prices, close_prices)
            stoch_k, stoch_d = TechnicalIndicators.calculate_stochastic(high_prices, low_prices, close_prices)
            vwap = TechnicalIndicators.calculate_vwap(high_prices, low_prices, close_prices, volume)
            
            indicators = {
                'rsi': rsi[-1] if len(rsi) > 0 and not np.isnan(rsi[-1]) else 50,
                'macd': macd[-1] if len(macd) > 0 and not np.isnan(macd[-1]) else 0,
                'macd_signal': macd_signal[-1] if len(macd_signal) > 0 and not np.isnan(macd_signal[-1]) else 0,
                'bb_upper': bb_upper[-1] if len(bb_upper) > 0 and not np.isnan(bb_upper[-1]) else close_prices[-1],
                'bb_middle': bb_middle[-1] if len(bb_middle) > 0 and not np.isnan(bb_middle[-1]) else close_prices[-1],
                'bb_lower': bb_lower[-1] if len(bb_lower) > 0 and not np.isnan(bb_lower[-1]) else close_prices[-1],
                'ema_9': ema_9[-1] if len(ema_9) > 0 and not np.isnan(ema_9[-1]) else close_prices[-1],
                'ema_21': ema_21[-1] if len(ema_21) > 0 and not np.isnan(ema_21[-1]) else close_prices[-1],
                'atr': atr[-1] if len(atr) > 0 and not np.isnan(atr[-1]) else np.nan,
                'atr_pct': (atr[-1] / close_prices[-1] * 100.0) if len(atr) > 0 and not np.isnan(atr[-1]) else np.nan,
                'adx': adx[-1] if len(adx) > 0 and not np.isnan(adx[-1]) else np.nan,
                'plus_di': plus_di[-1] if len(plus_di) > 0 and not np.isnan(plus_di[-1]) else np.nan,
                'minus_di': minus_di[-1] if len(minus_di) > 0 and not np.isnan(minus_di[-1]) else np.nan,
                'stoch_k': stoch_k[-1] if len(stoch_k) > 0 and not np.isnan(stoch_k[-1]) else np.nan,
                'stoch_d': stoch_d[-1] if len(stoch_d) > 0 and not np.isnan(stoch_d[-1]) else np.nan,
                'vwap': vwap[-1] if len(vwap) > 0 and not np.isnan(vwap[-1]) else close_prices[-1],
            }
            
            return indicators
            
        except Exception as e:
            print(f"ERROR: Error calculando indicadores: {e}")
            return {}
            
    def generate_signal(self, indicators: dict, current_price: float) -> tuple:
        """Generar señal de trading"""
        try:
            signals = []
            
            rsi = indicators.get('rsi', 50)
            adx = indicators.get('adx', np.nan)
            atr_pct = indicators.get('atr_pct', np.nan)
            stoch_k = indicators.get('stoch_k', np.nan)
            stoch_d = indicators.get('stoch_d', np.nan)
            if rsi < 30:
                signals.append('BUY')
            elif rsi > 70:
                signals.append('SELL')
            else:
                signals.append('HOLD')
                
            macd = indicators.get('macd', 0)
            macd_signal = indicators.get('macd_signal', 0)
            if macd > macd_signal:
                signals.append('BUY')
            else:
                signals.append('SELL')
                
            ema_9 = indicators.get('ema_9', current_price)
            ema_21 = indicators.get('ema_21', current_price)
            if ema_9 > ema_21:
                signals.append('BUY')
            else:
                signals.append('SELL')
                
            bb_upper = indicators.get('bb_upper', current_price)
            bb_lower = indicators.get('bb_lower', current_price)
            if current_price < bb_lower:
                signals.append('BUY')
            elif current_price > bb_upper:
                signals.append('SELL')
            else:
                signals.append('HOLD')

            # Filtros de tendencia y volatilidad
            # Requerir tendencia mínima (ADX) y volatilidad suficiente (ATR%) para validar señales
            filters_pass = True
            if not np.isnan(adx) and adx < 18:  # tendencia débil
                filters_pass = False
            if not np.isnan(atr_pct) and atr_pct < 0.10:  # menos de 0.10% de rango -> ruido
                filters_pass = False

            # Confirmación estocástica (cruce %K sobre %D para BUY y viceversa)
            stoch_confirm = True
            if not np.isnan(stoch_k) and not np.isnan(stoch_d):
                last_cross_buy = stoch_k > stoch_d and stoch_k < 80
                last_cross_sell = stoch_k < stoch_d and stoch_k > 20
            else:
                last_cross_buy = False
                last_cross_sell = False
                
            buy_count = signals.count('BUY')
            sell_count = signals.count('SELL')
            hold_count = signals.count('HOLD')
            
            # Señal preliminar por mayoría
            if buy_count > sell_count and buy_count > hold_count:
                final_signal = 'BUY'
            elif sell_count > buy_count and sell_count > hold_count:
                final_signal = 'SELL'
            else:
                final_signal = 'HOLD'

            # Aplicar filtros
            if final_signal == 'BUY':
                if not filters_pass or (not last_cross_buy and adx < 22):
                    final_signal = 'HOLD'
            elif final_signal == 'SELL':
                if not filters_pass or (not last_cross_sell and adx < 22):
                    final_signal = 'HOLD'

            confidence = max(buy_count, sell_count, hold_count) / len(signals)
            return final_signal, confidence
                
        except Exception as e:
            print(f"ERROR: Error generando señal: {e}")
            return 'HOLD', 0.5
            
    async def analyze_symbol(self, symbol: str, interval: str = '1h'):
        """Analizar un símbolo"""
        try:
            print(f"\n{'='*60}")
            print(f"ANALIZANDO {symbol}")
            print(f"{'='*60}")
            # Preferencias de categoría: priorizar inverse si el símbolo termina en USD
            preferred_categories = ['inverse', 'linear', 'spot'] if symbol.endswith('USD') else ['linear', 'spot', 'inverse']
            # Resolver precisión antes de consultas y salidas
            await self._resolve_precision(symbol, preferred_categories)
            
            current_price = await self.get_current_price(symbol, preferred_categories)
            if current_price == 0:
                print("ERROR: No se pudo obtener el precio actual")
                return
                
            print(f"Precio Actual: ${self._fmt_price(current_price)}")
            
            df = await self.get_historical_data(symbol, interval, 100, preferred_categories)
            if df.empty:
                print("ERROR: No se pudieron obtener datos históricos")
                return
                
            print(f"Datos Históricos: {len(df)} períodos")
            
            indicators = self.calculate_indicators(df)
            if not indicators:
                print("ERROR: No se pudieron calcular indicadores")
                return
                
            signal, confidence = self.generate_signal(indicators, current_price)
            
            print(f"\nINDICADORES TÉCNICOS:")
            print(f"  RSI: {indicators.get('rsi', 0):.2f}")
            print(f"  MACD: {indicators.get('macd', 0):.4f}")
            print(f"  MACD Signal: {indicators.get('macd_signal', 0):.4f}")
            print(f"  EMA 9: ${self._fmt_price(indicators.get('ema_9', 0))}")
            print(f"  EMA 21: ${self._fmt_price(indicators.get('ema_21', 0))}")
            print(f"  BB Upper: ${self._fmt_price(indicators.get('bb_upper', 0))}")
            print(f"  BB Lower: ${self._fmt_price(indicators.get('bb_lower', 0))}")
            
            print(f"\nSEÑAL GENERADA (Técnica):")
            print(f"  Acción: {signal}")
            print(f"  Confianza: {confidence:.1%}")

            prediction = None
            if len(df) >= 50:
                try:
                    if self.predictor.train(df):
                        prediction = self.predictor.predict(df)
                        if prediction:
                            print(f"\nPREDICCIÓN ML:")
                            print(f"  Dirección: {prediction['direction']}")
                            print(f"  Precio Predicho: ${self._fmt_price(prediction['predicted_price'])}")
                            print(f"  Cambio: {prediction['price_change_percent']:+.2f}%")
                            print(f"  Confianza ML: {prediction['confidence']:.1%}")
                except Exception as e:
                    print(f"WARNING: Error en predicción ML: {e}")

            # Reconciliación de señales (Técnica vs ML)
            final_action = signal
            final_conf = confidence
            if prediction:
                ml_action = prediction['direction']
                ml_conf = prediction['confidence']
                ml_move = abs(prediction['price_change_percent'])

                # Reglas de reconciliación:
                # - Si hay contradicción y la confianza ML es alta y el movimiento esperado no es trivial,
                #   dar prioridad a ML. De lo contrario, mantener técnica o pasar a HOLD si hay fuerte desacuerdo.
                HIGH_CONF = 0.75
                MIN_MOVE = 0.30  # % mínimo de cambio esperado

                if ml_action != signal:
                    if ml_conf >= HIGH_CONF and ml_move >= MIN_MOVE:
                        final_action = ml_action
                        # combinar confianzas (media ponderada simple)
                        final_conf = min(0.99, (ml_conf * 0.7 + confidence * 0.3))
                    else:
                        # si la contradicción no es contundente, preferir neutralidad
                        final_action = 'HOLD'
                        final_conf = max(0.5, (confidence + ml_conf) / 2.0)
                else:
                    # Consenso: aumentar confianza
                    final_conf = min(0.99, (confidence * 0.5 + ml_conf * 0.5))

            print(f"\nRECOMENDACIÓN FINAL (Unificada):")
            print(f"  Acción: {final_action}")
            print(f"  Confianza: {final_conf:.1%}")
                    
            print(f"\n{'='*60}")
            print("ANÁLISIS COMPLETADO")
            print("NOTA: Solo análisis - NO se ejecutaron trades reales")
            print(f"{'='*60}")
            
        except Exception as e:
            print(f"ERROR: Error analizando {symbol}: {e}")

# Función principal
async def main():
    """Función principal"""
    print("Anyg - Bybit Fixed Bot")
    print("Basado en RoibalBot - Solo análisis")
    print("="*50)
    
    # CONFIGURACIÓN - CAMBIA AQUÍ
    SYMBOL = 'HYPEUSDT'  # Cambia aquí el par que quieres analizar
    INTERVAL = '4h'     # Cambia aquí el timeframe: 1m, 5m, 15m, 1h, 4h, 1d
    TESTNET = False     # Cambia a True para usar testnet
    
    print(f"Par a analizar: {SYMBOL}")
    print(f"Timeframe: {INTERVAL}")
    print(f"Testnet: {TESTNET}")
    print("="*50)
    
    strategy = BybitFixedStrategy(TESTNET)
    await strategy.analyze_symbol(SYMBOL, INTERVAL)

if __name__ == "__main__":
    asyncio.run(main())
