"""
Filtro que utiliza bybit_fixed_bot.py para validar señales
Wrapper síncrono para la función asíncrona de análisis
"""
import asyncio
import sys
import os
from typing import Dict, Any, Optional

# Agregar directorio padre al path (donde está bybit_fixed_bot.py)
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)  # Directorio donde está bybit_fixed_bot.py
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from strategies.bybit_fixed_bot import BybitFixedStrategy


class BybitFixedFilter:
    """
    Filtro que utiliza bybit_fixed_bot para validar señales
    Requiere: Acción BUY con confianza > 83%
    """
    
    def __init__(self, testnet: bool = False, interval: str = '1h'):
        """
        Inicializar filtro
        
        Args:
            testnet: Si usar testnet o producción
            interval: Intervalo de tiempo para análisis (1h, 4h, etc)
        """
        self.strategy = BybitFixedStrategy(testnet)
        self.interval = interval
        self.testnet = testnet
        
    def analyze_symbol_sync(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Analizar símbolo de forma síncrona (wrapper para función asíncrona)
        
        Args:
            symbol: Símbolo a analizar (ej: "BTCUSDT")
            
        Returns:
            Dict con:
                - action: "BUY", "SELL", o "HOLD"
                - confidence: float entre 0 y 1
                - current_price: float precio actual
                - prediction: dict con predicción ML (opcional)
            None si hay error
        """
        try:
            print(f"🔄 Iniciando análisis síncrono para {symbol}...")
            
            # Ejecutar función asíncrona en nuevo loop
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            
            try:
                print(f"⏳ Ejecutando análisis asíncrono para {symbol}...")
                result = loop.run_until_complete(
                    self._analyze_symbol_async(symbol)
                )
                
                if result is None:
                    print(f"⚠️ Análisis para {symbol} retornó None")
                else:
                    print(f"✅ Análisis completado para {symbol}: {result.get('action', 'UNKNOWN')} - {result.get('confidence', 0):.1%}")
                
                return result
            finally:
                loop.close()
                
        except Exception as e:
            print(f"❌ Error en filtro bybit_fixed para {symbol}: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    async def _analyze_symbol_async(self, symbol: str) -> Optional[Dict[str, Any]]:
        """
        Analizar símbolo de forma asíncrona (llamada interna)
        """
        try:
            # Preferencias de categoría
            preferred_categories = ['inverse', 'linear', 'spot'] if symbol.endswith('USD') else ['linear', 'spot', 'inverse']
            
            # Resolver precisión
            await self.strategy._resolve_precision(symbol, preferred_categories)
            
            # Obtener precio actual
            current_price = await self.strategy.get_current_price(symbol, preferred_categories)
            if current_price == 0:
                print(f"⚠️ No se pudo obtener precio para {symbol}")
                return None
            
            # Obtener datos históricos
            df = await self.strategy.get_historical_data(symbol, self.interval, 100, preferred_categories)
            if df.empty:
                print(f"⚠️ No se pudieron obtener datos históricos para {symbol}")
                return None
            
            # Calcular indicadores
            indicators = self.strategy.calculate_indicators(df)
            if not indicators:
                print(f"⚠️ No se pudieron calcular indicadores para {symbol}")
                return None
            
            # Generar señal técnica
            signal, confidence = self.strategy.generate_signal(indicators, current_price)
            
            # Predicción ML (opcional)
            prediction = None
            if len(df) >= 50:
                try:
                    if self.strategy.predictor.train(df):
                        prediction = self.strategy.predictor.predict(df)
                except Exception as e:
                    print(f"⚠️ Error en predicción ML para {symbol}: {e}")
            
            # Reconciliación de señales (Técnica vs ML) - COPIADO DE bybit_fixed_bot.py
            final_action = signal
            final_conf = confidence
            
            if prediction:
                ml_action = prediction['direction']
                ml_conf = prediction['confidence']
                ml_move = abs(prediction['price_change_percent'])
                
                HIGH_CONF = 0.75
                MIN_MOVE = 0.30
                
                if ml_action != signal:
                    if ml_conf >= HIGH_CONF and ml_move >= MIN_MOVE:
                        final_action = ml_action
                        final_conf = min(0.99, (ml_conf * 0.7 + confidence * 0.3))
                    else:
                        final_action = 'HOLD'
                        final_conf = max(0.5, (confidence + ml_conf) / 2.0)
                else:
                    # Consenso: aumentar confianza
                    final_conf = min(0.99, (confidence * 0.5 + ml_conf * 0.5))
            
            return {
                'action': final_action,
                'confidence': final_conf,
                'current_price': current_price,
                'signal_technical': signal,
                'confidence_technical': confidence,
                'prediction': prediction,
                'indicators': indicators
            }
            
        except Exception as e:
            print(f"❌ Error analizando {symbol}: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def validate_signal(self, symbol: str, required_action: str = "BUY", min_confidence: float = 0.83) -> Dict[str, Any]:
        """
        Validar señal según criterios específicos
        
        Args:
            symbol: Símbolo a validar
            required_action: Acción requerida ("SELL", "BUY", "HOLD")
            min_confidence: Confianza mínima requerida (0.83 = 83%)
            
        Returns:
            Dict con:
                - approved: bool si cumple criterios
                - action: acción detectada
                - confidence: confianza (0-1)
                - current_price: precio actual
                - reason: razón de aprobación/rechazo
        """
        result = self.analyze_symbol_sync(symbol)
        
        if result is None:
            return {
                'approved': False,
                'action': None,
                'confidence': 0.0,
                'current_price': 0.0,
                'reason': 'Error al analizar símbolo'
            }
        
        action = result.get('action', 'HOLD')
        confidence = result.get('confidence', 0.0)
        current_price = result.get('current_price', 0.0)
        
        # Validar criterios
        if action == required_action and confidence >= min_confidence:
            return {
                'approved': True,
                'action': action,
                'confidence': confidence,
                'current_price': current_price,
                'reason': f'Cumple criterios: {action} con {confidence:.1%} confianza',
                'full_result': result
            }
        else:
            reason = f'No cumple criterios: Acción={action} (requerido={required_action}), Confianza={confidence:.1%} (requerido={min_confidence:.1%})'
            return {
                'approved': False,
                'action': action,
                'confidence': confidence,
                'current_price': current_price,
                'reason': reason,
                'full_result': result
            }

