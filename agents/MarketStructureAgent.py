#!/usr/bin/env python3
"""
🧠 MARKET STRUCTURE AGENT - Análisis Avanzado de Estructura de Mercado

Este agente especializado detecta SEÑALES FALSAS analizando:
1. Open Interest (OI) - Detecta acumulación vs distribución
2. Funding Rate - Identifica sentimiento extremo y posibles reversal
3. Basis Rate - Spread entre spot y futures
4. Bid-Ask Spread - Liquidez real del mercado
5. Top Trader Ratios - Posicionamiento de ballenas
6. Long-Short Holder Ratio - Sentimiento retail vs profesional

🎯 OBJETIVO: Filtrar pumps falsos antes de ejecutar SHORT
"""

import time
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import statistics
from pybit.unified_trading import HTTP


class MarketStructureAgent:
    """
    🧠 Agente especializado en análisis de estructura de mercado
    para detectar y filtrar señales falsas
    """
    
    def __init__(self, client: HTTP):
        self.client = client
        self.name = "MarketStructureAgent"
        
        # Umbrales de detección
        self.thresholds = {
            # Open Interest
            'oi_spike_threshold': 15.0,  # % de incremento para considerar spike
            'oi_drop_threshold': -10.0,  # % de caída para considerar dump
            
            # Funding Rate
            'extreme_positive_funding': 0.01,  # 1% = extremadamente alcista
            'high_positive_funding': 0.005,     # 0.5% = muy alcista
            'neutral_funding_low': -0.001,
            'neutral_funding_high': 0.001,
            'high_negative_funding': -0.005,    # -0.5% = muy bajista
            
            # Basis Rate (spot vs futures)
            'extreme_contango': 2.0,  # 2% = premium extremo en futures
            'high_contango': 1.0,     # 1% = premium alto
            'backwardation': -0.5,    # -0.5% = descuento en futures
            
            # Bid-Ask Spread
            'illiquid_spread': 0.5,   # 0.5% = mercado ilíquido
            'normal_spread': 0.1,     # 0.1% = mercado normal
            
            # Top Trader Ratios
            'whale_long_dominance': 65.0,  # >65% longs = ballenas muy alcistas
            'whale_short_dominance': 35.0,  # <35% longs = ballenas muy bajistas
            
            # Long-Short Holder Ratio
            'extreme_long_ratio': 70.0,  # >70% longs = mercado sobrecalentado
            'extreme_short_ratio': 30.0  # <30% longs = mercado sobrevendido
        }
    
    def analyze_market_structure(self, symbol: str, signal_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Análisis completo de estructura de mercado
        
        Returns:
            {
                'approved': bool,
                'confidence': float (0-100),
                'risk_level': str (LOW, MEDIUM, HIGH, EXTREME),
                'signals': dict,
                'recommendation': str,
                'detailed_analysis': dict
            }
        """
        try:
            print(f"\n{'='*70}")
            print(f"🧠 MARKET STRUCTURE AGENT - Análisis de {symbol}")
            print(f"{'='*70}")
            
            # Obtener todos los datos
            oi_analysis = self._analyze_open_interest(symbol)
            funding_analysis = self._analyze_funding_rate(symbol)
            basis_analysis = self._analyze_basis_rate(symbol)
            spread_analysis = self._analyze_bid_ask_spread(symbol)
            trader_ratio_analysis = self._analyze_top_trader_ratio(symbol)
            holder_ratio_analysis = self._analyze_long_short_ratio(symbol)
            
            # Calcular score compuesto
            total_score = 0
            max_score = 0
            warnings = []
            red_flags = []
            
            # 1. Open Interest (peso: 25%)
            if oi_analysis.get('available'):
                oi_score = oi_analysis.get('score', 0)
                total_score += oi_score * 0.25
                if oi_analysis.get('warning'):
                    warnings.append(oi_analysis['warning'])
                if oi_analysis.get('red_flag'):
                    red_flags.append(oi_analysis['red_flag'])
            max_score += 25
            
            # 2. Funding Rate (peso: 25%)
            if funding_analysis.get('available'):
                funding_score = funding_analysis.get('score', 0)
                total_score += funding_score * 0.25
                if funding_analysis.get('warning'):
                    warnings.append(funding_analysis['warning'])
                if funding_analysis.get('red_flag'):
                    red_flags.append(funding_analysis['red_flag'])
            max_score += 25
            
            # 3. Basis Rate (peso: 15%)
            if basis_analysis.get('available'):
                basis_score = basis_analysis.get('score', 0)
                total_score += basis_score * 0.15
                if basis_analysis.get('warning'):
                    warnings.append(basis_analysis['warning'])
            max_score += 15
            
            # 4. Bid-Ask Spread (peso: 10%)
            if spread_analysis.get('available'):
                spread_score = spread_analysis.get('score', 0)
                total_score += spread_score * 0.10
                if spread_analysis.get('warning'):
                    warnings.append(spread_analysis['warning'])
                if spread_analysis.get('red_flag'):
                    red_flags.append(spread_analysis['red_flag'])
            max_score += 10
            
            # 5. Top Trader Ratio (peso: 15%)
            if trader_ratio_analysis.get('available'):
                trader_score = trader_ratio_analysis.get('score', 0)
                total_score += trader_score * 0.15
                if trader_ratio_analysis.get('warning'):
                    warnings.append(trader_ratio_analysis['warning'])
            max_score += 15
            
            # 6. Long-Short Holder Ratio (peso: 10%)
            if holder_ratio_analysis.get('available'):
                holder_score = holder_ratio_analysis.get('score', 0)
                total_score += holder_score * 0.10
                if holder_ratio_analysis.get('warning'):
                    warnings.append(holder_ratio_analysis['warning'])
            max_score += 10
            
            # Normalizar score a 100
            confidence = (total_score / max_score * 100) if max_score > 0 else 50
            
            # Determinar nivel de riesgo
            risk_level = self._calculate_risk_level(confidence, len(red_flags), len(warnings))
            
            # Decisión final
            approved = self._make_decision(confidence, risk_level, red_flags)
            
            result = {
                'approved': approved,
                'confidence': round(confidence, 1),
                'risk_level': risk_level,
                'warnings': warnings,
                'red_flags': red_flags,
                'signals': {
                    'open_interest': oi_analysis,
                    'funding_rate': funding_analysis,
                    'basis_rate': basis_analysis,
                    'bid_ask_spread': spread_analysis,
                    'top_trader_ratio': trader_ratio_analysis,
                    'long_short_ratio': holder_ratio_analysis
                },
                'recommendation': self._generate_recommendation(
                    approved, confidence, risk_level, red_flags, warnings
                )
            }
            
            # Imprimir resumen
            self._print_summary(result)
            
            return result
            
        except Exception as e:
            print(f"❌ Error en Market Structure Agent: {e}")
            import traceback
            traceback.print_exc()
            # En caso de error, aprobar con advertencia
            return {
                'approved': True,
                'confidence': 50.0,
                'risk_level': 'MEDIUM',
                'warnings': [f'Error en análisis: {str(e)}'],
                'red_flags': [],
                'signals': {},
                'recommendation': 'Análisis incompleto - proceder con precaución'
            }
    
    def _analyze_open_interest(self, symbol: str) -> Dict[str, Any]:
        """
        Analiza Open Interest para detectar acumulación vs distribución
        
        OI Alto + Pump = Probable trampa (muchos longs entrando antes del dump)
        OI Cayendo + Pump = Pump débil (falta convicción)
        OI Estable + Pump = Normal
        """
        try:
            # Obtener OI actual y histórico
            oi_data = self.client.get_open_interest(
                category="linear",
                symbol=symbol,
                intervalTime="1h",
                limit=24  # Últimas 24 horas
            )
            
            if oi_data.get('retCode') != 0:
                return {'available': False, 'reason': 'API error'}
            
            oi_list = oi_data.get('result', {}).get('list', [])
            if not oi_list:
                return {'available': False, 'reason': 'No data'}
            
            # Convertir a valores numéricos
            oi_values = [float(item['openInterest']) for item in oi_list]
            
            if len(oi_values) < 2:
                return {'available': False, 'reason': 'Insufficient data'}
            
            # Calcular cambio porcentual
            current_oi = oi_values[0]
            oi_24h_ago = oi_values[-1]
            oi_change_pct = ((current_oi - oi_24h_ago) / oi_24h_ago * 100) if oi_24h_ago > 0 else 0
            
            # Calcular promedio y desviación
            avg_oi = statistics.mean(oi_values)
            oi_stddev = statistics.stdev(oi_values) if len(oi_values) > 1 else 0
            
            # Análisis
            score = 50  # Score neutral
            warning = None
            red_flag = None
            interpretation = ""
            
            if oi_change_pct >= self.thresholds['oi_spike_threshold']:
                # OI subiendo mucho = Muchos traders entrando
                # En un pump, esto puede ser trampa (retail FOMO)
                score = 30  # Riesgo alto
                red_flag = f"⚠️ OI spike de +{oi_change_pct:.1f}% - Posible trampa alcista"
                interpretation = "RIESGO ALTO: Muchos longs entrando durante pump (posible trampa)"
                
            elif oi_change_pct <= self.thresholds['oi_drop_threshold']:
                # OI cayendo = Traders cerrando posiciones
                # En un pump, esto es malo (falta convicción)
                score = 40  # Riesgo medio-alto
                warning = f"OI cayendo {oi_change_pct:.1f}% - Pump sin convicción"
                interpretation = "RIESGO MEDIO: Pump sin respaldo de Open Interest"
                
            elif abs(oi_change_pct) < 5:
                # OI estable = Normal
                score = 70
                interpretation = "NORMAL: OI estable durante pump"
                
            else:
                # OI subiendo moderadamente
                score = 60
                interpretation = "NORMAL: OI creciendo moderadamente"
            
            return {
                'available': True,
                'current_oi': current_oi,
                'oi_change_24h': oi_change_pct,
                'avg_oi': avg_oi,
                'score': score,
                'warning': warning,
                'red_flag': red_flag,
                'interpretation': interpretation
            }
            
        except Exception as e:
            print(f"⚠️ Error analizando Open Interest: {e}")
            return {'available': False, 'reason': str(e)}
    
    def _analyze_funding_rate(self, symbol: str) -> Dict[str, Any]:
        """
        Analiza Funding Rate para detectar sentimiento extremo
        
        Funding muy positivo + Pump = Mercado sobrecalentado (buen momento para SHORT)
        Funding muy negativo + Pump = Pump contra corriente (riesgoso)
        Funding neutral + Pump = Normal
        """
        try:
            funding_data = self.client.get_funding_rate_history(
                category="linear",
                symbol=symbol,
                limit=8  # Últimos 8 periodos (24h)
            )
            
            if funding_data.get('retCode') != 0:
                return {'available': False, 'reason': 'API error'}
            
            funding_list = funding_data.get('result', {}).get('list', [])
            if not funding_list:
                return {'available': False, 'reason': 'No data'}
            
            # Obtener funding rates
            rates = [float(item['fundingRate']) for item in funding_list]
            current_rate = rates[0]
            avg_rate = statistics.mean(rates)
            
            # Análisis
            score = 50
            warning = None
            red_flag = None
            interpretation = ""
            
            if current_rate >= self.thresholds['extreme_positive_funding']:
                # Funding extremadamente positivo = Longs pagando mucho
                # IDEAL para SHORT (mercado sobrecalentado)
                score = 90
                interpretation = "✅ EXCELENTE: Funding rate extremadamente positivo - Mercado sobrecalentado"
                
            elif current_rate >= self.thresholds['high_positive_funding']:
                # Funding muy positivo
                score = 80
                interpretation = "✅ BUENO: Funding rate alto - Favorable para SHORT"
                
            elif current_rate <= self.thresholds['high_negative_funding']:
                # Funding muy negativo + Pump = Contradictorio
                score = 30
                red_flag = "⚠️ Funding rate muy negativo durante pump - Señal contradictoria"
                interpretation = "RIESGO ALTO: Pump contra sentimiento de mercado"
                
            elif self.thresholds['neutral_funding_low'] <= current_rate <= self.thresholds['neutral_funding_high']:
                # Funding neutral
                score = 60
                interpretation = "NORMAL: Funding rate neutral"
                
            else:
                # Funding ligeramente positivo
                score = 70
                interpretation = "BUENO: Funding rate positivo moderado"
            
            # Verificar tendencia
            if len(rates) >= 3:
                recent_trend = rates[:3]
                if all(recent_trend[i] > recent_trend[i+1] for i in range(len(recent_trend)-1)):
                    warning = "Funding rate en tendencia ascendente - Sentimiento cada vez más alcista"
            
            return {
                'available': True,
                'current_rate': current_rate,
                'current_rate_pct': current_rate * 100,
                'avg_rate': avg_rate,
                'avg_rate_pct': avg_rate * 100,
                'score': score,
                'warning': warning,
                'red_flag': red_flag,
                'interpretation': interpretation
            }
            
        except Exception as e:
            print(f"⚠️ Error analizando Funding Rate: {e}")
            return {'available': False, 'reason': str(e)}
    
    def _analyze_basis_rate(self, symbol: str) -> Dict[str, Any]:
        """
        Analiza Basis Rate (diferencia entre precio spot y futures)
        
        Premium alto en futures + Pump = Especulación excesiva
        Backwardation + Pump = Pump débil
        """
        try:
            # Obtener precio de futures
            futures_ticker = self.client.get_tickers(
                category="linear",
                symbol=symbol
            )
            
            if futures_ticker.get('retCode') != 0:
                return {'available': False, 'reason': 'Futures API error'}
            
            futures_list = futures_ticker.get('result', {}).get('list', [])
            if not futures_list:
                return {'available': False, 'reason': 'No futures data'}
            
            futures_price = float(futures_list[0]['lastPrice'])
            
            # Obtener precio spot (si está disponible)
            # Nota: No todos los símbolos tienen mercado spot
            # Simplificación: usar el índice de precio como proxy
            try:
                index_price = float(futures_list[0].get('indexPrice', futures_price))
            except:
                index_price = futures_price
            
            if index_price == 0:
                return {'available': False, 'reason': 'No index price'}
            
            # Calcular basis
            basis_pct = ((futures_price - index_price) / index_price) * 100
            
            # Análisis
            score = 50
            warning = None
            interpretation = ""
            
            if basis_pct >= self.thresholds['extreme_contango']:
                # Premium extremo = Especulación excesiva
                score = 85
                interpretation = "✅ EXCELENTE: Premium extremo en futures - Especulación excesiva"
                
            elif basis_pct >= self.thresholds['high_contango']:
                # Premium alto
                score = 75
                interpretation = "✅ BUENO: Premium alto en futures - Favorable para SHORT"
                
            elif basis_pct <= self.thresholds['backwardation']:
                # Backwardation = Mercado débil
                score = 40
                warning = "Futures con descuento vs spot - Pump débil"
                interpretation = "RIESGO MEDIO: Backwardation durante pump"
                
            else:
                # Basis normal
                score = 60
                interpretation = "NORMAL: Basis dentro de rango normal"
            
            return {
                'available': True,
                'futures_price': futures_price,
                'index_price': index_price,
                'basis_pct': basis_pct,
                'score': score,
                'warning': warning,
                'interpretation': interpretation
            }
            
        except Exception as e:
            print(f"⚠️ Error analizando Basis Rate: {e}")
            return {'available': False, 'reason': str(e)}
    
    def _analyze_bid_ask_spread(self, symbol: str) -> Dict[str, Any]:
        """
        Analiza Bid-Ask Spread para medir liquidez real
        
        Spread alto + Pump = Baja liquidez (riesgo de slippage)
        Spread bajo + Pump = Alta liquidez
        """
        try:
            ticker = self.client.get_tickers(
                category="linear",
                symbol=symbol
            )
            
            if ticker.get('retCode') != 0:
                return {'available': False, 'reason': 'API error'}
            
            ticker_list = ticker.get('result', {}).get('list', [])
            if not ticker_list:
                return {'available': False, 'reason': 'No data'}
            
            ticker_data = ticker_list[0]
            bid = float(ticker_data.get('bid1Price', 0))
            ask = float(ticker_data.get('ask1Price', 0))
            last = float(ticker_data.get('lastPrice', 1))
            
            if last == 0 or bid == 0 or ask == 0:
                return {'available': False, 'reason': 'Invalid prices'}
            
            spread_pct = ((ask - bid) / last) * 100
            
            # Análisis
            score = 50
            warning = None
            red_flag = None
            interpretation = ""
            
            if spread_pct >= self.thresholds['illiquid_spread']:
                # Spread muy alto = Mercado ilíquido
                score = 20
                red_flag = f"⚠️ Spread muy alto ({spread_pct:.3f}%) - Mercado ilíquido"
                interpretation = "RIESGO ALTO: Baja liquidez - Alto riesgo de slippage"
                
            elif spread_pct >= self.thresholds['normal_spread']:
                # Spread moderado
                score = 50
                warning = f"Spread moderado ({spread_pct:.3f}%)"
                interpretation = "RIESGO MEDIO: Liquidez moderada"
                
            else:
                # Spread bajo = Buena liquidez
                score = 90
                interpretation = "✅ EXCELENTE: Alta liquidez - Spread bajo"
            
            return {
                'available': True,
                'bid': bid,
                'ask': ask,
                'spread_pct': spread_pct,
                'score': score,
                'warning': warning,
                'red_flag': red_flag,
                'interpretation': interpretation
            }
            
        except Exception as e:
            print(f"⚠️ Error analizando Bid-Ask Spread: {e}")
            return {'available': False, 'reason': str(e)}
    
    def _analyze_top_trader_ratio(self, symbol: str) -> Dict[str, Any]:
        """
        Analiza Top Trader Long/Short Ratio
        
        Ballenas muy long + Pump = Posible trampa o sobre-extensión
        Ballenas equilibradas + Pump = Normal
        """
        try:
            # Nota: Esta API puede no estar disponible públicamente para todos
            # Intentar obtener datos de long/short ratio
            
            # Bybit tiene endpoint de long/short ratio pero puede requerir permisos
            # Por ahora, retornar no disponible
            return {
                'available': False,
                'reason': 'Endpoint no disponible públicamente',
                'score': 50  # Score neutral si no disponible
            }
            
            # TODO: Si se obtiene acceso a la API, implementar lógica:
            # - Ratio > 65% longs = Ballenas muy alcistas (score bajo para SHORT)
            # - Ratio < 35% longs = Ballenas bajistas (score alto para SHORT)
            # - Ratio 45-55% = Equilibrado (score medio)
            
        except Exception as e:
            print(f"⚠️ Error analizando Top Trader Ratio: {e}")
            return {'available': False, 'reason': str(e), 'score': 50}
    
    def _analyze_long_short_ratio(self, symbol: str) -> Dict[str, Any]:
        """
        Analiza Long/Short Holder Ratio (retail + institucional)
        
        Muchos longs + Pump = Mercado sobrecalentado (bueno para SHORT)
        Equilibrado + Pump = Normal
        """
        try:
            # Similar al top trader ratio, puede no estar disponible públicamente
            return {
                'available': False,
                'reason': 'Endpoint no disponible públicamente',
                'score': 50
            }
            
        except Exception as e:
            print(f"⚠️ Error analizando Long-Short Ratio: {e}")
            return {'available': False, 'reason': str(e), 'score': 50}
    
    def _calculate_risk_level(self, confidence: float, red_flags: int, warnings: int) -> str:
        """Calcula nivel de riesgo basado en confidence y alertas"""
        if red_flags >= 2 or confidence < 40:
            return "EXTREME"
        elif red_flags >= 1 or confidence < 55:
            return "HIGH"
        elif warnings >= 2 or confidence < 70:
            return "MEDIUM"
        else:
            return "LOW"
    
    def _make_decision(self, confidence: float, risk_level: str, red_flags: List[str]) -> bool:
        """
        Decide si aprobar o rechazar la señal
        
        Reglas:
        - EXTREME risk: rechazar siempre
        - HIGH risk con red flags: rechazar
        - MEDIUM risk: aprobar solo si confidence > 60
        - LOW risk: aprobar
        """
        if risk_level == "EXTREME":
            return False
        elif risk_level == "HIGH" and len(red_flags) > 0:
            return False
        elif risk_level == "MEDIUM" and confidence < 60:
            return False
        else:
            return True
    
    def _generate_recommendation(self, approved: bool, confidence: float, 
                                risk_level: str, red_flags: List[str], 
                                warnings: List[str]) -> str:
        """Genera recomendación textual"""
        if not approved:
            reasons = red_flags if red_flags else warnings
            return f"❌ NO EJECUTAR - Riesgo {risk_level}: " + "; ".join(reasons[:2])
        elif risk_level == "LOW":
            return f"✅ EJECUTAR - Estructura de mercado favorable (confianza: {confidence:.1f}%)"
        elif risk_level == "MEDIUM":
            return f"⚠️ EJECUTAR CON PRECAUCIÓN - Riesgo medio (confianza: {confidence:.1f}%)"
        else:
            return f"⚠️ EJECUTAR CON ALTO RIESGO (confianza: {confidence:.1f}%)"
    
    def _print_summary(self, result: Dict[str, Any]):
        """Imprime resumen del análisis"""
        print(f"\n📊 RESUMEN DEL ANÁLISIS:")
        print(f"   {'✅ APROBADO' if result['approved'] else '❌ RECHAZADO'}")
        print(f"   🎯 Confianza: {result['confidence']:.1f}%")
        print(f"   ⚠️ Nivel de Riesgo: {result['risk_level']}")
        
        if result['red_flags']:
            print(f"\n🚨 RED FLAGS:")
            for flag in result['red_flags']:
                print(f"   {flag}")
        
        if result['warnings']:
            print(f"\n⚠️ ADVERTENCIAS:")
            for warning in result['warnings']:
                print(f"   {warning}")
        
        print(f"\n💡 RECOMENDACIÓN:")
        print(f"   {result['recommendation']}")
        
        # Detalles de cada señal
        signals = result.get('signals', {})
        
        if signals.get('open_interest', {}).get('available'):
            oi = signals['open_interest']
            print(f"\n📈 OPEN INTEREST:")
            print(f"   Cambio 24h: {oi.get('oi_change_24h', 0):.1f}%")
            print(f"   {oi.get('interpretation', 'N/A')}")
        
        if signals.get('funding_rate', {}).get('available'):
            fr = signals['funding_rate']
            print(f"\n💰 FUNDING RATE:")
            print(f"   Rate actual: {fr.get('current_rate_pct', 0):.4f}%")
            print(f"   {fr.get('interpretation', 'N/A')}")
        
        if signals.get('basis_rate', {}).get('available'):
            br = signals['basis_rate']
            print(f"\n📊 BASIS RATE:")
            print(f"   Basis: {br.get('basis_pct', 0):.3f}%")
            print(f"   {br.get('interpretation', 'N/A')}")
        
        if signals.get('bid_ask_spread', {}).get('available'):
            sp = signals['bid_ask_spread']
            print(f"\n💱 BID-ASK SPREAD:")
            print(f"   Spread: {sp.get('spread_pct', 0):.3f}%")
            print(f"   {sp.get('interpretation', 'N/A')}")
        
        print(f"{'='*70}\n")

