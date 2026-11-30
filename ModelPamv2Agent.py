#!/usr/bin/env python3


"""
TERMINAL PANTERPAMP - Detección Independiente de Señales SHORT (Pumps)
Optimizada específicamente para detección de pumps y ejecución SHORT


Usa datos REALES de Bybit Futures para análisis avanzado de pumps, basado en la lógica de panterPump.py
y adaptado para operar en modo SHORT (reversión de pumps). Permite filtrar señales usando el filtro bybit_fixed_bot

Si bybit_fixed_bot aprueba la señal (BUY con confianza >=82%), se guarda en la base de datos Pamv2Test.db

si la confianza es mayor a 82%, se guarda en la base de datos Pamv2Test.db tambien la señal 
unificada debe ser Buy y la confianza debe ser la misma que la de bybit_fixed_bot


Panel admin Streamlit 

Como se ejecuta el trading
cuando se cumple la condición BUY con confianza >=82% "signal_quality" CONFIRMED_PUMP 

Configuración de tradng:
trading_side = "SHORT"
side = "Sell"
    "trading_side": "SHORT",  # SHORT para esta estrategia
    "leverage": 3,
    "margin_mode": "ISOLATED",
    "order_value_usdt": 8,
    "max_open_positions": 1,
    "take_profit_percentage": 0.34,


Maximo de trading al dia 1

"""

import json
import time
import datetime
import threading
import requests
import statistics
from typing import Dict, Any, Optional
from pybit.unified_trading import HTTP
import sqlite3
import pytz
import sys
import os

# ====================================================================
# 📦 DEPENDENCIAS OPCIONALES PARA FILTROS AVANZADOS
# ====================================================================
# Para TradingMLFilter (opcional):
#   pip install pandas scikit-learn joblib
# 
# Si no están instaladas, el filtro ML aprobará por defecto
# ====================================================================

# Configurar codificación UTF-8 para Windows (evita errores con emojis)
if sys.platform == 'win32':
    try:
        # Forzar UTF-8 en stdout/stderr para Windows
        if sys.stdout.encoding != 'utf-8':
            sys.stdout.reconfigure(encoding='utf-8')
        if sys.stderr.encoding != 'utf-8':
            sys.stderr.reconfigure(encoding='utf-8')
    except (AttributeError, LookupError):
        # Fallback para versiones antiguas de Python
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# Ajustar rutas para importar módulos locales
current_file = os.path.abspath(__file__)
current_dir = os.path.dirname(current_file)

# Agregar directorio actual al path para imports locales
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# ====================================================================
# 🔊 FUNCIÓN DE REPRODUCCIÓN DE SONIDO
# ====================================================================
# Variable global para controlar reproducciones simultáneas
_sound_playing = False
_sound_lock = threading.Lock()

def play_notification_sound(sound_file_path: str = None):
    """
    Reproducir sonido de notificación cuando se detecta una señal completamente aprobada
    
    Args:
        sound_file_path: Ruta al archivo de sonido (opcional, usa el por defecto si no se especifica)
    """
    # Verificar si el sonido está activado
    try:
        # Acceder a la variable global del módulo
        import sys
        module = sys.modules[__name__]
        if hasattr(module, 'PLAY_NOTIFICATION_SOUND') and not module.PLAY_NOTIFICATION_SOUND:
            print(f"🔇 Sonido de alerta DESACTIVADO (PLAY_NOTIFICATION_SOUND = False)")
            return False
    except (AttributeError, KeyError):
        # Si no existe la variable, usar valor por defecto (True) y continuar
        pass
    
    try:
        # Determinar ruta del archivo de sonido
        if sound_file_path is None:
            # Ruta relativa desde ModelPamv2Agent.py hasta el archivo de sonido
            script_dir = os.path.dirname(os.path.abspath(__file__))
            # Construir ruta: subir un nivel (..) y luego ir a "MP3 Sonido de Alertas"
            sound_file_path = os.path.join(
                script_dir,
                "assets",
                "sounds",
                "new-notification-026-380249.mp3"
            )
            sound_file_path = os.path.normpath(os.path.abspath(sound_file_path))  # Convertir a absoluta
        
        # Verificar que el archivo existe
        if not os.path.exists(sound_file_path):
            print(f"⚠️ Archivo de sonido no encontrado: {sound_file_path}")
            print(f"   📂 Directorio actual: {os.getcwd()}")
            print(f"   📂 Ruta del script: {os.path.dirname(os.path.abspath(__file__))}")
            return False
        
        print(f"🔍 Archivo de sonido encontrado: {sound_file_path}")
        
        # Intentar reproducir usando diferentes métodos según disponibilidad
        # Prioridad: Métodos que NO abren ventanas
        if sys.platform == 'win32':
            try:
                import subprocess
                
                def play_async():
                    try:
                        # MÉTODO 1: Si es WAV, usar winsound (sin ventana, nativo)
                        if sound_file_path.lower().endswith('.wav'):
                            try:
                                import winsound
                                winsound.PlaySound(sound_file_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                                print(f"✅ Sonido reproducido con winsound (sin ventana)")
                                return
                            except Exception as wav_error:
                                print(f"⚠️ Error con winsound: {wav_error}")
                        
                        # MÉTODO 2: pydub + winsound (convierte MP3 a WAV temporalmente, sin ventana)
                        try:
                            from pydub import AudioSegment
                            import winsound
                            import tempfile
                            
                            # Convertir MP3 a WAV temporalmente
                            audio = AudioSegment.from_mp3(sound_file_path)
                            
                            # Crear archivo WAV temporal
                            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as temp_wav:
                                temp_wav_path = temp_wav.name
                                audio.export(temp_wav_path, format="wav")
                            
                            # Reproducir con winsound (sin ventana)
                            winsound.PlaySound(temp_wav_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                            
                            # Limpiar archivo temporal después de un delay
                            def cleanup_temp():
                                time.sleep(5)  # Esperar a que termine de reproducir
                                try:
                                    if os.path.exists(temp_wav_path):
                                        os.remove(temp_wav_path)
                                except:
                                    pass
                            
                            cleanup_thread = threading.Thread(target=cleanup_temp, daemon=True)
                            cleanup_thread.start()
                            
                            print(f"✅ Sonido reproducido con pydub+winsound (sin ventana)")
                            return
                        except ImportError:
                            pass  # pydub no instalado
                        except FileNotFoundError as ffmpeg_error:
                            # pydub necesita ffmpeg para MP3
                            print(f"⚠️ pydub requiere ffmpeg para MP3. Instala desde: https://ffmpeg.org/")
                            pass
                        except Exception as pydub_error:
                            # Otro error con pydub
                            pass
                        
                        # MÉTODO 3: VLC en modo silencioso (si está instalado)
                        try:
                            vlc_paths = [
                                os.path.join(os.environ.get('ProgramFiles', ''), 'VideoLAN', 'VLC', 'vlc.exe'),
                                os.path.join(os.environ.get('ProgramFiles(x86)', ''), 'VideoLAN', 'VLC', 'vlc.exe'),
                            ]
                            
                            for vlc_path in vlc_paths:
                                if os.path.exists(vlc_path):
                                    subprocess.Popen(
                                        [vlc_path, '--intf', 'dummy', '--play-and-exit', sound_file_path],
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL,
                                        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                                    )
                                    print(f"✅ Sonido reproducido con VLC (sin ventana)")
                                    return
                        except Exception as vlc_error:
                            pass
                        
                        # MÉTODO 4: ffplay de ffmpeg (si está instalado)
                        try:
                            ffplay_paths = [
                                os.path.join(os.environ.get('ProgramFiles', ''), 'ffmpeg', 'bin', 'ffplay.exe'),
                                'ffplay.exe',  # Si está en PATH
                            ]
                            
                            for ffplay_path in ffplay_paths:
                                try:
                                    subprocess.Popen(
                                        [ffplay_path, '-nodisp', '-autoexit', '-loglevel', 'quiet', sound_file_path],
                                        stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL,
                                        creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
                                    )
                                    print(f"✅ Sonido reproducido con ffplay (sin ventana)")
                                    return
                                except FileNotFoundError:
                                    continue
                        except Exception as ffplay_error:
                            pass
                        
                        # MÉTODO 5: Fallback - os.startfile() (puede abrir ventana)
                        # Usar lock para evitar múltiples reproductores simultáneos
                        global _sound_playing
                        with _sound_lock:
                            if _sound_playing:
                                print(f"⚠️ Sonido ya reproduciéndose, omitiendo para evitar múltiples reproductores")
                                return
                            
                            _sound_playing = True
                            try:
                                print(f"⚠️ No se encontró método sin ventana, usando reproductor por defecto...")
                                print(f"🔊 Reproduciendo MP3: {os.path.basename(sound_file_path)}")
                                os.startfile(sound_file_path)
                                print(f"✅ Archivo abierto con aplicación por defecto")
                                print(f"   💡 Para reproducir sin ventana, instala: pip install pydub y ffmpeg")
                                
                                # Liberar el lock después de que termine el sonido (estimado 3 segundos)
                                def release_lock():
                                    time.sleep(3)
                                    global _sound_playing
                                    with _sound_lock:
                                        _sound_playing = False
                                
                                release_thread = threading.Thread(target=release_lock, daemon=True)
                                release_thread.start()
                            except:
                                _sound_playing = False
                                raise
                                
                    except Exception as e:
                        print(f"❌ Error general reproduciendo sonido: {e}")
                        import traceback
                        traceback.print_exc()
                
                sound_thread = threading.Thread(target=play_async, daemon=True)
                sound_thread.start()
                print(f"🔊 Sonido de notificación iniciado: {os.path.basename(sound_file_path)}")
                return True
            except Exception as e:
                print(f"⚠️ Error con método Windows: {e}")
                import traceback
                traceback.print_exc()
        
        # MÉTODO 2: pygame (alternativa multiplataforma)
        try:
            import pygame
            pygame.mixer.init()
            pygame.mixer.music.load(sound_file_path)
            pygame.mixer.music.play()
            print(f"🔊 Sonido de notificación reproducido (pygame): {os.path.basename(sound_file_path)}")
            return True
        except ImportError:
            pass
        except Exception as e:
            print(f"⚠️ Error con pygame: {e}")
        
        # MÉTODO 3: playsound (si está disponible)
        try:
            from playsound import playsound
            def play_async():
                try:
                    playsound(sound_file_path, block=False)
                except:
                    pass
            
            sound_thread = threading.Thread(target=play_async, daemon=True)
            sound_thread.start()
            print(f"🔊 Sonido de notificación reproducido (playsound): {os.path.basename(sound_file_path)}")
            return True
        except ImportError:
            pass
        except Exception as e:
            print(f"⚠️ Error con playsound: {e}")
        
        # MÉTODO 4: winsound (solo Windows, solo WAV)
        if sys.platform == 'win32':
            try:
                import winsound
                if sound_file_path.lower().endswith('.wav'):
                    winsound.PlaySound(sound_file_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    print(f"🔊 Sonido de notificación reproducido (winsound): {os.path.basename(sound_file_path)}")
                    return True
            except:
                pass
        
        # Si ningún método funcionó
        print(f"⚠️ No se pudo reproducir sonido")
        print(f"   💡 En Windows debería funcionar automáticamente con el reproductor por defecto")
        return False
        
    except Exception as e:
        print(f"⚠️ Error reproduciendo sonido: {e}")
        return False

# ====================================================================

# Importar módulos locales
try:
    from filters import BybitFixedFilter
    from config_local import (
        MASTER_API_KEY,
        MASTER_API_SECRET,
        BYBIT_TESTNET,
        EXECUTE_REAL_TRADES,
        PLAY_SOUND,
    )
    from agents import MarketStructureAgent
except ImportError as e:
    print(f"❌ Error de importación: {e}")
    print(f"📂 Directorio actual: {os.getcwd()}")
    print(f"📂 Archivo: {current_file}")
    print(f"📂 sys.path: {sys.path[:5]}")
    raise

# 📊 CONFIGURACIÓN DE TRADING
# 🔊 CONFIGURACIÓN DE SONIDO DE ALERTA
PLAY_NOTIFICATION_SOUND = PLAY_SOUND  # ✅ SONIDO DE ALERTA ACTIVADO (True = ON, False = OFF)

# ⚠️ MODO TRADING REAL ACTIVADO
EXECUTE_REAL_TRADES_PAMV2 = EXECUTE_REAL_TRADES  # ✅ TRADING REAL ACTIVADO
BYBIT_API_KEY = MASTER_API_KEY
BYBIT_API_SECRET = MASTER_API_SECRET  

# Configuration for REAL trading
CHECK_INTERVAL = 9        # Same as panterPump.py
MAX_RETRIES = 3           # For API calls
RETRY_DELAY = 5           # Delay between retries
MAIN_TIMEFRAME = "60"      # 1 hour analysis

# 🎯 VARIABLE MAESTRA PARA CONTROLAR SHORT/LONG
TRADING_MODE = "SHORT"    # "SHORT" (reversión pump) - Configurado para SHORT

"""
📋 INSTRUCCIONES DE USO:
- CAMBIAR SHORT → LONG: Cambiar TRADING_MODE = "LONG"
- CAMBIAR LONG → SHORT: Cambiar TRADING_MODE = "SHORT"

✅ MODOS AUTOMÁTICOS:
- TRADING_MODE = "SHORT": Detecta pump → Ejecuta SHORT (reversión)
- TRADING_MODE = "LONG": Detecta pump → Ejecuta LONG (trend-following)

🔧 CAMBIOS AUTOMÁTICOS AL CAMBIAR TRADING_MODE:
- Configuración: trading_side
- Ejecución: side="Sell" / side="Buy"  
- Mensajes: Todos los logs se adaptan automáticamente
- Copy Trading: signal_type se ajusta automáticamente
- Take Profit: Se calcula correctamente para SHORT/LONG
"""

# ====================================================================
# 🤖 AGENTES DE IA PARA ANÁLISIS AVANZADO
# ====================================================================

class FundingRateTrendAgent:
    """
    🤖 AGENTE DE ANÁLISIS DE TENDENCIA DE FUNDING RATE
    
    Detecta patrones peligrosos en funding rate que preceden liquidaciones de shorts:
    - Picos bajistas fuertes (rápida caída de funding rate positivo a negativo)
    - Alta volatilidad en funding rates recientes
    - Reversión súbita de tendencia
    
    Basado en el patrón observado en CCUSDT y AXSUSDT donde un pico bajista
    en funding rate precedió una liquidación masiva de shorts.
    """
    
    def __init__(self, client: HTTP):
        self.client = client
        self.name = "FundingRateTrendAgent"
    
    def analyze_funding_rate_risk(self, symbol: str, funding_rates_data: list) -> Dict[str, Any]:
        """
        Analizar riesgo de pico bajista en funding rate
        
        Args:
            symbol: Par de trading
            funding_rates_data: Lista de funding rates (ya obtenidos, formato: [{'rate': float, 'timestamp': str}, ...])
        
        Returns:
            dict: {
                'approved': bool,
                'risk_level': str ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL'),
                'reason': str,
                'metrics': dict,
                'recommendations': list
            }
        """
        try:
            print(f"\n{'='*60}")
            print(f"🤖 AGENTE IA: Analizando tendencia de Funding Rate para {symbol}")
            print(f"{'='*60}")
            
            if not funding_rates_data or len(funding_rates_data) < 3:
                return {
                    'approved': True,
                    'risk_level': 'UNKNOWN',
                    'reason': 'Datos insuficientes para análisis de tendencia',
                    'metrics': {},
                    'recommendations': []
                }
            
            # Extraer valores de funding rate
            rates = [fr['rate'] for fr in funding_rates_data]
            total_rates = len(rates)
            
            # ==============================================================
            # MÉTRICA 1: Detectar pico bajista reciente (últimos 3-5 registros)
            # ==============================================================
            recent_rates = rates[:5]  # Últimos 5 registros
            recent_changes = []
            for i in range(1, len(recent_rates)):
                change = recent_rates[i] - recent_rates[i-1]
                recent_changes.append(change)
            
            # Detectar caída brusca (cambio negativo fuerte)
            max_drop = min(recent_changes) if recent_changes else 0
            avg_recent_change = sum(recent_changes) / len(recent_changes) if recent_changes else 0
            
            # ==============================================================
            # MÉTRICA 2: Volatilidad de funding rate
            # ==============================================================
            if len(rates) >= 2:
                mean_rate = sum(rates) / len(rates)
                variance = sum((r - mean_rate) ** 2 for r in rates) / len(rates)
                std_dev = variance ** 0.5
                volatility_percent = (std_dev / abs(mean_rate) * 100) if mean_rate != 0 else 0
            else:
                volatility_percent = 0
            
            # ==============================================================
            # MÉTRICA 3: Tendencia general (pendiente)
            # ==============================================================
            # Calcular pendiente simple (últimos vs primeros)
            if len(rates) >= 6:
                first_half_avg = sum(rates[-6:-3]) / 3
                second_half_avg = sum(rates[:3]) / 3
                trend_slope = second_half_avg - first_half_avg
            else:
                trend_slope = rates[0] - rates[-1] if len(rates) >= 2 else 0
            
            # ==============================================================
            # MÉTRICA 4: Conteo de negativos recientes
            # ==============================================================
            recent_10 = rates[:10]
            negative_count_recent = sum(1 for r in recent_10 if r <= 0)
            negative_ratio = negative_count_recent / len(recent_10) if recent_10 else 0
            
            # ==============================================================
            # MÉTRICA 5: Reversión súbita (positivo → negativo)
            # ==============================================================
            reversal_detected = False
            reversal_strength = 0
            if len(rates) >= 3:
                # Verificar si hubo reversión de positivo a negativo en últimos 3
                for i in range(min(3, len(rates) - 1)):
                    if rates[i] < 0 and rates[i+1] > 0:
                        reversal_detected = True
                        reversal_strength = abs(rates[i] - rates[i+1])
                        break
            
            # ==============================================================
            # EVALUACIÓN DE RIESGO BASADA EN MÉTRICAS
            # ==============================================================
            risk_score = 0
            risk_reasons = []
            
            # Riesgo por pico bajista reciente (peso: 30 puntos)
            if max_drop < -0.0001:  # Caída significativa (más de 0.01%)
                risk_score += 30
                risk_reasons.append(f"Pico bajista detectado: {max_drop*100:.4f}%")
            elif max_drop < -0.00005:
                risk_score += 15
                risk_reasons.append(f"Caída moderada: {max_drop*100:.4f}%")
            
            # Riesgo por alta volatilidad (peso: 25 puntos)
            if volatility_percent > 200:
                risk_score += 25
                risk_reasons.append(f"Volatilidad extrema: {volatility_percent:.1f}%")
            elif volatility_percent > 100:
                risk_score += 15
                risk_reasons.append(f"Alta volatilidad: {volatility_percent:.1f}%")
            
            # Riesgo por tendencia bajista (peso: 20 puntos)
            if trend_slope < -0.0001:
                risk_score += 20
                risk_reasons.append(f"Tendencia bajista fuerte")
            elif trend_slope < 0:
                risk_score += 10
                risk_reasons.append(f"Tendencia bajista")
            
            # Riesgo por negativos recientes (peso: 15 puntos)
            if negative_ratio > 0.3:
                risk_score += 15
                risk_reasons.append(f"30%+ negativos recientes")
            elif negative_ratio > 0.1:
                risk_score += 8
                risk_reasons.append(f"10%+ negativos recientes")
            
            # Riesgo por reversión súbita (peso: 10 puntos)
            if reversal_detected:
                risk_score += 10
                risk_reasons.append(f"Reversión súbita detectada")
            
            # ==============================================================
            # CLASIFICACIÓN DE RIESGO
            # ==============================================================
            if risk_score >= 70:
                risk_level = "CRITICAL"
                approved = False
                recommendation = "NO OPERAR - Riesgo extremo de liquidación"
            elif risk_score >= 50:
                risk_level = "HIGH"
                approved = False
                recommendation = "EVITAR - Patrón peligroso detectado"
            elif risk_score >= 30:
                risk_level = "MEDIUM"
                approved = True  # Permitir pero con advertencia
                recommendation = "PRECAUCIÓN - Monitorear de cerca"
            else:
                risk_level = "LOW"
                approved = True
                recommendation = "OK - Sin riesgo aparente"
            
            # Construir respuesta
            metrics = {
                'total_rates_analyzed': total_rates,
                'max_drop': max_drop,
                'avg_recent_change': avg_recent_change,
                'volatility_percent': volatility_percent,
                'trend_slope': trend_slope,
                'negative_count_recent': negative_count_recent,
                'negative_ratio_percent': negative_ratio * 100,
                'reversal_detected': reversal_detected,
                'risk_score': risk_score
            }
            
            print(f"📊 Métricas de Riesgo:")
            print(f"   📉 Pico bajista: {max_drop*100:.4f}%")
            print(f"   📊 Volatilidad: {volatility_percent:.1f}%")
            print(f"   📈 Tendencia: {'Bajista' if trend_slope < 0 else 'Alcista'} ({trend_slope*100:.4f}%)")
            print(f"   ❌ Negativos recientes: {negative_count_recent}/{len(recent_10)} ({negative_ratio*100:.1f}%)")
            print(f"   🔄 Reversión súbita: {'Sí' if reversal_detected else 'No'}")
            print(f"   🎯 Score de Riesgo: {risk_score}/100")
            print(f"\n{'⚠️' if not approved else '✅'} NIVEL DE RIESGO: {risk_level}")
            print(f"   💡 {recommendation}")
            if risk_reasons:
                print(f"   📋 Razones: {', '.join(risk_reasons)}")
            print(f"{'='*60}\n")
            
            return {
                'approved': approved,
                'risk_level': risk_level,
                'reason': f"{risk_level}: {', '.join(risk_reasons) if risk_reasons else 'Sin riesgos detectados'}",
                'metrics': metrics,
                'recommendations': [recommendation]
            }
            
        except Exception as e:
            print(f"❌ Error en FundingRateTrendAgent: {e}")
            import traceback
            traceback.print_exc()
            return {
                'approved': True,  # Permitir en caso de error
                'risk_level': 'ERROR',
                'reason': f'Error en análisis: {str(e)}',
                'metrics': {},
                'recommendations': []
            }


class MarketContextAgent:
    """
    🤖 AGENTE DE ANÁLISIS DE CONTEXTO DE MERCADO
    
    Evalúa condiciones de mercado generales antes de aprobar señal:
    - Volumen relativo del activo vs mercado
    - Momentum y fuerza del movimiento
    - Condiciones de mercado extremas
    - Coherencia de la señal con contexto macro
    """
    
    def __init__(self, client: HTTP):
        self.client = client
        self.name = "MarketContextAgent"
    
    def analyze_market_context(self, symbol: str, signal_data: Dict[str, Any], 
                               market_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Analizar contexto de mercado para validar señal
        
        Args:
            symbol: Par de trading
            signal_data: Datos de la señal detectada
            market_data: Datos de mercado (todos los pares)
        
        Returns:
            dict: {
                'approved': bool,
                'confidence': float (0-1),
                'reason': str,
                'context_analysis': dict
            }
        """
        try:
            print(f"\n{'='*60}")
            print(f"🤖 AGENTE IA: Analizando contexto de mercado para {symbol}")
            print(f"{'='*60}")
            
            # Extraer datos de la señal
            signal_volume = signal_data.get('volume', 0)
            signal_price_change = signal_data.get('price_change_percent', 0)
            signal_pump_score = signal_data.get('pump_score', 0)
            
            # ==============================================================
            # MÉTRICA 1: Volumen relativo vs mercado
            # ==============================================================
            total_market_volume = sum(ticker.get('volume', 0) for ticker in market_data.values())
            avg_market_volume = total_market_volume / len(market_data) if market_data else 1
            
            volume_ratio = signal_volume / avg_market_volume if avg_market_volume > 0 else 0
            
            # ==============================================================
            # MÉTRICA 2: Comparación de price change con mercado
            # ==============================================================
            all_changes = [ticker.get('change_24h', 0) for ticker in market_data.values()]
            avg_market_change = sum(all_changes) / len(all_changes) if all_changes else 0
            max_market_change = max(all_changes) if all_changes else 0
            
            relative_strength = (signal_price_change / avg_market_change) if avg_market_change != 0 else 1
            
            # ==============================================================
            # MÉTRICA 3: Ranking del activo en el mercado
            # ==============================================================
            sorted_by_change = sorted(market_data.items(), key=lambda x: x[1].get('change_24h', 0), reverse=True)
            symbol_rank = next((i+1 for i, (sym, _) in enumerate(sorted_by_change) if sym == symbol), len(sorted_by_change))
            top_percentile = (symbol_rank / len(sorted_by_change) * 100) if sorted_by_change else 100
            
            # ==============================================================
            # MÉTRICA 4: Condiciones de mercado extremas
            # ==============================================================
            pumping_pairs = sum(1 for ticker in market_data.values() if ticker.get('change_24h', 0) >= 3.0)
            pumping_ratio = pumping_pairs / len(market_data) if market_data else 0
            
            # ==============================================================
            # EVALUACIÓN DE CONTEXTO
            # ==============================================================
            confidence_score = 0
            context_reasons = []
            
            # Volumen (peso: 25%)
            if volume_ratio >= 3.0:
                confidence_score += 25
                context_reasons.append("Volumen excepcional (3x promedio)")
            elif volume_ratio >= 1.5:
                confidence_score += 20
                context_reasons.append("Volumen muy alto (1.5x promedio)")
            elif volume_ratio >= 1.0:
                confidence_score += 15
                context_reasons.append("Volumen sobre promedio")
            else:
                confidence_score += 5
                context_reasons.append("Volumen bajo relativo")
            
            # Fuerza relativa (peso: 30%)
            if relative_strength >= 3.0:
                confidence_score += 30
                context_reasons.append("Outperformance extremo (3x mercado)")
            elif relative_strength >= 2.0:
                confidence_score += 25
                context_reasons.append("Outperformance fuerte (2x mercado)")
            elif relative_strength >= 1.5:
                confidence_score += 20
                context_reasons.append("Outperformance moderado")
            else:
                confidence_score += 10
                context_reasons.append("Performance débil vs mercado")
            
            # Ranking (peso: 20%)
            if top_percentile <= 5:
                confidence_score += 20
                context_reasons.append("Top 5% del mercado")
            elif top_percentile <= 10:
                confidence_score += 15
                context_reasons.append("Top 10% del mercado")
            elif top_percentile <= 20:
                confidence_score += 10
                context_reasons.append("Top 20% del mercado")
            else:
                confidence_score += 5
            
            # Condiciones de mercado (peso: 25%)
            if pumping_ratio <= 0.05:  # Menos del 5% en pump
                confidence_score += 25
                context_reasons.append("Movimiento aislado (ideal para reversión)")
            elif pumping_ratio <= 0.10:
                confidence_score += 20
                context_reasons.append("Movimiento selectivo")
            elif pumping_ratio >= 0.30:
                confidence_score += 5
                context_reasons.append("Mercado en pump general (riesgoso)")
            else:
                confidence_score += 15
            
            # Normalizar a 0-1
            confidence = confidence_score / 100
            
            # ==============================================================
            # DECISIÓN FINAL
            # ==============================================================
            if confidence >= 0.70:
                approved = True
                decision = "EXCELENTE contexto de mercado"
            elif confidence >= 0.50:
                approved = True
                decision = "BUEN contexto de mercado"
            elif confidence >= 0.35:
                approved = True
                decision = "Contexto ACEPTABLE pero con reservas"
            else:
                approved = False
                decision = "Contexto DESFAVORABLE - No recomendado"
            
            context_analysis = {
                'volume_ratio': volume_ratio,
                'avg_market_change': avg_market_change,
                'relative_strength': relative_strength,
                'symbol_rank': symbol_rank,
                'total_pairs': len(sorted_by_change),
                'top_percentile': top_percentile,
                'pumping_pairs': pumping_pairs,
                'pumping_ratio_percent': pumping_ratio * 100,
                'confidence_score': confidence_score
            }
            
            print(f"📊 Análisis de Contexto:")
            print(f"   📊 Volumen relativo: {volume_ratio:.2f}x promedio")
            print(f"   💪 Fuerza relativa: {relative_strength:.2f}x mercado")
            print(f"   🏆 Ranking: #{symbol_rank} de {len(sorted_by_change)} (Top {top_percentile:.1f}%)")
            print(f"   🚀 Pares en pump: {pumping_pairs} ({pumping_ratio*100:.1f}%)")
            print(f"   🎯 Confianza: {confidence:.1%}")
            print(f"\n{'✅' if approved else '❌'} DECISIÓN: {decision}")
            if context_reasons:
                print(f"   📋 Razones: {', '.join(context_reasons[:3])}")
            print(f"{'='*60}\n")
            
            return {
                'approved': approved,
                'confidence': confidence,
                'reason': decision,
                'context_analysis': context_analysis,
                'details': context_reasons
            }
            
        except Exception as e:
            print(f"❌ Error en MarketContextAgent: {e}")
            import traceback
            traceback.print_exc()
            return {
                'approved': True,  # Permitir en caso de error
                'confidence': 0.5,
                'reason': f'Error en análisis: {str(e)}',
                'context_analysis': {},
                'details': []
            }


class DualAgentDecisionMaker:
    """
    🤖 COORDINADOR DE DECISIONES DE AGENTES IA
    
    Combina las decisiones de FundingRateTrendAgent y MarketContextAgent
    para tomar una decisión final sobre si aprobar o rechazar una señal.
    
    Lógica de decisión:
    - Ambos deben aprobar para que la señal se ejecute (consenso estricto)
    - Si alguno rechaza con CRITICAL, se rechaza automáticamente
    - Calcula score combinado para priorización
    """
    
    def __init__(self, funding_agent: FundingRateTrendAgent, context_agent: MarketContextAgent):
        self.funding_agent = funding_agent
        self.context_agent = context_agent
        self.name = "DualAgentDecisionMaker"
    
    def make_decision(self, symbol: str, signal_data: Dict[str, Any], 
                     funding_rates_data: list, market_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Tomar decisión final combinando ambos agentes
        
        Returns:
            dict: {
                'final_approved': bool,
                'funding_agent_result': dict,
                'context_agent_result': dict,
                'combined_score': float,
                'final_reason': str,
                'recommendations': list
            }
        """
        try:
            print(f"\n{'='*80}")
            print(f"🤖🤖 DECISIÓN DUAL DE AGENTES IA para {symbol}")
            print(f"{'='*80}")
            
            # ==============================================================
            # AGENTE 1: Análisis de Funding Rate
            # ==============================================================
            funding_result = self.funding_agent.analyze_funding_rate_risk(symbol, funding_rates_data)
            
            # ==============================================================
            # AGENTE 2: Análisis de Contexto de Mercado
            # ==============================================================
            context_result = self.context_agent.analyze_market_context(symbol, signal_data, market_data)
            
            # ==============================================================
            # LÓGICA DE DECISIÓN COMBINADA
            # ==============================================================
            funding_approved = funding_result.get('approved', False)
            context_approved = context_result.get('approved', False)
            
            funding_risk = funding_result.get('risk_level', 'UNKNOWN')
            context_confidence = context_result.get('confidence', 0)
            
            # Calcular score combinado (0-100)
            # Funding: contribuye inversamente (menos riesgo = más score)
            risk_to_score = {'LOW': 40, 'MEDIUM': 25, 'HIGH': 10, 'CRITICAL': 0, 'UNKNOWN': 20, 'ERROR': 20}
            funding_score = risk_to_score.get(funding_risk, 20)
            
            # Context: contribuye directamente
            context_score = context_confidence * 60  # Max 60 puntos
            
            combined_score = funding_score + context_score
            
            # ==============================================================
            # REGLAS DE DECISIÓN FINAL
            # ==============================================================
            
            # REGLA 1: Si funding rate es CRITICAL, rechazar automáticamente
            if funding_risk == 'CRITICAL':
                final_approved = False
                final_reason = "RECHAZADO: Riesgo CRÍTICO de funding rate"
                priority = "BLOCK"
            
            # REGLA 2: Si alguno de los dos rechaza, rechazar
            elif not funding_approved or not context_approved:
                final_approved = False
                rejection_reasons = []
                if not funding_approved:
                    rejection_reasons.append(f"Funding Rate: {funding_result.get('reason', 'No aprobado')}")
                if not context_approved:
                    rejection_reasons.append(f"Contexto: {context_result.get('reason', 'No aprobado')}")
                final_reason = f"RECHAZADO: {' | '.join(rejection_reasons)}"
                priority = "REJECT"
            
            # REGLA 3: Ambos aprueban - evaluar score combinado
            else:
                final_approved = True
                if combined_score >= 80:
                    final_reason = "APROBADO: Excelente señal (ambos agentes positivos)"
                    priority = "HIGH"
                elif combined_score >= 60:
                    final_reason = "APROBADO: Buena señal (ambos agentes aprueban)"
                    priority = "MEDIUM"
                else:
                    final_reason = "APROBADO: Señal aceptable (con reservas)"
                    priority = "LOW"
            
            # Recopilar recomendaciones
            recommendations = []
            recommendations.extend(funding_result.get('recommendations', []))
            recommendations.extend(context_result.get('details', [])[:2])
            
            result = {
                'final_approved': final_approved,
                'funding_agent_result': funding_result,
                'context_agent_result': context_result,
                'combined_score': combined_score,
                'final_reason': final_reason,
                'priority': priority,
                'recommendations': recommendations,
                'timestamp': datetime.datetime.now().isoformat()
            }
            
            # Mostrar resumen
            print(f"\n{'='*80}")
            print(f"📊 RESUMEN DE DECISIÓN DUAL:")
            print(f"{'='*80}")
            print(f"🤖 Agente Funding Rate: {'✅ Aprobado' if funding_approved else '❌ Rechazado'} (Riesgo: {funding_risk})")
            print(f"🤖 Agente Contexto: {'✅ Aprobado' if context_approved else '❌ Rechazado'} (Confianza: {context_confidence:.1%})")
            print(f"📊 Score Combinado: {combined_score:.1f}/100")
            print(f"🎯 Prioridad: {priority}")
            print(f"\n{'✅' if final_approved else '❌'} DECISIÓN FINAL: {final_reason}")
            if recommendations:
                print(f"💡 Recomendaciones:")
                for rec in recommendations[:3]:
                    print(f"   - {rec}")
            print(f"{'='*80}\n")
            
            return result
            
        except Exception as e:
            print(f"❌ Error en DualAgentDecisionMaker: {e}")
            import traceback
            traceback.print_exc()
            return {
                'final_approved': False,
                'funding_agent_result': {},
                'context_agent_result': {},
                'combined_score': 0,
                'final_reason': f'Error en decisión: {str(e)}',
                'priority': 'ERROR',
                'recommendations': [],
                'timestamp': datetime.datetime.now().isoformat()
            }

# ====================================================================
# FIN DE AGENTES DE IA
# ====================================================================

# ====================================================================
# 🎯 FILTROS AVANZADOS DE RIESGO Y ML
# ====================================================================

class AdaptiveRiskFilter:
    """
    🤖 FILTRO ADAPTATIVO DE RIESGO
    
    Filtro adaptativo que ajusta umbrales según el par y condiciones de mercado.
    Calcula un score de riesgo multidimensional considerando:
    - Liquidez (spread, depth, volumen/OI)
    - Volatilidad
    - Estructura de mercado
    - Sentimiento
    """
    
    def __init__(self, client: HTTP):
        self.client = client
        self.pair_profiles = {}  # Perfil histórico por par
        self.market_regime = "normal"  # normal, volatile, trending, low_liquidity
        self.name = "AdaptiveRiskFilter"
    
    def calculate_risk_score(self, symbol: str, market_data: Dict[str, Any], 
                           signal_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calcula score de riesgo 0-100 (0=riesgo bajo, 100=riesgo alto)
        Considera múltiples dimensiones
        
        Args:
            symbol: Par de trading
            market_data: Datos de mercado del par
            signal_data: Datos de la señal detectada
            
        Returns:
            dict: {
                'total_score': float (0-100),
                'components': dict,
                'approved': bool,
                'market_regime': str,
                'reason': str
            }
        """
        try:
            print(f"\n{'='*60}")
            print(f"🎯 FILTRO ADAPTATIVO DE RIESGO para {symbol}")
            print(f"{'='*60}")
            
            # Preparar datos combinados para análisis
            combined_data = {
                'volume': market_data.get('volume', 0),
                'change_24h': market_data.get('change_24h', 0),
                'price': market_data.get('price', 0),
                'spread_pct': self._get_spread_percentage(symbol),
                'orderbook_depth': self._get_orderbook_depth(symbol),
                'open_interest': self._get_open_interest(symbol),
                'volatility': self._calculate_volatility(symbol),
                'rsi': signal_data.get('analysis_details', {}).get('rsi', {}).get('value', 50)
            }
            
            # 1. LIQUIDEZ SCORE (30%)
            liquidity_score = self._calculate_liquidity_score(combined_data)
            
            # 2. VOLATILIDAD SCORE (25%)
            volatility_score = self._calculate_volatility_score(symbol, combined_data)
            
            # 3. MARKET STRUCTURE SCORE (25%)
            structure_score = self._calculate_structure_score(combined_data)
            
            # 4. SENTIMENT SCORE (20%)
            sentiment_score = self._calculate_sentiment_score(combined_data)
            
            # Determinar régimen de mercado
            self._update_market_regime(combined_data)
            
            # Ponderación ajustada por régimen de mercado
            weights = self._get_dynamic_weights()
            
            # Calcular score total ponderado
            total_score = (
                liquidity_score * weights['liquidity'] +
                volatility_score * weights['volatility'] +
                structure_score * weights['structure'] +
                sentiment_score * weights['sentiment']
            )
            
            # Umbral adaptativo según régimen
            threshold = self._get_adaptive_threshold()
            approved = total_score <= threshold
            
            result = {
                'total_score': round(total_score, 2),
                'components': {
                    'liquidity': round(liquidity_score, 2),
                    'volatility': round(volatility_score, 2),
                    'structure': round(structure_score, 2),
                    'sentiment': round(sentiment_score, 2)
                },
                'approved': approved,
                'market_regime': self.market_regime,
                'threshold': threshold,
                'reason': f"Score: {total_score:.1f}/100 (umbral: {threshold}) - Régimen: {self.market_regime}",
                # Datos de mercado calculados (para guardar en BD)
                'market_metrics': {
                    'spread_pct': combined_data.get('spread_pct', 0),
                    'orderbook_depth': combined_data.get('orderbook_depth', 0),
                    'open_interest': combined_data.get('open_interest', 0),
                    'volatility': combined_data.get('volatility', 0),
                    'change_24h': combined_data.get('change_24h', 0),
                    'volume': combined_data.get('volume', 0),
                    'rsi': combined_data.get('rsi', 50)
                }
            }
            
            print(f"📊 Análisis de Riesgo:")
            print(f"   💧 Liquidez: {liquidity_score:.1f}/100")
            print(f"   📈 Volatilidad: {volatility_score:.1f}/100")
            print(f"   🏗️ Estructura: {structure_score:.1f}/100")
            print(f"   💭 Sentimiento: {sentiment_score:.1f}/100")
            print(f"   🎯 Score Total: {total_score:.1f}/100")
            print(f"   📊 Régimen: {self.market_regime}")
            print(f"   🎚️ Umbral: {threshold}")
            print(f"\n{'✅' if approved else '❌'} DECISIÓN: {'APROBADO' if approved else 'RECHAZADO'}")
            print(f"{'='*60}\n")
            
            return result
            
        except Exception as e:
            print(f"❌ Error en AdaptiveRiskFilter: {e}")
            import traceback
            traceback.print_exc()
            # En caso de error, aprobar (no bloquear)
            return {
                'total_score': 50,
                'components': {},
                'approved': True,
                'market_regime': 'unknown',
                'reason': f'Error en análisis: {str(e)}'
            }
    
    def _calculate_liquidity_score(self, data: Dict[str, Any]) -> float:
        """
        Combina: spread, depth, volumen, OI
        Score más bajo = mejor liquidez = menos riesgo
        """
        score = 0
        
        # Spread (0-10 puntos)
        spread_pct = data.get('spread_pct', 100)
        if spread_pct <= 0.1:
            score += 10
        elif spread_pct <= 0.5:
            score += 7
        elif spread_pct <= 1.0:
            score += 3
        else:
            score += 0
        
        # Order Book Depth (0-10 puntos)
        depth = data.get('orderbook_depth', 0)
        if depth > 50000:
            score += 10
        elif depth > 20000:
            score += 7
        elif depth > 5000:
            score += 3
        
        # Volume/OI Ratio (0-10 puntos)
        volume = data.get('volume', 0)
        oi = max(data.get('open_interest', 1), 1)
        volume_oi_ratio = volume / oi if oi > 0 else 0
        
        if 0.1 <= volume_oi_ratio <= 10:
            score += 10
        elif 0.01 <= volume_oi_ratio <= 100:
            score += 5
        
        # Normalizar a 0-100 (menos es mejor = menos riesgo)
        liquidity_risk = max(0, 30 - (score * 1.5))
        return min(100, liquidity_risk)
    
    def _calculate_volatility_score(self, symbol: str, data: Dict[str, Any]) -> float:
        """
        Calcula score de volatilidad (más alto = más riesgo)
        """
        volatility = data.get('volatility', 0)
        change_24h = abs(data.get('change_24h', 0))
        
        # Volatilidad alta = riesgo alto
        if volatility > 5.0 or change_24h > 10:
            return 80
        elif volatility > 3.0 or change_24h > 5:
            return 60
        elif volatility > 1.5 or change_24h > 3:
            return 40
        else:
            return 20
    
    def _calculate_structure_score(self, data: Dict[str, Any]) -> float:
        """
        Analiza estructura de mercado (orden book, distribución)
        """
        depth = data.get('orderbook_depth', 0)
        volume = data.get('volume', 0)
        
        # Estructura débil = riesgo alto
        if depth < 10000 or volume < 100000:
            return 70
        elif depth < 30000 or volume < 500000:
            return 50
        else:
            return 30
    
    def _calculate_sentiment_score(self, data: Dict[str, Any]) -> float:
        """
        Analiza sentimiento basado en RSI y momentum
        """
        rsi = data.get('rsi', 50)
        change_24h = data.get('change_24h', 0)
        
        # Sentimiento extremo = riesgo alto para SHORT
        if rsi > 80 and change_24h > 5:
            return 80  # Muy sobrecomprado, puede continuar
        elif rsi > 70 and change_24h > 3:
            return 60
        elif rsi > 65:
            return 40
        else:
            return 20
    
    def _get_dynamic_weights(self) -> Dict[str, float]:
        """
        Ajusta ponderaciones según régimen de mercado
        """
        regimes = {
            'normal': {'liquidity': 0.30, 'volatility': 0.25, 
                      'structure': 0.25, 'sentiment': 0.20},
            'volatile': {'liquidity': 0.40, 'volatility': 0.30,
                        'structure': 0.20, 'sentiment': 0.10},
            'trending': {'liquidity': 0.25, 'volatility': 0.20,
                        'structure': 0.35, 'sentiment': 0.20},
            'low_liquidity': {'liquidity': 0.50, 'volatility': 0.20,
                             'structure': 0.15, 'sentiment': 0.15}
        }
        return regimes.get(self.market_regime, regimes['normal'])
    
    def _get_adaptive_threshold(self) -> float:
        """
        Umbral adaptativo según régimen de mercado
        """
        thresholds = {
            'normal': 40,
            'volatile': 35,  # Más estricto en volatilidad
            'trending': 45,  # Más permisivo en tendencia
            'low_liquidity': 30  # Muy estricto en baja liquidez
        }
        return thresholds.get(self.market_regime, 40)
    
    def _update_market_regime(self, data: Dict[str, Any]):
        """
        Determina régimen de mercado actual
        """
        volatility = data.get('volatility', 0)
        depth = data.get('orderbook_depth', 0)
        change_24h = abs(data.get('change_24h', 0))
        
        if depth < 20000:
            self.market_regime = 'low_liquidity'
        elif volatility > 4.0 or change_24h > 8:
            self.market_regime = 'volatile'
        elif change_24h > 3 and volatility > 2.0:
            self.market_regime = 'trending'
        else:
            self.market_regime = 'normal'
    
    def _get_spread_percentage(self, symbol: str) -> float:
        """Obtener spread como porcentaje"""
        try:
            ticker = self.client.get_tickers(category="linear", symbol=symbol)
            if ticker.get('retCode') == 0 and ticker['result']['list']:
                ticker_data = ticker['result']['list'][0]
                bid = float(ticker_data.get('bid1Price', 0))
                ask = float(ticker_data.get('ask1Price', 0))
                last = float(ticker_data.get('lastPrice', 1))
                if last > 0:
                    spread = ((ask - bid) / last) * 100
                    return spread
            return 1.0  # Default
        except:
            return 1.0
    
    def _get_orderbook_depth(self, symbol: str) -> float:
        """Obtener profundidad del order book"""
        try:
            orderbook = self.client.get_orderbook(category="linear", symbol=symbol, limit=50)
            if orderbook.get('retCode') == 0:
                bids = orderbook['result'].get('b', [])
                asks = orderbook['result'].get('a', [])
                bid_depth = sum(float(b[0]) * float(b[1]) for b in bids[:10])
                ask_depth = sum(float(a[0]) * float(a[1]) for a in asks[:10])
                return (bid_depth + ask_depth) / 2
            return 0
        except:
            return 0
    
    def _get_open_interest(self, symbol: str) -> float:
        """Obtener open interest"""
        try:
            oi = self.client.get_open_interest(category="linear", symbol=symbol, interval="5min")
            if oi.get('retCode') == 0 and oi['result']['list']:
                return float(oi['result']['list'][0].get('openInterest', 0))
            return 0
        except:
            return 0
    
    def _calculate_volatility(self, symbol: str) -> float:
        """Calcular volatilidad histórica"""
        try:
            klines = self.client.get_kline(
                category="linear",
                symbol=symbol,
                interval="60",
                limit=24
            )
            if klines.get('retCode') == 0 and klines['result']['list']:
                closes = [float(k[4]) for k in klines['result']['list']]
                if len(closes) > 1:
                    returns = [(closes[i] - closes[i+1]) / closes[i+1] for i in range(len(closes)-1)]
                    if returns:
                        std = statistics.stdev(returns) if len(returns) > 1 else 0
                        return std * 100  # Como porcentaje
            return 0
        except:
            return 0


class TradingMLFilter:
    """
    🤖 FILTRO DE MACHINE LEARNING
    
    Modelo ML que aprende de operaciones pasadas para predecir
    probabilidad de éxito de una señal.
    
    Nota: Requiere entrenamiento previo con datos históricos.
    Si no hay modelo entrenado, retorna aprobación por defecto.
    """
    
    def __init__(self, client: HTTP, model_path: Optional[str] = None):
        self.client = client
        self.name = "TradingMLFilter"
        
        # Determinar ruta del modelo
        if model_path is None:
            script_dir = os.path.dirname(os.path.abspath(__file__))
            model_path = os.path.join(script_dir, 'data', 'trading_model.pkl')
        self.model_path = model_path
        
        self.model = None
        self.scaler = None
        self.features = [
            'price_change_24h',
            'volume_24h',
            'spread_pct',
            'basis_pct',
            'funding_rate',
            'oi_change_24h',
            'rsi',
            'top_traders_long_ratio',
            'market_cap_rank'
        ]
        
        # Intentar cargar modelo si existe
        self.load_model()
    
    def load_model(self) -> bool:
        """Cargar modelo entrenado desde archivo"""
        try:
            if os.path.exists(self.model_path):
                try:
                    import joblib
                    # Verificar que scikit-learn esté disponible antes de cargar
                    try:
                        from sklearn.ensemble import RandomForestClassifier
                        from sklearn.preprocessing import StandardScaler
                    except ImportError:
                        print(f"⚠️ scikit-learn no disponible - No se puede cargar modelo ML")
                        print(f"   💡 Instala: pip install scikit-learn")
                        return False
                    
                    model_data = joblib.load(self.model_path)
                    self.model = model_data.get('model')
                    self.scaler = model_data.get('scaler')
                    
                    if self.model is None or self.scaler is None:
                        print(f"⚠️ Modelo ML inválido en: {self.model_path}")
                        return False
                    
                    print(f"✅ Modelo ML cargado desde: {self.model_path}")
                    return True
                except ImportError as import_err:
                    if 'joblib' in str(import_err).lower():
                        print(f"⚠️ joblib no disponible - ML Filter deshabilitado")
                        print(f"   💡 Instala: pip install joblib")
                    else:
                        print(f"⚠️ Dependencia faltante: {import_err}")
                    return False
            else:
                print(f"ℹ️ Modelo ML no encontrado en: {self.model_path}")
                print(f"   💡 El filtro ML aprobará por defecto hasta que se entrene un modelo")
                return False
        except Exception as e:
            print(f"⚠️ Error cargando modelo ML: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def prepare_features(self, symbol: str, market_data: Dict[str, Any], 
                        signal_data: Dict[str, Any], funding_rate: Optional[float] = None) -> Dict[str, Any]:
        """
        Prepara features para el modelo
        
        Args:
            symbol: Par de trading
            market_data: Datos de mercado
            signal_data: Datos de la señal
            funding_rate: Funding rate actual (opcional)
            
        Returns:
            dict: Features preparadas
        """
        features = {}
        
        # Features básicas
        features['price_change_24h'] = market_data.get('change_24h', 0)
        features['volume_24h'] = market_data.get('volume', 0) / 1000000  # En millones
        
        # Spread
        try:
            ticker = self.client.get_tickers(category="linear", symbol=symbol)
            if ticker.get('retCode') == 0 and ticker['result']['list']:
                ticker_data = ticker['result']['list'][0]
                bid = float(ticker_data.get('bid1Price', 0))
                ask = float(ticker_data.get('ask1Price', 0))
                last = float(ticker_data.get('lastPrice', 1))
                if last > 0:
                    features['spread_pct'] = ((ask - bid) / last) * 100
                else:
                    features['spread_pct'] = 1.0
            else:
                features['spread_pct'] = 1.0
        except:
            features['spread_pct'] = 1.0
        
        # Basis (diferencia entre spot y futures)
        features['basis_pct'] = 0.0  # Por defecto, se puede calcular si hay acceso a spot
        
        # Funding rate
        features['funding_rate'] = (funding_rate * 100) if funding_rate is not None else 0.0
        
        # Open Interest change (simplificado)
        features['oi_change_24h'] = 0.0  # Se puede calcular con datos históricos
        
        # RSI
        rsi_data = signal_data.get('analysis_details', {}).get('rsi', {})
        features['rsi'] = rsi_data.get('value', 50)
        
        # Top traders ratio (simplificado - requeriría datos adicionales)
        features['top_traders_long_ratio'] = 50.0  # Por defecto
        
        # Market cap rank (simplificado)
        features['market_cap_rank'] = 100.0  # Por defecto
        
        return features
    
    def predict(self, symbol: str, market_data: Dict[str, Any], 
               signal_data: Dict[str, Any], funding_rate: Optional[float] = None) -> Dict[str, Any]:
        """
        Predice probabilidad de éxito (0-1)
        
        Returns:
            dict: {
                'probability': float (0-1),
                'approved': bool,
                'confidence': float,
                'reason': str
            }
        """
        try:
            print(f"\n{'='*60}")
            print(f"🤖 FILTRO ML para {symbol}")
            print(f"{'='*60}")
            
            # Si no hay modelo, aprobar por defecto
            if self.model is None or self.scaler is None:
                print(f"ℹ️ Modelo ML no disponible - Aprobando por defecto")
                print(f"   💡 Entrena un modelo para activar predicciones ML")
                print(f"{'='*60}\n")
                return {
                    'probability': 0.5,
                    'approved': True,
                    'confidence': 0.0,
                    'reason': 'Modelo no disponible - Aprobación por defecto'
                }
            
            # Preparar features
            features_dict = self.prepare_features(symbol, market_data, signal_data, funding_rate)
            
            # Convertir a DataFrame (requiere pandas)
            try:
                import pandas as pd
                # Importar scikit-learn para usar el modelo y scaler cargados
                # (aunque los objetos ya están cargados, necesitamos las clases para funcionar)
                try:
                    from sklearn.ensemble import RandomForestClassifier
                    from sklearn.preprocessing import StandardScaler
                except ImportError:
                    print(f"⚠️ scikit-learn no disponible - ML Filter deshabilitado")
                    return {
                        'probability': 0.5,
                        'approved': True,
                        'confidence': 0.0,
                        'reason': 'scikit-learn no disponible - Aprobación por defecto'
                    }
                
                X = pd.DataFrame([features_dict])
                
                # Seleccionar solo las features que el modelo espera
                X = X[[col for col in self.features if col in X.columns]]
                
                # Escalar
                X_scaled = self.scaler.transform(X)
                
                # Predecir
                probability = self.model.predict_proba(X_scaled)[0][1]  # Probabilidad de éxito
                
                # Umbral de aprobación
                approved = probability >= 0.65  # 65% mínimo
                
                result = {
                    'probability': round(probability, 3),
                    'approved': approved,
                    'confidence': round(probability, 3),
                    'reason': f'Probabilidad: {probability:.1%} (umbral: 65%)'
                }
                
                print(f"📊 Predicción ML:")
                print(f"   🎯 Probabilidad de éxito: {probability:.1%}")
                print(f"   📊 Umbral mínimo: 65%")
                print(f"   {'✅' if approved else '❌'} DECISIÓN: {'APROBADO' if approved else 'RECHAZADO'}")
                print(f"{'='*60}\n")
                
                return result
                
            except ImportError as import_err:
                missing_lib = str(import_err)
                if 'pandas' in missing_lib.lower():
                    print(f"⚠️ pandas no disponible - ML Filter deshabilitado")
                elif 'sklearn' in missing_lib.lower() or 'scikit' in missing_lib.lower():
                    print(f"⚠️ scikit-learn no disponible - ML Filter deshabilitado")
                else:
                    print(f"⚠️ Dependencia faltante ({missing_lib}) - ML Filter deshabilitado")
                return {
                    'probability': 0.5,
                    'approved': True,
                    'confidence': 0.0,
                    'reason': f'Dependencia faltante - Aprobación por defecto'
                }
            
        except Exception as e:
            print(f"❌ Error en TradingMLFilter: {e}")
            import traceback
            traceback.print_exc()
            # En caso de error, aprobar (no bloquear)
            return {
                'probability': 0.5,
                'approved': True,
                'confidence': 0.0,
                'reason': f'Error en predicción: {str(e)}'
            }
    
    def train(self, historical_data: list, labels: list, save_path: Optional[str] = None) -> float:
        """
        Entrena con datos históricos
        
        Args:
            historical_data: lista de dicts con features
            labels: 0=pérdida, 1=ganancia
            save_path: Ruta donde guardar el modelo (opcional)
            
        Returns:
            float: Accuracy del modelo entrenado
        """
        try:
            import pandas as pd
            from sklearn.ensemble import RandomForestClassifier
            from sklearn.preprocessing import StandardScaler
            import joblib
            
            if not historical_data or not labels:
                print(f"❌ Datos insuficientes para entrenar")
                return 0.0
            
            df = pd.DataFrame(historical_data)
            
            # Verificar que todas las features estén presentes
            missing_features = [f for f in self.features if f not in df.columns]
            if missing_features:
                print(f"⚠️ Features faltantes: {missing_features}")
                # Agregar features faltantes con valores por defecto
                for feature in missing_features:
                    df[feature] = 0.0
            
            X = df[self.features]
            y = labels
            
            # Escalar
            self.scaler = StandardScaler()
            X_scaled = self.scaler.fit_transform(X)
            
            # Entrenar modelo
            self.model = RandomForestClassifier(
                n_estimators=100,
                max_depth=10,
                random_state=42,
                class_weight='balanced'
            )
            self.model.fit(X_scaled, y)
            
            # Calcular accuracy
            accuracy = self.model.score(X_scaled, y)
            
            # Guardar modelo
            save_path = save_path or self.model_path
            joblib.dump({
                'model': self.model,
                'scaler': self.scaler
            }, save_path)
            
            print(f"✅ Modelo ML entrenado exitosamente")
            print(f"   📊 Accuracy: {accuracy:.1%}")
            print(f"   💾 Guardado en: {save_path}")
            
            return accuracy
            
        except ImportError as e:
            print(f"❌ Dependencias faltantes para entrenamiento: {e}")
            print(f"   💡 Instala: pip install pandas scikit-learn joblib")
            return 0.0
        except Exception as e:
            print(f"❌ Error entrenando modelo: {e}")
            import traceback
            traceback.print_exc()
            return 0.0

# ====================================================================
# FIN DE FILTROS AVANZADOS
# ====================================================================

class TerminalPanterPamp:
    def __init__(self, executor_port=5556):
        self.name = "TERMINAL_PANTERMODEL_V2" 
        # LO QUE SE REGISTRO EN DBModelPamv2.db con nombre TERMINAL_PANTERPAMP ES TERMINAL_PANTERMODEL_V2
        self.strategy = "PANTERMODEL_V2"
        self.executor_port = executor_port
        self.running = False
        
        # REAL Bybit API Client
        self.client = HTTP(
            testnet=BYBIT_TESTNET,
            api_key=BYBIT_API_KEY,
            api_secret=BYBIT_API_SECRET,
            timeout=30
        )
        
        # ====================================================================
        # 📊 CONFIGURACIÓN DE TRADING - VALORES ESPECÍFICOS CONFIGURACIÓN BOT
        # ====================================================================
        self.config = {
            # Trading Mode
            "trading_side": "SHORT",      # SHORT para esta estrategia
            "side": "Sell",               # Side de la orden
            
            # Trading Parameters
            "leverage": 3,                # Leverage 3x
            "margin_mode": "ISOLATED",    # Modo de margen
            "order_value_usdt": 8,        # Valor de orden en USDT
            "max_open_positions": 2,      # Máximo 2 posiciones abiertas
            "take_profit_percentage": 0.5,  # TP: 0.34%
            
            # Signal Detection
            "change_threshold": 2.5,
            "liquidity_threshold": 70000,  # Volumen mínimo 24h  2500000
            "order_book_threshold": 300000,   # Profundidad mínima order book
            "timeframe": "60",
            "threshold_potential": 2.0,   # Pump detection (positive)
            "threshold_confirmed": 3.0,   # Confirmed pump
            "rsi_potential": 65,          # High RSI for pumps
            "rsi_severe": 70,             # Very high RSI
            "required_pattern": "three_white_soldiers",
            "score_threshold": 70,
            "check_interval": 8,          # Fast detection for pumps
            "pair_cooldown_hours": 72,    # Cooldown para evitar trading repetido
            
            # Risk Management
            "stop_loss_enabled": False,      # Activar/Desactivar Stop Loss (True = ON, False = OFF)
            "stop_loss_percentage": 5,   # SL: 0.6% (solo si stop_loss_enabled = True)
            
            # ====================================================================
            # 🔍 LIMITACIÓN DE BÚSQUEDA DE PUMPS
            # ====================================================================
            "max_symbols_to_analyze": None,  # None o Numero maximo de simbolos a analizar
            "analyze_top_by_volume": True,   # Analizar primero los de mayor volumen
            "min_price_change_for_scan": 0,  # Mínimo cambio de precio para incluir en análisis (1.5%)
            "allowed_symbols_only": False,   # Si True, solo analiza símbolos en allowed_symbols
            "allowed_symbols": [],           # Lista específica de símbolos permitidos (ej: ["BTCUSDT", "ETHUSDT"])
            
            # Excluded Symbols
            "excluded_symbols": [
                "0GUSDT","JELLYJELLYUSDT","INUSDT", "BANUSDT","MAGMAUSDT", "10000000AIDOGEUSDT", 
                "1000SHIBUSDT","ALCHUSDT","B2USDT","1000LUNCUSDT", "BTRUSDT", 
                "DOLOUSDT","ARCUSDT", "RHEAUSDT","BARDUSDT","BOBAUSDT","BUSDT","RIVERUSDT","BANANAS31USDT","AXSUSDT","DOGUSDT","AIOUSDT","MUSDT"
            ]
        }
        
        # Base de datos para estados locales (en mismo directorio del script)
        script_dir = os.path.dirname(os.path.abspath(__file__))
        data_dir = os.path.join(script_dir, "data")
        os.makedirs(data_dir, exist_ok=True)
        self.local_db_path = os.path.join(data_dir, "DBModelPamv2Agent.db")
        self.config_file_path = os.path.join(data_dir, "bot_config.json")
        self.init_local_db()
        self.load_config_file()
        
        # Base de datos para señales aprobadas V2 (con filtro bybit_fixed)
        self.v2_signals_db_path = os.path.join(data_dir, "DBRegistrosPamv2Agent.db")
        self.init_v2_signals_db()
        
        # Inicializar filtro bybit_fixed_bot
        self.bybit_filter = BybitFixedFilter(testnet=BYBIT_TESTNET, interval='1h')
        
        # 🤖 Inicializar Agentes de IA
        self.funding_agent = FundingRateTrendAgent(self.client)
        self.context_agent = MarketContextAgent(self.client)
        self.decision_maker = DualAgentDecisionMaker(self.funding_agent, self.context_agent)
        
        # 🎯 Inicializar Filtros Avanzados
        self.adaptive_risk_filter = AdaptiveRiskFilter(self.client)
        self.ml_filter = TradingMLFilter(self.client)
        self.market_structure_agent = MarketStructureAgent(self.client)  # Nuevo agente de estructura de mercado
        
        # Estado de terminal
        self.active_monitoring = False
        self.last_scan_time = None
        self.signals_detected = 0
        self.last_trade_time = None  # Tiempo de última operación para cooldown
        
        # Thread lock para evitar ejecuciones simultáneas
        self.execution_lock = threading.Lock()
        
        print(f"🎯 {self.name} initialized - SHORT signal detection optimized")
        print(f"🔍 Filtro BybitFixed activado - Requiere: BUY con confianza >=82%")
        print(f"🤖 Agentes IA activados:")
        print(f"   - FundingRateTrendAgent: Detector de picos bajistas")
        print(f"   - MarketContextAgent: Análisis de contexto de mercado")
        print(f"   - DualAgentDecisionMaker: Coordinador de decisiones")
        print(f"🎯 Filtros Avanzados activados:")
        print(f"   - AdaptiveRiskFilter: Filtro adaptativo de riesgo multidimensional")
        print(f"   - TradingMLFilter: Filtro de Machine Learning (requiere modelo entrenado)")
        print(f"   - MarketStructureAgent: Análisis avanzado de estructura (OI, Funding, Basis, Spread)")
        print(f"\n{'='*60}")
        if EXECUTE_REAL_TRADES_PAMV2:
            print(f"💰 MODO: ✅ TRADING REAL ACTIVADO")
            print(f"⚠️  ATENCIÓN: Las operaciones se ejecutarán en Bybit")
        else:
            print(f"💰 MODO: ⚠️  TEST/SIMULACIÓN")
            print(f"✅ Solo detección y análisis (NO ejecuta trades reales)")
            print(f"💡 Las señales aprobadas NO enviarán órdenes a Bybit")
        print(f"{'='*60}\n")
        if EXECUTE_REAL_TRADES_PAMV2:
            print(f"📊 Configuración Trading:")
            print(f"   - Trading Side: {self.config['trading_side']}")
            print(f"   - Leverage: {self.config['leverage']}x")
            print(f"   - Order Value: ${self.config['order_value_usdt']} USDT")
            print(f"   - Take Profit: {self.config['take_profit_percentage']}%")
            print(f"   - Max Positions: {self.config['max_open_positions']}")
            print(f"   - Trade Cooldown: {self.config.get('trade_cooldown_seconds', 60)}s")
    
    def init_local_db(self):
        """Initialize local terminal database"""
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS terminal_state (
                    id INTEGER PRIMARY KEY,
                    terminal_name TEXT,
                    last_scan_time TEXT,
                    signals_detected INTEGER,
                    uptime_hours REAL,
                    avg_scan_time_ms REAL
                )
            """)
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS detected_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    signal_time TEXT,
                    price REAL,
                    change_percentage REAL,
                    volume REAL,
                    rsi REAL,
                    signal_quality TEXT,
                    pump_score REAL,
                    sent_to_executor INTEGER DEFAULT 0
                )
            """)
            
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS active_positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    strategy TEXT,
                    order_id TEXT,
                    entry_price REAL,
                    exit_price REAL,
                    opened_at TEXT NOT NULL,
                    opened_at_cdmx TEXT,
                    closed_at TEXT,
                    closed_at_cdmx TEXT,
                    status TEXT DEFAULT 'OPEN',
                    funding_rate_1 REAL,
                    funding_rate_2 REAL,
                    funding_rate_1_timestamp TEXT,
                    funding_rate_2_timestamp TEXT
                )
            """)
            
            # 🤖 Tabla para registrar decisiones de Agentes IA
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ai_agent_decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    timestamp_cdmx TEXT NOT NULL,
                    final_approved INTEGER NOT NULL,
                    final_reason TEXT,
                    combined_score REAL,
                    priority TEXT,
                    funding_agent_approved INTEGER,
                    funding_risk_level TEXT,
                    funding_risk_score REAL,
                    context_agent_approved INTEGER,
                    context_confidence REAL,
                    signal_pump_score REAL,
                    signal_price_change REAL,
                    recommendations TEXT,
                    full_decision_json TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            
            # Índice para búsquedas rápidas
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_ai_decisions_symbol_date 
                ON ai_agent_decisions(symbol, timestamp_cdmx)
            """)
            
            # 🎯 Tabla para señales que pasaron TODOS los filtros
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS fully_approved_signals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    timestamp_cdmx TEXT NOT NULL,
                    
                    -- Información de precio y mercado
                    price REAL NOT NULL,
                    price_change_percent REAL,
                    volume REAL,
                    pump_score REAL,
                    signal_quality TEXT,
                    
                    -- Resultados de filtros (todos aprobados)
                    bybit_fixed_confidence REAL,
                    bybit_fixed_action TEXT,
                    funding_rate_approved INTEGER,
                    funding_rate_1 REAL,
                    ai_agents_approved INTEGER,
                    ai_combined_score REAL,
                    ai_priority TEXT,
                    risk_filter_score REAL,
                    risk_regime TEXT,
                    ml_filter_probability REAL,
                    
                    -- Estado de ejecución
                    trade_executed INTEGER DEFAULT 0,
                    execution_status TEXT,
                    rejection_reason TEXT,
                    order_id TEXT,
                    actual_entry_price REAL,
                    
                    -- 📝 Seguimiento manual del resultado
                    manual_result TEXT,  -- 'WIN', 'LOSS', 'BREAKEVEN', NULL
                    manual_result_notes TEXT,  -- Notas adicionales del usuario
                    manual_result_updated_at TEXT,  -- Fecha de actualización manual
                    manual_exit_price REAL,  -- Precio de salida registrado manualmente
                    manual_pnl_percent REAL,  -- PnL % registrado manualmente
                    
                    -- Datos adicionales
                    spread_pct REAL,
                    orderbook_depth REAL,
                    volatility REAL,
                    full_analysis_json TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_fully_approved_symbol_date 
                ON fully_approved_signals(symbol, timestamp_cdmx)
            """)
            
            # 🎯 Tabla para registrar análisis del Filtro Adaptativo de Riesgo
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS adaptive_risk_analysis (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    timestamp_cdmx TEXT NOT NULL,
                    approved INTEGER NOT NULL,
                    total_score REAL NOT NULL,
                    threshold REAL NOT NULL,
                    market_regime TEXT NOT NULL,
                    liquidity_score REAL,
                    volatility_score REAL,
                    structure_score REAL,
                    sentiment_score REAL,
                    spread_pct REAL,
                    orderbook_depth REAL,
                    open_interest REAL,
                    volatility REAL,
                    price_change_24h REAL,
                    volume_24h REAL,
                    rsi REAL,
                    reason TEXT,
                    full_analysis_json TEXT,
                    created_at TEXT NOT NULL
                )
            """)
            
            # Índice para búsquedas rápidas
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_risk_analysis_symbol_date 
                ON adaptive_risk_analysis(symbol, timestamp_cdmx)
            """)
            
            # 🔧 AUTO-MIGRACIÓN: Verificar y agregar columnas CDMX si no existen
            cursor.execute("PRAGMA table_info(active_positions)")
            columns = [col[1] for col in cursor.fetchall()]
            
            migration_needed = False
            
            if 'opened_at_cdmx' not in columns:
                print("📝 Migración: Agregando columna 'opened_at_cdmx'...")
                cursor.execute("ALTER TABLE active_positions ADD COLUMN opened_at_cdmx TEXT")
                migration_needed = True
            
            if 'closed_at_cdmx' not in columns:
                print("📝 Migración: Agregando columna 'closed_at_cdmx'...")
                cursor.execute("ALTER TABLE active_positions ADD COLUMN closed_at_cdmx TEXT")
                migration_needed = True
            
            # 🔧 AUTO-MIGRACIÓN: Verificar y agregar columnas de Funding Rate si no existen
            if 'funding_rate_1' not in columns:
                print("📝 Migración: Agregando columna 'funding_rate_1'...")
                cursor.execute("ALTER TABLE active_positions ADD COLUMN funding_rate_1 REAL")
                migration_needed = True
            
            if 'funding_rate_2' not in columns:
                print("📝 Migración: Agregando columna 'funding_rate_2'...")
                cursor.execute("ALTER TABLE active_positions ADD COLUMN funding_rate_2 REAL")
                migration_needed = True
            
            if 'funding_rate_1_timestamp' not in columns:
                print("📝 Migración: Agregando columna 'funding_rate_1_timestamp'...")
                cursor.execute("ALTER TABLE active_positions ADD COLUMN funding_rate_1_timestamp TEXT")
                migration_needed = True
            
            if 'funding_rate_2_timestamp' not in columns:
                print("📝 Migración: Agregando columna 'funding_rate_2_timestamp'...")
                cursor.execute("ALTER TABLE active_positions ADD COLUMN funding_rate_2_timestamp TEXT")
                migration_needed = True
            
            if migration_needed:
                # Actualizar registros existentes con horario CDMX
                print("🔄 Actualizando registros existentes con horario CDMX...")
                
                cdmx_tz = pytz.timezone('America/Mexico_City')
                utc_tz = pytz.UTC
                
                # Actualizar opened_at_cdmx
                cursor.execute("""
                    SELECT id, opened_at FROM active_positions 
                    WHERE opened_at_cdmx IS NULL AND opened_at IS NOT NULL
                """)
                for row_id, opened_at_utc in cursor.fetchall():
                    try:
                        dt_utc = datetime.datetime.fromisoformat(opened_at_utc)
                        if dt_utc.tzinfo is None:
                            dt_utc = utc_tz.localize(dt_utc)
                        dt_cdmx = dt_utc.astimezone(cdmx_tz)
                        cursor.execute("""
                            UPDATE active_positions 
                            SET opened_at_cdmx = ? 
                            WHERE id = ?
                        """, (dt_cdmx.strftime('%Y-%m-%d %H:%M:%S'), row_id))
                    except:
                        pass
                
                # Actualizar closed_at_cdmx
                cursor.execute("""
                    SELECT id, closed_at FROM active_positions 
                    WHERE closed_at_cdmx IS NULL AND closed_at IS NOT NULL
                """)
                for row_id, closed_at_utc in cursor.fetchall():
                    try:
                        dt_utc = datetime.datetime.fromisoformat(closed_at_utc)
                        if dt_utc.tzinfo is None:
                            dt_utc = utc_tz.localize(dt_utc)
                        dt_cdmx = dt_utc.astimezone(cdmx_tz)
                        cursor.execute("""
                            UPDATE active_positions 
                            SET closed_at_cdmx = ? 
                            WHERE id = ?
                        """, (dt_cdmx.strftime('%Y-%m-%d %H:%M:%S'), row_id))
                    except:
                        pass
                
                print("✅ Migración completada - Columnas CDMX agregadas")
            
            conn.commit()
            conn.close()
            print(f"✅ Local database initialized: {self.local_db_path}")
            
        except Exception as e:
            print(f"❌ Error initializing local database: {e}")
    
    def load_config_file(self):
        """Cargar configuración desde archivo JSON"""
        try:
            if os.path.exists(self.config_file_path):
                with open(self.config_file_path, 'r', encoding='utf-8') as f:
                    file_config = json.load(f)
                    # Actualizar config con valores del archivo
                    if 'trade_cooldown_seconds' in file_config:
                        self.config['trade_cooldown_seconds'] = file_config['trade_cooldown_seconds']
                    if 'position_close_cooldown_seconds' in file_config:
                        self.config['position_close_cooldown_seconds'] = file_config['position_close_cooldown_seconds']
                    
                    # 🎯 NUEVO: Cargar configuración de Trading (Take Profit, Stop Loss)
                    if 'take_profit_percentage' in file_config:
                        self.config['take_profit_percentage'] = file_config['take_profit_percentage']
                    if 'stop_loss_enabled' in file_config:
                        self.config['stop_loss_enabled'] = file_config['stop_loss_enabled']
                    if 'stop_loss_percentage' in file_config:
                        self.config['stop_loss_percentage'] = file_config['stop_loss_percentage']
                    
                    # 🎯 NUEVO: Cargar confianza mínima del filtro
                    if 'min_confidence_filter' in file_config:
                        self.config['min_confidence_filter'] = file_config['min_confidence_filter']
                    else:
                        self.config['min_confidence_filter'] = 82.0  # Por defecto: 82%
                    
                    # 🔧 NUEVO: Cargar modo trading (activar/desactivar ejecución de trades)
                    if 'trading_mode_enabled' in file_config:
                        self.config['trading_mode_enabled'] = file_config['trading_mode_enabled']
                    else:
                        # Por defecto: True (trading activo) para mantener compatibilidad
                        self.config['trading_mode_enabled'] = True
                    
                    # Guardar última vez de trade si existe
                    if 'last_trade_time' in file_config and file_config['last_trade_time']:
                        self.last_trade_time = file_config.get('last_trade_time')
                    # Guardar última vez que se cerró una posición
                    if 'last_position_closed_time' in file_config and file_config['last_position_closed_time']:
                        self.last_position_closed_time = file_config.get('last_position_closed_time')
                    else:
                        self.last_position_closed_time = None
                    print(f"✅ Configuración cargada desde {self.config_file_path}")
                    print(f"   🔧 Modo Trading: {'✅ ACTIVO' if self.config.get('trading_mode_enabled', True) else '⏸️  SOLO DETECCIÓN'}")
                    print(f"   ⏱️ Cooldown entre operaciones: {self.config.get('trade_cooldown_seconds', 60)}s")
                    print(f"   ⏱️ Cooldown tras cierre: {self.config.get('position_close_cooldown_seconds', 60)}s")
                    print(f"   🎯 Take Profit: {self.config.get('take_profit_percentage', 0.5)}%")
                    print(f"   🛑 Stop Loss: {'ACTIVO' if self.config.get('stop_loss_enabled', False) else 'INACTIVO'} ({self.config.get('stop_loss_percentage', 5.0)}%)")
            else:
                # Crear archivo con valores por defecto
                default_config = {
                    "trading_mode_enabled": True,  # Por defecto: trading activo
                    "trade_cooldown_seconds": 60,
                    "position_close_cooldown_seconds": 60,
                    "take_profit_percentage": 0.5,
                    "min_confidence_filter": 82.0,  # Confianza mínima: 82%
                    "stop_loss_enabled": False,
                    "stop_loss_percentage": 5.0,
                    "last_trade_time": None,
                    "last_position_closed_time": None
                }
                with open(self.config_file_path, 'w', encoding='utf-8') as f:
                    json.dump(default_config, f, indent=2, ensure_ascii=False)
                self.config['trading_mode_enabled'] = True
                self.config['trade_cooldown_seconds'] = 60
                self.config['position_close_cooldown_seconds'] = 60
                self.last_position_closed_time = None
                print(f"✅ Archivo de configuración creado: {self.config_file_path}")
                print(f"   🔧 Modo Trading: ✅ ACTIVO (por defecto)")
        except Exception as e:
            print(f"⚠️ Error cargando configuración: {e}")
            self.config['trading_mode_enabled'] = True  # Por defecto: activo
            self.config['trade_cooldown_seconds'] = 60  # Valor por defecto
            self.config['position_close_cooldown_seconds'] = 60
            self.config['take_profit_percentage'] = 0.5
            self.config['stop_loss_enabled'] = False
            self.config['stop_loss_percentage'] = 5.0
            self.last_position_closed_time = None
    
    def save_last_trade_time(self):
        """Guardar tiempo de última operación en archivo JSON"""
        try:
            if os.path.exists(self.config_file_path):
                with open(self.config_file_path, 'r', encoding='utf-8') as f:
                    file_config = json.load(f)
            else:
                file_config = {}
            
            file_config['last_trade_time'] = datetime.datetime.now().isoformat()
            self.last_trade_time = file_config['last_trade_time']  # Actualizar también en memoria
            
            with open(self.config_file_path, 'w', encoding='utf-8') as f:
                json.dump(file_config, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"⚠️ Error guardando tiempo de última operación: {e}")
    
    def save_last_position_closed_time(self):
        """Guardar tiempo de último cierre de posición en archivo JSON"""
        try:
            if os.path.exists(self.config_file_path):
                with open(self.config_file_path, 'r', encoding='utf-8') as f:
                    file_config = json.load(f)
            else:
                file_config = {}
            
            file_config['last_position_closed_time'] = datetime.datetime.now().isoformat()
            self.last_position_closed_time = file_config['last_position_closed_time']  # Actualizar también en memoria
            
            with open(self.config_file_path, 'w', encoding='utf-8') as f:
                json.dump(file_config, f, indent=2, ensure_ascii=False)
            
            print(f"⏰ Tiempo de cierre guardado: {file_config['last_position_closed_time']}")
        except Exception as e:
            print(f"⚠️ Error guardando tiempo de cierre: {e}")
    
    def _check_trade_cooldown(self) -> bool:
        """
        Verificar si ha pasado el tiempo de cooldown desde la última operación
        Ahora verifica AMBOS:
        1. Tiempo desde última apertura de operación
        2. Tiempo desde último cierre de posición
        """
        try:
            cooldown_seconds = self.config.get('trade_cooldown_seconds', 60)
            close_cooldown_seconds = self.config.get('position_close_cooldown_seconds', 60)
            
            current_time = datetime.datetime.now()
            
            # ===================================================================
            # CHECK 1: Cooldown desde última APERTURA de operación
            # ===================================================================
            if self.last_trade_time:
                try:
                    last_trade_dt = datetime.datetime.fromisoformat(self.last_trade_time)
                    elapsed_seconds = (current_time - last_trade_dt).total_seconds()
                    
                    if elapsed_seconds < cooldown_seconds:
                        remaining_seconds = cooldown_seconds - elapsed_seconds
                        print(f"⏰ COOLDOWN APERTURA ACTIVO: {remaining_seconds:.1f}s restantes")
                        print(f"   🕐 Última apertura: {last_trade_dt.strftime('%H:%M:%S')}")
                        print(f"   🕐 Tiempo actual: {current_time.strftime('%H:%M:%S')}")
                        return False
                except (ValueError, TypeError):
                    pass  # Ignorar si formato inválido
            
            # ===================================================================
            # CHECK 2: Cooldown desde último CIERRE de posición
            # ===================================================================
            if self.last_position_closed_time:
                try:
                    last_close_dt = datetime.datetime.fromisoformat(self.last_position_closed_time)
                    elapsed_seconds = (current_time - last_close_dt).total_seconds()
                    
                    if elapsed_seconds < close_cooldown_seconds:
                        remaining_seconds = close_cooldown_seconds - elapsed_seconds
                        print(f"⏰ COOLDOWN CIERRE ACTIVO: {remaining_seconds:.1f}s restantes")
                        print(f"   🕐 Último cierre: {last_close_dt.strftime('%H:%M:%S')}")
                        print(f"   🕐 Tiempo actual: {current_time.strftime('%H:%M:%S')}")
                        print(f"   💡 Esperando {remaining_seconds:.1f}s antes de abrir nueva operación")
                        return False
                except (ValueError, TypeError):
                    pass  # Ignorar si formato inválido
            
            # ✅ Ambos cooldowns han pasado
            return True
            
        except Exception as e:
            print(f"⚠️ Error verificando cooldown: {e}")
            return True  # Permitir operar si hay error
    
    def _check_funding_rate_filter(self, symbol: str) -> Dict[str, Any]:
        """
        🔍 FILTRO DE FUNDING RATE MEJORADO
        Consulta los últimos 18 funding rates y verifica que TODOS sean POSITIVOS.
        
        Reglas:
        - Si TODOS los 18 funding rates son POSITIVOS (>0) → Operación permitida ✅
        - Si ALGÚN funding rate es NEGATIVO (≤0) en los últimos 18 → Operación rechazada ❌
        
        Args:
            symbol: Par de trading (ej: BTCUSDT)
            
        Returns:
            dict: {
                'approved': bool,
                'reason': str,
                'funding_rate_1': float,  # Más reciente
                'funding_rate_2': float,  # Anterior (para compatibilidad)
                'funding_rate_1_timestamp': str,
                'funding_rate_2_timestamp': str,
                'total_checked': int,  # Total de registros verificados
                'negative_count': int,  # Cantidad de funding rates negativos encontrados
                'all_rates': list  # Lista de todos los funding rates verificados
            }
        """
        try:
            print(f"\n{'='*60}")
            print(f"💰 VERIFICANDO FUNDING RATE PARA {symbol}")
            print(f"📊 Verificando los últimos 18 registros de funding rate")
            print(f"{'='*60}")
            
            # Obtener últimos 18 funding rates
            funding_response = self.client.get_funding_rate_history(
                category="linear",
                symbol=symbol,
                limit=18
            )
            
            if funding_response.get('retCode') != 0:
                error_msg = funding_response.get('retMsg', 'Error desconocido')
                print(f"⚠️ Error obteniendo funding rate: {error_msg}")
                # En caso de error, PERMITIR operación (no bloquear por error de API)
                return {
                    'approved': True,
                    'reason': f'Error API (permitido): {error_msg}',
                    'funding_rate_1': None,
                    'funding_rate_2': None,
                    'funding_rate_1_timestamp': None,
                    'funding_rate_2_timestamp': None,
                    'total_checked': 0,
                    'negative_count': 0,
                    'all_rates': []
                }
            
            result = funding_response.get('result', {})
            funding_list = result.get('list', [])
            
            if not funding_list or len(funding_list) == 0:
                print(f"⚠️ No se encontraron registros de funding rate")
                # Si no hay datos, PERMITIR operación
                return {
                    'approved': True,
                    'reason': 'No hay datos disponibles (permitido)',
                    'funding_rate_1': None,
                    'funding_rate_2': None,
                    'funding_rate_1_timestamp': None,
                    'funding_rate_2_timestamp': None,
                    'total_checked': 0,
                    'negative_count': 0,
                    'all_rates': []
                }
            
            # Ordenar por timestamp (más reciente primero)
            funding_list_sorted = sorted(
                funding_list, 
                key=lambda x: int(x.get('fundingRateTimestamp', 0)), 
                reverse=True
            )
            
            # Extraer todos los funding rates
            all_rates = []
            negative_rates = []
            negative_indices = []
            
            for idx, fr_data in enumerate(funding_list_sorted):
                fr_value = float(fr_data.get('fundingRate', 0))
                fr_timestamp = fr_data.get('fundingRateTimestamp', '')
                
                # Convertir timestamp a formato legible
                try:
                    fr_time_str = datetime.datetime.fromtimestamp(int(fr_timestamp) / 1000).strftime('%Y-%m-%d %H:%M:%S')
                except:
                    fr_time_str = str(fr_timestamp)
                
                all_rates.append({
                    'index': idx + 1,
                    'rate': fr_value,
                    'percent': fr_value * 100,
                    'timestamp': fr_time_str
                })
                
                # Verificar si es negativo o cero
                if fr_value <= 0:
                    negative_rates.append({
                        'index': idx + 1,
                        'rate': fr_value,
                        'percent': fr_value * 100,
                        'timestamp': fr_time_str
                    })
                    negative_indices.append(idx + 1)
            
            # Obtener los dos más recientes para compatibilidad con código existente
            fr_1_data = funding_list_sorted[0] if len(funding_list_sorted) > 0 else None
            fr_2_data = funding_list_sorted[1] if len(funding_list_sorted) > 1 else None
            
            fr_1 = float(fr_1_data.get('fundingRate', 0)) if fr_1_data else None
            fr_2 = float(fr_2_data.get('fundingRate', 0)) if fr_2_data else None
            fr_1_timestamp = fr_1_data.get('fundingRateTimestamp', '') if fr_1_data else ''
            fr_2_timestamp = fr_2_data.get('fundingRateTimestamp', '') if fr_2_data else ''
            
            # Convertir timestamps a formato legible
            try:
                fr_1_time_str = datetime.datetime.fromtimestamp(int(fr_1_timestamp) / 1000).strftime('%Y-%m-%d %H:%M:%S') if fr_1_timestamp else ''
                fr_2_time_str = datetime.datetime.fromtimestamp(int(fr_2_timestamp) / 1000).strftime('%Y-%m-%d %H:%M:%S') if fr_2_timestamp else ''
            except:
                fr_1_time_str = str(fr_1_timestamp) if fr_1_timestamp else ''
                fr_2_time_str = str(fr_2_timestamp) if fr_2_timestamp else ''
            
            # Mostrar resumen
            total_checked = len(funding_list_sorted)
            negative_count = len(negative_rates)
            
            print(f"📊 Total de registros verificados: {total_checked}")
            print(f"📊 Funding Rate más reciente: {fr_1:.8f} ({fr_1 * 100:.6f}%)" if fr_1 is not None else "📊 Funding Rate más reciente: N/A")
            if fr_1_time_str:
                print(f"   🕐 Timestamp: {fr_1_time_str}")
            
            # Mostrar funding rates negativos si los hay
            if negative_count > 0:
                print(f"\n❌ FUNDING RATES NEGATIVOS ENCONTRADOS: {negative_count} de {total_checked}")
                for neg_fr in negative_rates[:5]:  # Mostrar máximo 5
                    print(f"   📉 Registro #{neg_fr['index']}: {neg_fr['rate']:.8f} ({neg_fr['percent']:.6f}%) - {neg_fr['timestamp']}")
                if negative_count > 5:
                    print(f"   ... y {negative_count - 5} más")
            
            # ====================================================================
            # 🎯 REGLA DE FILTRADO: TODOS LOS 18 DEBEN SER POSITIVOS
            # ====================================================================
            if negative_count == 0:
                print(f"\n✅ FUNDING RATE APROBADO: Todos los {total_checked} funding rates son POSITIVOS")
                print(f"   → Operación SHORT permitida")
                print(f"{'='*60}\n")
                return {
                    'approved': True,
                    'reason': f'Todos los {total_checked} funding rates son positivos',
                    'funding_rate_1': fr_1,
                    'funding_rate_2': fr_2,
                    'funding_rate_1_timestamp': fr_1_time_str,
                    'funding_rate_2_timestamp': fr_2_time_str,
                    'total_checked': total_checked,
                    'negative_count': 0,
                    'all_rates': all_rates
                }
            else:
                # Construir mensaje con detalles de los negativos
                neg_details = [f"#{fr['index']}: {fr['rate']:.8f} ({fr['percent']:.6f}%)" for fr in negative_rates[:3]]
                if negative_count > 3:
                    neg_details.append(f"... y {negative_count - 3} más")
                
                print(f"\n❌ FUNDING RATE RECHAZADO: Se detectaron {negative_count} funding rate(s) NEGATIVO(S) de {total_checked} verificados")
                print(f"   Funding rates negativos: {', '.join(neg_details)}")
                print(f"   → Operación SHORT NO permitida")
                print(f"{'='*60}\n")
                return {
                    'approved': False,
                    'reason': f'{negative_count} de {total_checked} funding rates son negativos o cero',
                    'funding_rate_1': fr_1,
                    'funding_rate_2': fr_2,
                    'funding_rate_1_timestamp': fr_1_time_str,
                    'funding_rate_2_timestamp': fr_2_time_str,
                    'total_checked': total_checked,
                    'negative_count': negative_count,
                    'all_rates': all_rates
                }
            
        except Exception as e:
            print(f"❌ Error verificando funding rate: {e}")
            import traceback
            traceback.print_exc()
            # En caso de error, PERMITIR operación (no bloquear por error)
            return {
                'approved': True,
                'reason': f'Error verificación (permitido): {str(e)}',
                'funding_rate_1': None,
                'funding_rate_2': None,
                'funding_rate_1_timestamp': None,
                'funding_rate_2_timestamp': None,
                'total_checked': 0,
                'negative_count': 0,
                'all_rates': []
            }
    
    def init_v2_signals_db(self):
        """Initialize database for V2 approved and rejected signals (with bybit_fixed filter)"""
        try:
            conn = sqlite3.connect(self.v2_signals_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            # Tabla para señales APROBADAS
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS approved_signals_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha_hora_cdmx TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    precio_activo REAL NOT NULL,
                    confianza_porcentaje REAL NOT NULL,
                    action TEXT,
                    signal_quality TEXT,
                    price_change_percent REAL,
                    created_at TEXT NOT NULL
                )
            """)
            
            # Tabla para señales RECHAZADAS
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS rejected_signals_v2 (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fecha_hora_cdmx TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    precio_activo REAL NOT NULL,
                    confianza_porcentaje REAL NOT NULL,
                    action TEXT,
                    signal_quality TEXT,
                    price_change_percent REAL,
                    rejection_reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)
            
            # Índices para búsquedas por símbolo y fecha
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_approved_symbol_date 
                ON approved_signals_v2(symbol, fecha_hora_cdmx)
            """)
            
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_rejected_symbol_date 
                ON rejected_signals_v2(symbol, fecha_hora_cdmx)
            """)
            
            conn.commit()
            conn.close()
            print(f"✅ V2 Signals database initialized: {self.v2_signals_db_path}")
            print(f"   📊 Tablas: approved_signals_v2, rejected_signals_v2")
            
        except Exception as e:
            print(f"❌ Error initializing V2 signals database: {e}")
    
    def _get_cdmx_datetime(self) -> str:
        """Obtener fecha y hora actual en zona horaria CDMX (America/Mexico_City)"""
        try:
            cdmx_tz = pytz.timezone('America/Mexico_City')
            cdmx_time = datetime.datetime.now(cdmx_tz)
            return cdmx_time.strftime('%Y-%m-%d %H:%M:%S')
        except Exception as e:
            print(f"⚠️ Error obteniendo hora CDMX: {e}")
            return datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    def _save_approved_signal_v2(self, signal_data: Dict[str, Any], filter_result: Dict[str, Any]) -> bool:
        """
        Guardar señal aprobada en base de datos V2
        
        Args:
            signal_data: Datos de la señal detectada por PanterPamp
            filter_result: Resultado del filtro bybit_fixed
            
        Returns:
            bool: True si se guardó correctamente
        """
        try:
            fecha_hora_cdmx = self._get_cdmx_datetime()
            symbol = signal_data['symbol']
            precio_activo = filter_result.get('current_price', signal_data['price'])
            confianza = filter_result.get('confidence', 0.0)
            action = filter_result.get('action', 'UNKNOWN')
            
            conn = sqlite3.connect(self.v2_signals_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO approved_signals_v2 
                (fecha_hora_cdmx, symbol, precio_activo, confianza_porcentaje, action, 
                 signal_quality, price_change_percent, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fecha_hora_cdmx,
                symbol,
                precio_activo,
                confianza * 100,  # Convertir a porcentaje (0.82 -> 82.0)
                action,
                signal_data.get('quality', 'UNKNOWN'),
                signal_data.get('price_change_percent', 0.0),
                datetime.datetime.now().isoformat()
            ))
            
            conn.commit()
            conn.close()
            
            print(f"✅ Señal aprobada guardada en V2 DB: {symbol} - Confianza: {confianza:.1%}")
            return True
            
        except Exception as e:
            print(f"⚠️ Error guardando señal aprobada V2: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _save_adaptive_risk_analysis(self, symbol: str, risk_result: Dict[str, Any], 
                                     market_data: Dict[str, Any], signal_data: Dict[str, Any]) -> bool:
        """
        Guardar análisis del Filtro Adaptativo de Riesgo en la base de datos
        
        Args:
            symbol: Par de trading
            risk_result: Resultado del análisis de riesgo
            market_data: Datos de mercado del par
            signal_data: Datos de la señal original
        
        Returns:
            bool: True si se guardó correctamente
        """
        try:
            timestamp_cdmx = self._get_cdmx_datetime()
            timestamp_utc = datetime.datetime.now().isoformat()
            
            components = risk_result.get('components', {})
            
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO adaptive_risk_analysis 
                (symbol, timestamp, timestamp_cdmx, approved, total_score, threshold, market_regime,
                 liquidity_score, volatility_score, structure_score, sentiment_score,
                 spread_pct, orderbook_depth, open_interest, volatility,
                 price_change_24h, volume_24h, rsi,
                 reason, full_analysis_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol,
                timestamp_utc,
                timestamp_cdmx,
                1 if risk_result.get('approved', False) else 0,
                risk_result.get('total_score', 0),
                risk_result.get('threshold', 40),
                risk_result.get('market_regime', 'normal'),
                components.get('liquidity', 0),
                components.get('volatility', 0),
                components.get('structure', 0),
                components.get('sentiment', 0),
                market_data.get('spread_pct', 0),
                market_data.get('orderbook_depth', 0),
                market_data.get('open_interest', 0),
                market_data.get('volatility', 0),
                market_data.get('change_24h', 0),
                market_data.get('volume', 0),
                signal_data.get('analysis_details', {}).get('rsi', {}).get('value', 50),
                risk_result.get('reason', ''),
                json.dumps(risk_result, ensure_ascii=False, default=str),
                datetime.datetime.now().isoformat()
            ))
            
            conn.commit()
            conn.close()
            
            status = "✅ Aprobado" if risk_result.get('approved', False) else "❌ Rechazado"
            print(f"🎯 Análisis de Riesgo Adaptativo guardado: {symbol} - {status} (Score: {risk_result.get('total_score', 0):.1f}/100)")
            return True
            
        except Exception as e:
            print(f"⚠️ Error guardando análisis de riesgo adaptativo: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _save_ai_agent_decision(self, symbol: str, decision_result: Dict[str, Any], signal_data: Dict[str, Any]) -> bool:
        """
        Guardar decisión de los agentes IA en la base de datos
        
        Args:
            symbol: Par de trading
            decision_result: Resultado de la decisión de DualAgentDecisionMaker
            signal_data: Datos de la señal original
        
        Returns:
            bool: True si se guardó correctamente
        """
        try:
            timestamp_cdmx = self._get_cdmx_datetime()
            
            funding_result = decision_result.get('funding_agent_result', {})
            context_result = decision_result.get('context_agent_result', {})
            
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO ai_agent_decisions 
                (symbol, timestamp, timestamp_cdmx, final_approved, final_reason, combined_score, priority,
                 funding_agent_approved, funding_risk_level, funding_risk_score,
                 context_agent_approved, context_confidence,
                 signal_pump_score, signal_price_change,
                 recommendations, full_decision_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol,
                decision_result.get('timestamp', datetime.datetime.now().isoformat()),
                timestamp_cdmx,
                1 if decision_result.get('final_approved', False) else 0,
                decision_result.get('final_reason', ''),
                decision_result.get('combined_score', 0),
                decision_result.get('priority', 'UNKNOWN'),
                1 if funding_result.get('approved', False) else 0,
                funding_result.get('risk_level', 'UNKNOWN'),
                funding_result.get('metrics', {}).get('risk_score', 0),
                1 if context_result.get('approved', False) else 0,
                context_result.get('confidence', 0),
                signal_data.get('pump_score', 0),
                signal_data.get('price_change_percent', 0),
                json.dumps(decision_result.get('recommendations', []), ensure_ascii=False),
                json.dumps(decision_result, ensure_ascii=False, default=str),
                datetime.datetime.now().isoformat()
            ))
            
            conn.commit()
            conn.close()
            
            status = "✅ Aprobada" if decision_result.get('final_approved', False) else "❌ Rechazada"
            print(f"🤖 Decisión de Agentes IA guardada: {symbol} - {status}")
            return True
            
        except Exception as e:
            print(f"⚠️ Error guardando decisión de agentes IA: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _save_fully_approved_signal(self, symbol: str, signal_data: Dict[str, Any], 
                                    filter_result: Dict[str, Any], funding_rate_check: Dict[str, Any],
                                    ai_decision: Dict[str, Any], risk_result: Dict[str, Any],
                                    ml_result: Dict[str, Any], trade_result: Dict[str, Any] = None) -> bool:
        """
        Guardar señal que pasó TODOS los filtros en base de datos
        
        Args:
            symbol: Par de trading
            signal_data: Datos de la señal original
            filter_result: Resultado del filtro BybitFixed
            funding_rate_check: Resultado del filtro de Funding Rate
            ai_decision: Decisión de los Agentes IA
            risk_result: Resultado del filtro de Riesgo Adaptativo
            ml_result: Resultado del filtro ML
            trade_result: Resultado de la ejecución del trade (None si no se ejecutó)
            
        Returns:
            bool: True si se guardó correctamente
        """
        try:
            timestamp_cdmx = self._get_cdmx_datetime()
            timestamp_utc = datetime.datetime.now().isoformat()
            
            # Determinar estado de ejecución
            trade_executed = 0
            execution_status = "NOT_EXECUTED"
            rejection_reason = None
            order_id = None
            actual_entry_price = None
            
            if trade_result:
                if trade_result.get('success'):
                    trade_executed = 1
                    execution_status = "EXECUTED"
                    order_id = trade_result.get('order_id')
                    actual_entry_price = trade_result.get('actual_entry_price', signal_data['price'])
                else:
                    execution_status = "EXECUTION_FAILED"
                    rejection_reason = trade_result.get('error', 'Unknown error')
            else:
                rejection_reason = "Balance insuficiente o modo solo detección"
            
            # Preparar JSON con análisis completo
            full_analysis = {
                'bybit_fixed': filter_result,
                'funding_rate': funding_rate_check,
                'ai_agents': ai_decision,
                'risk_filter': risk_result,
                'ml_filter': ml_result,
                'signal_data': signal_data
            }
            
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO fully_approved_signals 
                (symbol, timestamp, timestamp_cdmx, price, price_change_percent, volume, 
                 pump_score, signal_quality, bybit_fixed_confidence, bybit_fixed_action,
                 funding_rate_approved, funding_rate_1, ai_agents_approved, ai_combined_score,
                 ai_priority, risk_filter_score, risk_regime, ml_filter_probability,
                 trade_executed, execution_status, rejection_reason, order_id, actual_entry_price,
                 spread_pct, orderbook_depth, volatility, full_analysis_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                symbol,
                timestamp_utc,
                timestamp_cdmx,
                signal_data['price'],
                signal_data.get('price_change_percent', 0),
                signal_data.get('volume', 0),
                signal_data.get('pump_score', 0),
                signal_data.get('quality', 'UNKNOWN'),
                filter_result.get('confidence', 0),
                filter_result.get('action', 'UNKNOWN'),
                1 if funding_rate_check.get('approved') else 0,
                funding_rate_check.get('funding_rate_1'),
                1 if ai_decision.get('final_approved') else 0,
                ai_decision.get('combined_score', 0),
                ai_decision.get('priority', 'MEDIUM'),
                risk_result.get('total_score', 0),
                risk_result.get('market_regime', 'normal'),
                ml_result.get('probability', 0),  # Corregido: el filtro ML retorna 'probability', no 'success_probability'
                trade_executed,
                execution_status,
                rejection_reason,
                order_id,
                actual_entry_price,
                risk_result.get('market_metrics', {}).get('spread_pct', 0),
                risk_result.get('market_metrics', {}).get('orderbook_depth', 0),
                risk_result.get('market_metrics', {}).get('volatility', 0),
                json.dumps(full_analysis),
                timestamp_utc
            ))
            
            conn.commit()
            conn.close()
            
            print(f"💾 Señal completamente aprobada guardada en DB: {symbol}")
            print(f"   ✅ Todos los filtros pasados")
            print(f"   📊 Estado: {execution_status}")
            if rejection_reason:
                print(f"   ⚠️ Razón de no ejecución: {rejection_reason}")
            
            # 🔊 Reproducir sonido de notificación
            play_notification_sound()
            
            return True
            
        except Exception as e:
            print(f"⚠️ Error guardando señal completamente aprobada: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _save_rejected_signal_v2(self, signal_data: Dict[str, Any], filter_result: Dict[str, Any]) -> bool:
        """
        Guardar señal rechazada en base de datos V2
        
        Args:
            signal_data: Datos de la señal detectada por PanterPamp
            filter_result: Resultado del filtro bybit_fixed
            
        Returns:
            bool: True si se guardó correctamente
        """
        try:
            fecha_hora_cdmx = self._get_cdmx_datetime()
            symbol = signal_data['symbol']
            precio_activo = filter_result.get('current_price', signal_data['price'])
            confianza = filter_result.get('confidence', 0.0)
            action = filter_result.get('action', 'UNKNOWN')
            rejection_reason = filter_result.get('reason', 'Unknown reason')
            
            conn = sqlite3.connect(self.v2_signals_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO rejected_signals_v2 
                (fecha_hora_cdmx, symbol, precio_activo, confianza_porcentaje, action, 
                 signal_quality, price_change_percent, rejection_reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                fecha_hora_cdmx,
                symbol,
                precio_activo,
                confianza * 100,  # Convertir a porcentaje (0.82 -> 82.0)
                action,
                signal_data.get('quality', 'UNKNOWN'),
                signal_data.get('price_change_percent', 0.0),
                rejection_reason,
                datetime.datetime.now().isoformat()
            ))
            
            conn.commit()
            conn.close()
            
            print(f"📝 Señal rechazada guardada en V2 DB: {symbol} - {action} {confianza:.1%}")
            return True
            
        except Exception as e:
            print(f"⚠️ Error guardando señal rechazada V2: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def detect_short_signals(self, market_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Detect SHORT signals using REAL Bybit Futures data - PANTERPAMP LOGIC"""
        try:
            detected_signals = []
            
            # ====================================================================
            # 📊 MOSTRAR TOTAL DE PARES USDT DISPONIBLES
            # ====================================================================
            total_pairs = len(market_data)
            print(f"\n{'='*60}")
            print(f"📊 TOTAL PARES USDT DISPONIBLES: {total_pairs}")
            print(f"{'='*60}")
            
            # ====================================================================
            # 🔍 LIMITAR BÚSQUEDA DE PUMPS - PRE-FILTRADO
            # ====================================================================
            filtered_market_data = {}
            
            # 1. Filtrar por lista específica si está habilitado
            if self.config.get("allowed_symbols_only", False) and self.config.get("allowed_symbols"):
                allowed_symbols = set(self.config["allowed_symbols"])
                for symbol, ticker_data in market_data.items():
                    if symbol in allowed_symbols:
                        filtered_market_data[symbol] = ticker_data
                print(f"🔍 Filtro: Solo símbolos permitidos ({len(filtered_market_data)}/{len(market_data)})")
            else:
                filtered_market_data = market_data.copy()
            
            # 2. Filtrar por mínimo cambio de precio (pre-filtro rápido)
            if self.config.get("min_price_change_for_scan", 0) > 0:
                min_change = self.config["min_price_change_for_scan"]
                temp_data = {}
                for symbol, ticker_data in filtered_market_data.items():
                    if ticker_data.get("change_24h", 0) >= min_change:
                        temp_data[symbol] = ticker_data
                filtered_market_data = temp_data
                print(f"🔍 Filtro: Precio >= {min_change}% ({len(filtered_market_data)} símbolos)")
            
            # 3. Ordenar por volumen si está habilitado
            if self.config.get("analyze_top_by_volume", True):
                # Ordenar por volumen descendente
                sorted_data = sorted(
                    filtered_market_data.items(),
                    key=lambda x: x[1].get("volume", 0),
                    reverse=True
                )
                filtered_market_data = dict(sorted_data)
                print(f"🔍 Ordenado por volumen (mayor a menor)")
            
            # 4. Limitar cantidad de símbolos a analizar
            max_symbols = self.config.get("max_symbols_to_analyze")
            if max_symbols and max_symbols > 0:
                limited_data = dict(list(filtered_market_data.items())[:max_symbols])
                print(f"🔍 Limitado a {max_symbols} símbolos (de {len(filtered_market_data)} disponibles)")
                filtered_market_data = limited_data
            
            print(f"🔍 Starting REAL PUMP analysis for {len(filtered_market_data)} futures pairs (filtrados)")
            print(f"   📊 Total disponibles: {len(market_data)}")
            
            # ====================================================================
            # 🔍 ANÁLISIS DETALLADO DE PUMPS
            # ====================================================================
            for symbol, ticker_data in filtered_market_data.items():
                try:
                    # Skip excluded symbols
                    if symbol in self.config["excluded_symbols"]:
                        continue
                
                    # Get REAL price change and volume from Bybit
                    price_change = ticker_data["change_24h"]
                    volume = ticker_data["volume"]
                    current_price = ticker_data["price"]
                    
                    print(f"📊 Analyzing {symbol}: Price={price_change:.2f}% Volume={volume:.0f}")
                    
                    # REAL PANTERPAMP CONDITIONS - Based on panterPump.py (REVERSIÓN STRATEGY)
                    is_potential_pump = (
                        price_change >= self.config["threshold_potential"] and  # >= 2.0% (like panterPump.py)
                        volume > self.config["liquidity_threshold"] and           # >= 100000
                        volume > 200000  # Additional volume requirement
                    )
                    
                    # Initialize validation_status for all cases
                    validation_status = {}
                    conditions_met = False
                    pump_score = 0
                    
                    if is_potential_pump:
                        print(f"🚀 Potential pump detected for {symbol}: +{price_change:.2f}% volume:{volume:.0f}")
                        
                        # Create enriched market data for advanced analysis
                        enriched_data = {
                            "symbol": symbol,
                            "priceChangePercent": price_change,
                            "volume": volume,
                            "lastPrice": current_price,
                            "change_24h": price_change,
                            "price": current_price
                        }
                        
                        # Get advanced REAL analysis
                        pump_score, score_components = self.calculate_advanced_pump_score(symbol, ticker_data)
                        
                        # Only proceed if meets ALL 3 conditions like panterPump.py
                        validation_status = score_components.get("validation", {})
                        conditions_met = validation_status.get("conditions_met", False)
                        
                        # 6️⃣ VERIFICAR COOLDOWN ANTES DE PROCESAR SEÑAL
                        if self._check_cooldown(symbol):
                            print(f"⏰ {symbol} en cooldown - SKIP (cooldown: {self.config['pair_cooldown_hours']}h)")
                            continue
                        
                        if conditions_met and pump_score >= self.config["score_threshold"]:
                            print(f"✅ PUMP SIGNAL CONFIRMED for {symbol}: Score={pump_score}")
                        
                        # Determine signal quality
                        if price_change > self.config["threshold_confirmed"]:
                            signal_quality = "CONFIRMED_PUMP"
                        else:
                            signal_quality = "POTENTIAL_PUMP"
                        
                        signal_data = {
                            "symbol": symbol,
                            "signal_type": "SHORT_PUMP",
                            "strategy": self.strategy,
                            "price": current_price,
                            "price_change_percent": price_change,
                            "volume": volume,
                            "quality": signal_quality,
                            "pump_score": pump_score,
                            "timestamp": datetime.datetime.now().isoformat(),
                            "terminal": self.name,
                                "config": self.config.copy(),
                                "analysis_details": {
                                    "rsi": score_components.get("rsi", {}),
                                    "price_change": score_components.get("price_change", {}),
                                    "volume": score_components.get("volume", {}),
                                    "order_book": score_components.get("order_book", {}),
                                    "validation": validation_status
                                }
                        }
                        
                        detected_signals.append(signal_data)
                        
                        # Save to local database
                        self.save_detected_signal(signal_data)
                    else:
                        failed_conditions = validation_status.get("failed_conditions", {})
                        print(f"❌ PUMP signal rejected for {symbol}: Pump score={pump_score} (conditions_met={conditions_met})")
                        print(f"   Failed conditions: {failed_conditions}")
                    
                except Exception as e:
                    print(f"⚠️ Error analyzing {symbol}: {e}")
                    continue
            
            if detected_signals:
                best_signal = max(detected_signals, key=lambda x: x["pump_score"])
                print(f"🎯 BEST PUMP SIGNAL: {best_signal['symbol']} Score: {best_signal['pump_score']}")
            else:
                print(f"📋 No valid pump signals found (analyzed {len(market_data)} pairs)")
            
            return detected_signals if detected_signals else None
            
        except Exception as e:
            print(f"❌ Error in REAL pump signal detection: {e}")
            return None
    
    def get_futures_order_book(self, symbol):
        """Get order book depth for REAL pump analysis"""
        for _ in range(MAX_RETRIES):
            try:
                order_book = self.client.get_orderbook(
                    category="linear",
                    symbol=symbol,
                    limit=50
                )
                
                asks = order_book['result']['a']
                bids = order_book['result']['b']
                
                # Calculate BUY liquidity (for pump analysis)
                total_buy_liquidity = sum([float(order[0]) * float(order[1]) for order in bids])
                
                return {
                    "buy_liquidity": total_buy_liquidity,
                    "sell_liquidity": 0,
                    "order_book": order_book['result']
                }
            except Exception as e:
                print(f"⚠️ Error getting order book for {symbol}: {e}")
                time.sleep(RETRY_DELAY)
        return None

    def get_klines(self, symbol, limit=30):
        """Get klines data for technical analysis - REAL DATA"""
        for _ in range(MAX_RETRIES):
            try:
                klines = self.client.get_kline(
                    category="linear",
                    symbol=symbol,
                    interval=MAIN_TIMEFRAME,
                    limit=limit
                )
                
                if 'result' in klines and 'list' in klines['result']:
                    return klines['result']['list']
                return None
            except Exception as e:
                print(f"⚠️ Error getting klines for {symbol}: {e}")
                time.sleep(RETRY_DELAY)
        return None

    def calculate_rsi(self, klines_data, period=14):
        """Calculate RSI using REAL klines data"""
        try:
            if not klines_data or len(klines_data) < period + 5:
                return 50
            
            # Extract close prices
            close_prices = [float(candle[4]) for candle in klines_data]
            close_prices.reverse()
            
            # Calculate price changes
            price_changes = [close_prices[i+1] - close_prices[i] for i in range(len(close_prices)-1)]
            
            # Separate gains and losses
            gains = [max(0, change) for change in price_changes]
            losses = [max(0, -change) for change in price_changes]
            
            # Calculate averages
            avg_gain = sum(gains[:period]) / period
            avg_loss = sum(losses[:period]) / period
            
            if avg_loss == 0:
                return 100
            
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
            
            return rsi
        except Exception as e:
            print(f"⚠️ Error calculating RSI: {e}")
            return 50

    def calculate_advanced_pump_score(self, symbol, ticker_data):
        """Calculate ADVANCED pump score using REAL panterPump.py logic"""
        try:
            # Get real klines data
            klines_data = self.get_klines(symbol, 30)
            if not klines_data:
                return 0, {}
            
            # Calculate RSI
            rsi_value = self.calculate_rsi(klines_data)
            
            # Check Three White Soldiers pattern - OBLIGATORIO PARA PANTERPAMP
            pattern_detected = self._detect_three_white_soldiers(klines_data)
            print(f"🎯 {symbol} - Three White Soldiers Pattern: {'✅ DETECTED' if pattern_detected else '❌ NOT DETECTED'}")
            
            # Get order book data
            order_book = self.get_futures_order_book(symbol)
            
            # REAL pump analysis based on panterPump.py
            score_components = {}
            total_score = 0
            
            # 1. RSI Analysis (max 20 points)
            if rsi_value >= 80:
                rsi_score = 20
                score_components["rsi"] = {"value": rsi_value, "score": rsi_score, "status": "EXTREME"}
            elif rsi_value >= 70:
                rsi_score = 15
                score_components["rsi"] = {"value": rsi_value, "score": rsi_score, "status": "HIGH"}
            elif rsi_value >= 60:
                rsi_score = 10
                score_components["rsi"] = {"value": rsi_value, "score": rsi_score, "status": "POTENTIAL"}
            else:
                rsi_score = 0
                score_components["rsi"] = {"value": rsi_value, "score": rsi_score, "status": "LOW"}
            
            total_score += rsi_score
            
            # 2. Price Change Analysis (max 25 points) - PANTERPAMP.PY LOGIC
            price_change = ticker_data["change_24h"]
            if price_change >= 6.0:
                price_score = 25
                score_components["price_change"] = {"value": price_change, "score": price_score, "status": "EXTREME_PUMP"}
            elif price_change >= 4.0:
                price_score = 20
                score_components["price_change"] = {"value": price_change, "score": price_score, "status": "STRONG_PUMP"}
            elif price_change >= 2.0:
                price_score = 15
                score_components["price_change"] = {"value": price_change, "score": price_score, "status": "MODERATE_PUMP"}
            elif price_change >= 1.5:
                price_score = 10
                score_components["price_change"] = {"value": price_change, "score": price_score, "status": "WEAK_PUMP"}
            else:
                price_score = 0
                score_components["price_change"] = {"value": price_change, "score": price_score, "status": "NO_PUMP"}
            
            total_score += price_score
            
            # 3. Volume Analysis (max 20 points) - REAL BYBIT VOLUME
            volume = ticker_data["volume"]
            if volume >= 5000000:
                volume_score = 20
                score_components["volume"] = {"value": volume, "score": volume_score, "status": "HUGE"}
            elif volume >= 2000000:
                volume_score = 15
                score_components["volume"] = {"value": volume, "score": volume_score, "status": "HIGH"}
            elif volume >= 1000000:
                volume_score = 10
                score_components["volume"] = {"value": volume, "score": volume_score, "status": "MEDIUM"}
            elif volume >= 500000:
                volume_score = 5
                score_components["volume"] = {"value": volume, "score": volume_score, "status": "LOW"}
            else:
                volume_score = 0
                score_components["volume"] = {"value": volume, "score": volume_score, "status": "VERY_LOW"}
            
            total_score += volume_score
            
            # 4. Order Book Analysis (max 15 points) - REAL BYBIT ORDERBOOK
            if order_book and order_book["buy_liquidity"] > 100000:
                liquidity_score = min(order_book["buy_liquidity"] / 10000, 15)
                score_components["order_book"] = {"buy_liquidity": order_book["buy_liquidity"], "score": liquidity_score, "status": "STRONG"}
            else:
                liquidity_score = 0
                score_components["order_book"] = {"buy_liquidity": 0, "score": 0, "status": "WEAK"}
            
            total_score += liquidity_score
            
            # 5. Timeframe Alignment (max 20 points) - Based on PANTERPAMP.PY
            timeframe_score = 20  # Assume aligned for pumps
            score_components["timeframe_alignment"] = {"aligned": True, "score": timeframe_score, "status": "ALIGNED"}
            total_score += timeframe_score
            
            # FINAL VALIDATION - Must meet ALL 4 CONDITIONS like panterPump.py:
            # 1. Price change >= 2.0% (THRESHOLD_POTENTIAL from panterPump.py)
            # 2. Volume >= 100000 (LIQUIDITY_THRESHOLD from panterPump.py)
            # 3. RSI >= 65 (RSI_POTENTIAL from panterPump.py)
            # 4. Three White Soldiers Pattern detected
            
            final_validated_score = total_score
            
            if (price_change >= 2.0 and volume >= 100000 and rsi_value >= 65 and pattern_detected):
                final_validated_score = total_score  # Keep score if conditions met
                score_components["validation"] = {"conditions_met": True, "final_score": final_validated_score}
            else:
                final_validated_score = 0  # Invalid if any condition fails
                score_components["validation"] = {
                    "conditions_met": False, 
                    "final_score": 0,
                    "failed_conditions": {
                        "price_check": price_change >= 2.0,
                        "volume_check": volume >= 100000,
                        "rsi_check": rsi_value >= 65,
                        "pattern_check": pattern_detected,
                        "price_change": price_change,
                        "volume": volume,
                        "rsi": rsi_value,
                        "three_white_soldiers": pattern_detected
                    }
                }
            
            return min(final_validated_score, 100), score_components
            
        except Exception as e:
            print(f"⚠️ Error calculating advanced pump score: {e}")
            return 0, {}

    def _detect_three_white_soldiers(self, klines):
        """Detect Three White Soldiers pattern - COPIADO DE master_trading_bot.py"""
        try:
            if len(klines) < 3:
                return False
            
            # Check last 3 candles
            candles = klines[:3]
            
            # All candles should be green (close > open)
            for candle in candles:
                open_price = float(candle[1])
                close_price = float(candle[4])
                if close_price <= open_price:
                    return False
            
            # Check if each candle closes higher than the previous
            for i in range(1, len(candles)):
                prev_close = float(candles[i][4])
                curr_close = float(candles[i-1][4])
                if curr_close <= prev_close:
                    return False
            
            return True
            
        except Exception as e:
            return False
    
    def calculate_pump_score(self, market_data: Dict[str, Any]) -> float:
        """Calculate pump score using ADVANCED REAL analysis"""
        try:
            # Extract symbol from market_data
            symbol = market_data.get('symbol', 'UNKNOWN')
            
            # Extract data from market_data
            change_24h = market_data.get('priceChangePercent', 0)
            volume = market_data.get('volume', 0)
            price = market_data.get('lastPrice', 0)
            
            # Create ticker data for advanced analysis
            ticker_data = {
                "change_24h": float(change_24h),
                "volume": float(volume),
                "price": float(price)
            }
            
            # Calculate advanced pump score
            score, score_components = self.calculate_advanced_pump_score(symbol, ticker_data)
            
            return score
            
        except Exception as e:
            print(f"⚠️ Error in pump score calculation: {e}")
            return 0.0

    def detect_pump_signals(self, market_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Detect pump signals using REAL Bybit Futures data - PANTERPAMP LOGIC"""
        try:
            signals = self.detect_short_signals(market_data)
            if signals:
                return max(signals, key=lambda x: x["pump_score"])
            return None
            
        except Exception as e:
            print(f"❌ Error in pump signal detection: {e}")
            return None
    
    def save_detected_signal(self, signal_data: Dict[str, Any]):
        """Save detected signal to local database"""
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT INTO detected_signals 
                (symbol, signal_time, price, change_percentage, volume, rsi, signal_quality, pump_score)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                signal_data["symbol"],
                signal_data["timestamp"],
                signal_data["price"],
                signal_data["price_change_percent"],
                signal_data["volume"],
                signal_data.get("rsi", 0),
                signal_data["quality"],
                signal_data.get("pump_score", 0)
            ))
            
            conn.commit()
            conn.close()
            
            print(f"📊 SHORT signal saved for {signal_data['symbol']} ({signal_data['quality']}) - Score: { signal_data.get('pump_score', 0):.1f}")
            
        except Exception as e:
            print(f"⚠️ Error saving signal: {e}")
    
    def _mark_signal_sent_to_executor(self, symbol: str, timestamp: str):
        """Mark signal as sent to executor in database"""
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                UPDATE detected_signals 
                SET sent_to_executor = 1 
                WHERE symbol = ? AND signal_time = ?
            """, (symbol, timestamp))
            
            conn.commit()
            conn.close()
            
            print(f"✅ Signal marked as sent to executor: {symbol}")
            
        except Exception as e:
            print(f"⚠️ Error marking signal as sent: {e}")
    
    def _record_active_position(self, symbol: str, order_id: Optional[str] = None, entry_price: Optional[float] = None, 
                               funding_rate_1: Optional[float] = None, funding_rate_2: Optional[float] = None,
                               funding_rate_1_timestamp: Optional[str] = None, funding_rate_2_timestamp: Optional[str] = None):
        """
        Record a position opened by the terminal to avoid counting manual trades
        
        Args:
            symbol: Par de trading
            order_id: ID de la orden
            entry_price: Precio de entrada
            funding_rate_1: Funding rate más reciente
            funding_rate_2: Funding rate anterior
            funding_rate_1_timestamp: Timestamp del funding rate 1
            funding_rate_2_timestamp: Timestamp del funding rate 2
        """
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT id FROM active_positions 
                WHERE symbol = ? AND status = 'OPEN'
            """, (symbol,))
            
            if cursor.fetchone():
                conn.close()
                print(f"ℹ️ Active position already tracked for {symbol}, skipping new record")
                return
            
            # Obtener ambos horarios
            opened_at_utc = datetime.datetime.now().isoformat()
            opened_at_cdmx = self._get_cdmx_datetime()
            
            cursor.execute("""
                INSERT INTO active_positions 
                (symbol, strategy, order_id, entry_price, opened_at, opened_at_cdmx, status, 
                 funding_rate_1, funding_rate_2, funding_rate_1_timestamp, funding_rate_2_timestamp)
                VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?, ?)
            """, (
                symbol,
                self.strategy,
                order_id,
                entry_price,
                opened_at_utc,
                opened_at_cdmx,
                funding_rate_1,
                funding_rate_2,
                funding_rate_1_timestamp,
                funding_rate_2_timestamp
            ))
            
            conn.commit()
            conn.close()
            
            print(f"🗂️ Active position recorded for {symbol} (order_id={order_id or 'N/A'})")
            if funding_rate_1 is not None:
                print(f"   💰 Funding Rate 1: {funding_rate_1:.8f} ({funding_rate_1 * 100:.6f}%)")
                print(f"   💰 Funding Rate 2: {funding_rate_2:.8f} ({funding_rate_2 * 100:.6f}%)")
            
        except Exception as e:
            print(f"⚠️ Error recording active position for {symbol}: {e}")
    
    def _sync_active_positions(self, exchange_open_symbols: set) -> set:
        """Sync tracked active positions with real exchange data"""
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT id, symbol FROM active_positions WHERE status = 'OPEN'
            """)
            tracked_rows = cursor.fetchall()
            
            to_close = []
            for row_id, symbol in tracked_rows:
                if symbol not in exchange_open_symbols:
                    to_close.append((row_id, symbol))
            
            if to_close:
                # Obtener precio de salida desde Bybit para cada posición cerrada
                for row_id, symbol in to_close:
                    # Obtener precio actual como exit_price
                    try:
                        ticker = self.client.get_tickers(category="linear", symbol=symbol)
                        # Obtener ambos horarios
                        closed_at_utc = datetime.datetime.now().isoformat()
                        closed_at_cdmx = self._get_cdmx_datetime()
                        
                        if ticker.get('retCode') == 0 and ticker['result']['list']:
                            exit_price = float(ticker['result']['list'][0]['lastPrice'])
                            cursor.execute("""
                                UPDATE active_positions 
                                SET status = 'CLOSED', closed_at = ?, closed_at_cdmx = ?, exit_price = ?
                                WHERE id = ?
                            """, (closed_at_utc, closed_at_cdmx, exit_price, row_id))
                        else:
                            cursor.execute("""
                                UPDATE active_positions 
                                SET status = 'CLOSED', closed_at = ?, closed_at_cdmx = ?
                                WHERE id = ?
                            """, (closed_at_utc, closed_at_cdmx, row_id))
                    except Exception as e:
                        print(f"⚠️ Error getting exit price for {symbol}: {e}")
                        closed_at_utc = datetime.datetime.now().isoformat()
                        closed_at_cdmx = self._get_cdmx_datetime()
                        cursor.execute("""
                            UPDATE active_positions 
                            SET status = 'CLOSED', closed_at = ?, closed_at_cdmx = ?
                            WHERE id = ?
                        """, (closed_at_utc, closed_at_cdmx, row_id))
                
                # 🔥 NUEVO: Guardar tiempo de último cierre para cooldown
                self.save_last_position_closed_time()
                
                conn.commit()
                print(f"🧹 Synced {len(to_close)} tracked positions that are closed on exchange")
                print(f"⏰ Cooldown de cierre activado - Esperando {self.config.get('position_close_cooldown_seconds', 60)}s antes de nueva operación")
            
            cursor.execute("""
                SELECT symbol FROM active_positions WHERE status = 'OPEN'
            """)
            tracked_symbols = {row[0] for row in cursor.fetchall()}
            
            conn.close()
            return tracked_symbols
            
        except Exception as e:
            print(f"⚠️ Error syncing active positions: {e}")
            return set()
    
    def _check_open_positions(self) -> bool:
        """Check if we already have the maximum number of open positions - REAL BYBIT POSITIONS"""
        try:
            # Get REAL positions from Bybit API
            positions = self.client.get_positions(
                category="linear",
                settleCoin="USDT"
            )
            
            if positions['retCode'] != 0:
                print(f"⚠️ Error getting positions from Bybit: {positions}")
                return False  # BLOCK trade if error getting positions - SAFETY FIRST
            
            exchange_open_symbols = set()
            for position in positions['result']['list']:
                size = float(position['size'])
                if size > 0:
                    exchange_open_symbols.add(position['symbol'])
            
            tracked_symbols = self._sync_active_positions(exchange_open_symbols)
            tracked_open_count = len(tracked_symbols)
            max_positions = self.config["max_open_positions"]
            
            print(f"🔍 GLOBAL POSITION CHECK (exchange): {len(exchange_open_symbols)} positions detected")
            if exchange_open_symbols:
                print(f"   📋 Exchange symbols: {', '.join(sorted(exchange_open_symbols))}")
            
            print(f"🗂️ TERMINAL-TRACKED POSITIONS: {tracked_open_count}/{max_positions}")
            if tracked_symbols:
                print(f"   📋 Tracked symbols: {', '.join(sorted(tracked_symbols))}")
            
            manual_symbols = sorted(exchange_open_symbols - tracked_symbols)
            if manual_symbols:
                print(f"🤝 Ignoring manual/external positions: {', '.join(manual_symbols)}")
            
            if tracked_open_count >= max_positions:
                print(f"🚫 MAX TRACKED POSITIONS REACHED: {tracked_open_count}/{max_positions}")
                print(f"   ⚠️ BLOCKING NEW TRADE - Terminal already managing maximum signals!")
                return False
            
            print(f"✅ POSITIONS OK: {tracked_open_count}/{max_positions} tracked by terminal")
            return True
                
        except Exception as e:
            print(f"⚠️ Error checking REAL open positions: {e}")
            return False  # BLOCK trade if error checking positions - SAFETY FIRST
    
    def _check_active_users_for_panterpamp(self) -> bool:
        """Check if any users have PanterPamp trading enabled - SIEMPRE TRUE en modo independiente"""
        # En modo independiente, no verificamos usuarios (solo detección de señales)
        return True
    
    def _check_and_reserve_position(self, symbol: str) -> bool:
        """
        Verificar y reservar posición de forma COMPLETAMENTE ATÓMICA
        CRÍTICO: Usa transacción de BD para garantizar que solo 1 posición se puede abrir
        Previene condiciones de carrera al verificar y registrar en la misma transacción
        
        Returns:
            True si se puede abrir posición, False si ya hay máximo alcanzado
        """
        try:
            max_positions = self.config["max_open_positions"]
            
            # ========================================================================
            # PASO 1: Sincronizar con Bybit ANTES de la transacción (no modifica BD)
            # ========================================================================
            positions = self.client.get_positions(
                category="linear",
                settleCoin="USDT"
            )
            
            if positions['retCode'] != 0:
                print(f"⚠️ Error verificando posiciones en Bybit: {positions}")
                print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO - Error al verificar posiciones")
                return False  # Bloquear si hay error
            
            exchange_open_symbols = set()
            for position in positions['result']['list']:
                size = float(position['size'])
                if size > 0:
                    exchange_open_symbols.add(position['symbol'])
            
            # ========================================================================
            # PASO 2: Verificación ATÓMICA usando transacción de BD
            # ========================================================================
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False, timeout=10.0)
            cursor = conn.cursor()
            
            try:
                # Iniciar transacción EXCLUSIVA para evitar condiciones de carrera
                cursor.execute("BEGIN EXCLUSIVE")
                
                # Verificar posiciones abiertas en BD local (ATÓMICO dentro de transacción)
                cursor.execute("""
                    SELECT COUNT(*) FROM active_positions WHERE status = 'OPEN'
                """)
                current_count = cursor.fetchone()[0]
                
                # Verificación CRÍTICA: ¿Hay espacio para otra posición?
                if current_count >= max_positions:
                    conn.rollback()
                    conn.close()
                    print(f"🚫 MAX POSITIONS REACHED en BD local: {current_count}/{max_positions}")
                    print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO nueva operación - Límite máximo alcanzado")
                    return False
                
                # Verificar que este símbolo específico no esté ya abierto
                cursor.execute("""
                    SELECT id FROM active_positions 
                    WHERE symbol = ? AND status = 'OPEN'
                """, (symbol,))
                
                if cursor.fetchone():
                    conn.rollback()
                    conn.close()
                    print(f"🚫 {symbol} ya tiene una posición abierta en BD local")
                    print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO - Este símbolo ya está en operación")
                    return False
                
                # Sincronizar con posiciones de Bybit (dentro de la transacción)
                # Solo actualizar posiciones cerradas, no afecta el conteo de abiertas
                cursor.execute("""
                    SELECT id, symbol FROM active_positions WHERE status = 'OPEN'
                """)
                tracked_rows = cursor.fetchall()
                
                for row_id, tracked_symbol in tracked_rows:
                    if tracked_symbol not in exchange_open_symbols:
                        # Esta posición está cerrada en Bybit, marcarla como cerrada
                        closed_at_utc = datetime.datetime.now().isoformat()
                        closed_at_cdmx = self._get_cdmx_datetime()
                        try:
                            ticker = self.client.get_tickers(category="linear", symbol=tracked_symbol)
                            if ticker.get('retCode') == 0 and ticker['result']['list']:
                                exit_price = float(ticker['result']['list'][0]['lastPrice'])
                                cursor.execute("""
                                    UPDATE active_positions 
                                    SET status = 'CLOSED', closed_at = ?, closed_at_cdmx = ?, exit_price = ?
                                    WHERE id = ?
                                """, (closed_at_utc, closed_at_cdmx, exit_price, row_id))
                            else:
                                cursor.execute("""
                                    UPDATE active_positions 
                                    SET status = 'CLOSED', closed_at = ?, closed_at_cdmx = ?
                                    WHERE id = ?
                                """, (closed_at_utc, closed_at_cdmx, row_id))
                        except Exception as sync_e:
                            closed_at_utc = datetime.datetime.now().isoformat()
                            closed_at_cdmx = self._get_cdmx_datetime()
                            cursor.execute("""
                                UPDATE active_positions 
                                SET status = 'CLOSED', closed_at = ?, closed_at_cdmx = ?
                                WHERE id = ?
                            """, (closed_at_utc, closed_at_cdmx, row_id))
                
                # Recontar después de sincronización
                cursor.execute("""
                    SELECT COUNT(*) FROM active_positions WHERE status = 'OPEN'
                """)
                tracked_count = cursor.fetchone()[0]
                
                # Verificación FINAL: ¿Todavía hay espacio después de sincronizar?
                if tracked_count >= max_positions:
                    conn.rollback()
                    conn.close()
                    print(f"🚫 MAX POSITIONS REACHED después de sincronización: {tracked_count}/{max_positions}")
                    print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO nueva operación - Límite máximo alcanzado")
                    return False
                
                # Si llegamos aquí, está OK para abrir posición
                # COMMIT de la transacción
                conn.commit()
                conn.close()
                
                print(f"✅ Verificación de posición OK: {tracked_count}/{max_positions} (puede abrir {symbol})")
                print(f"   🔒 FILTRO DE SEGURIDAD: Verificado ATÓMICAMENTE - Max: {max_positions}, Actual: {tracked_count}")
                return True
                
            except sqlite3.OperationalError as e:
                # Error de bloqueo de BD - otra operación está en progreso
                conn.rollback()
                conn.close()
                print(f"⚠️ BD bloqueada por otra operación: {e}")
                print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO - BD ocupada, esperar siguiente ciclo")
                return False
            except Exception as inner_e:
                conn.rollback()
                conn.close()
                print(f"⚠️ Error en transacción de verificación: {inner_e}")
                print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO por error en transacción")
                import traceback
                traceback.print_exc()
                return False
            
        except Exception as e:
            print(f"⚠️ Error en verificación atómica de posición: {e}")
            print(f"   🔒 FILTRO DE SEGURIDAD: BLOQUEANDO trade por error en verificación")
            import traceback
            traceback.print_exc()
            return False
    
    def send_signal_to_executor(self, signal_data: Dict[str, Any]) -> bool:
        """Send SHORT signal to copy trading service (REVERSIÓN strategy from pump detection)"""
        # Usar lock para evitar ejecuciones simultáneas
        with self.execution_lock:
            try:
                symbol = signal_data['symbol']
                print(f"📡 Processing {TRADING_MODE} signal: {symbol}")
                print(f"   ⚡ Quality: {signal_data['quality']}")
                print(f"   📈 Price change: {signal_data['price_change_percent']:.2f}% (PUMP)")
                print(f"   🔢 Price: ${signal_data['price']}")
                print(f"   🎯 Pump Score: {signal_data.get('pump_score', 0):.1f}")
                
                # ====================================================================
                # 🔒 VERIFICACIÓN TEMPRANA: Posiciones ANTES del filtro (más eficiente)
                # ====================================================================
                if not self._check_and_reserve_position(symbol):
                    print(f"🚫 SKIP: No se puede abrir posición para {symbol} (máximo alcanzado o ya abierta)")
                    return False
                
                # ====================================================================
                # ⏰ VERIFICACIÓN DE COOLDOWNS (antes del filtro para eficiencia)
                # ====================================================================
                if self._check_cooldown(symbol):
                    print(f"⏰ SKIP: {symbol} en cooldown ({self.config['pair_cooldown_hours']}h)")
                    return False
                
                # _check_trade_cooldown() ya imprime mensaje detallado, no duplicar
                if not self._check_trade_cooldown():
                    return False
                
                # 🔍 NUEVO: FILTRO BYBIT_FIXED_BOT
                min_confidence_required = self.config.get('min_confidence_filter', 82.0) / 100  # Convertir a decimal
                
                print(f"\n{'='*60}")
                print(f"🔍 EJECUTANDO FILTRO BYBIT_FIXED para {symbol}")
                print(f"   📊 Confianza mínima requerida: {self.config.get('min_confidence_filter', 82.0):.1f}%")
                print(f"{'='*60}")
                
                try:
                    filter_result = self.bybit_filter.validate_signal(
                        symbol=symbol,
                        required_action="BUY",  # Requiere BUY para PanterPamp
                        min_confidence=min_confidence_required  # Desde configuración
                    )
                    
                    if filter_result is None:
                        print(f"❌ ERROR: Filtro retornó None para {symbol}")
                        return False
                    
                    print(f"📋 Resultado del filtro recibido para {symbol}")
                    
                    if not filter_result.get('approved', False):
                        detected_confidence = filter_result.get('confidence', 0) * 100
                        required_confidence = self.config.get('min_confidence_filter', 82.0)
                        detected_action = filter_result.get('action', 'UNKNOWN')
                        
                        # Verificar qué criterio falló
                        confidence_ok = detected_confidence >= required_confidence
                        action_ok = detected_action == "BUY"
                        
                        print(f"❌ SEÑAL RECHAZADA por filtro:")
                        print(f"   📋 Razón: {filter_result.get('reason', 'Unknown')}")
                        print(f"   🔢 Acción: {detected_action} (requerido: BUY) {'✅' if action_ok else '❌'}")
                        print(f"   📊 Confianza: {detected_confidence:.1f}% (requerido: ≥{required_confidence:.1f}%) {'✅' if confidence_ok else '❌'}")
                        print(f"{'='*60}\n")
                        
                        # Guardar señal rechazada en BD V2
                        self._save_rejected_signal_v2(signal_data, filter_result)
                        
                        return False
                    
                    # ✅ Señal aprobada por filtro
                    print(f"✅ SEÑAL APROBADA por filtro bybit_fixed:")
                    print(f"   📋 Acción: {filter_result.get('action')}")
                    print(f"   📊 Confianza: {filter_result.get('confidence', 0):.1%}")
                    print(f"   💰 Precio: ${filter_result.get('current_price', 0):.6f}")
                    print(f"{'='*60}\n")
                    
                    # Guardar señal aprobada en BD V2
                    self._save_approved_signal_v2(signal_data, filter_result)
                    
                    # ====================================================================
                    # 💰 NUEVO: FILTRO DE FUNDING RATE (últimos 2 funding rates)
                    # ====================================================================
                    funding_rate_check = self._check_funding_rate_filter(symbol)
                    
                    if not funding_rate_check.get('approved', True):
                        print(f"❌ SEÑAL RECHAZADA por Funding Rate:")
                        print(f"   📋 Razón: {funding_rate_check.get('reason', 'Unknown')}")
                        total_checked = funding_rate_check.get('total_checked', 0)
                        negative_count = funding_rate_check.get('negative_count', 0)
                        print(f"   📊 Registros verificados: {total_checked}")
                        print(f"   ❌ Funding rates negativos encontrados: {negative_count}")
                        if funding_rate_check.get('funding_rate_1') is not None:
                            print(f"   📊 FR más reciente: {funding_rate_check.get('funding_rate_1', 0):.8f} ({funding_rate_check.get('funding_rate_1', 0) * 100:.6f}%)")
                        print(f"{'='*60}\n")
                        
                        # Guardar señal rechazada en BD V2 (agregar info de funding rate)
                        self._save_rejected_signal_v2(signal_data, {
                            **filter_result,
                            'funding_rate_rejected': True,
                            'funding_rate_reason': funding_rate_check.get('reason')
                        })
                        
                        return False
                    
                    # ✅ Funding rate aprobado, guardar info para registro posterior
                    signal_data['funding_rate_1'] = funding_rate_check.get('funding_rate_1')
                    signal_data['funding_rate_2'] = funding_rate_check.get('funding_rate_2')
                    signal_data['funding_rate_1_timestamp'] = funding_rate_check.get('funding_rate_1_timestamp')
                    signal_data['funding_rate_2_timestamp'] = funding_rate_check.get('funding_rate_2_timestamp')
                    
                    # ====================================================================
                    # 🤖 NUEVO: FILTRO DE AGENTES IA (Análisis avanzado)
                    # ====================================================================
                    print(f"\n{'='*60}")
                    print(f"🤖 EJECUTANDO ANÁLISIS DE AGENTES IA para {symbol}")
                    print(f"{'='*60}")
                    
                    try:
                        # Preparar datos de funding rates para el agente
                        funding_rates_for_agent = funding_rate_check.get('all_rates', [])
                        
                        # Obtener datos de mercado actuales (necesario para contexto)
                        # Usar los mismos datos que se usaron para detectar la señal
                        current_market_data = self.fetch_market_data()
                        
                        # Ejecutar decisión dual de agentes
                        ai_decision = self.decision_maker.make_decision(
                            symbol=symbol,
                            signal_data=signal_data,
                            funding_rates_data=funding_rates_for_agent,
                            market_data=current_market_data
                        )
                        
                        # Guardar decisión en base de datos
                        self._save_ai_agent_decision(symbol, ai_decision, signal_data)
                        
                        # Verificar aprobación de agentes
                        if not ai_decision.get('final_approved', False):
                            print(f"❌ SEÑAL RECHAZADA por Agentes IA:")
                            print(f"   📋 Razón: {ai_decision.get('final_reason', 'Unknown')}")
                            print(f"   📊 Score combinado: {ai_decision.get('combined_score', 0):.1f}/100")
                            print(f"   🎯 Prioridad: {ai_decision.get('priority', 'UNKNOWN')}")
                            
                            # Mostrar detalles de cada agente
                            funding_result = ai_decision.get('funding_agent_result', {})
                            context_result = ai_decision.get('context_agent_result', {})
                            
                            print(f"\n   🤖 Agente Funding Rate:")
                            print(f"      {'❌ Rechazado' if not funding_result.get('approved', False) else '✅ Aprobado'}")
                            print(f"      Riesgo: {funding_result.get('risk_level', 'UNKNOWN')}")
                            print(f"      {funding_result.get('reason', '')}")
                            
                            print(f"\n   🤖 Agente Contexto:")
                            print(f"      {'❌ Rechazado' if not context_result.get('approved', False) else '✅ Aprobado'}")
                            print(f"      Confianza: {context_result.get('confidence', 0):.1%}")
                            print(f"      {context_result.get('reason', '')}")
                            
                            print(f"{'='*60}\n")
                            
                            # Guardar como señal rechazada
                            self._save_rejected_signal_v2(signal_data, {
                                **filter_result,
                                'ai_rejected': True,
                                'ai_reason': ai_decision.get('final_reason')
                            })
                            
                            return False
                        
                        # ✅ Agentes IA aprobaron la señal
                        print(f"✅ SEÑAL APROBADA por Agentes IA:")
                        print(f"   📊 Score combinado: {ai_decision.get('combined_score', 0):.1f}/100")
                        print(f"   🎯 Prioridad: {ai_decision.get('priority', 'MEDIUM')}")
                        print(f"   💡 {ai_decision.get('final_reason', '')}")
                        
                        recommendations = ai_decision.get('recommendations', [])
                        if recommendations:
                            print(f"   📋 Recomendaciones:")
                            for rec in recommendations[:2]:
                                print(f"      - {rec}")
                        
                        print(f"{'='*60}\n")
                        
                        # Agregar info de agentes IA al signal_data para registro
                        signal_data['ai_approved'] = True
                        signal_data['ai_combined_score'] = ai_decision.get('combined_score', 0)
                        signal_data['ai_priority'] = ai_decision.get('priority', 'MEDIUM')
                        
                    except Exception as ai_error:
                        print(f"⚠️ Error en análisis de Agentes IA: {ai_error}")
                        import traceback
                        traceback.print_exc()
                        print(f"⚠️ Continuando sin filtro de Agentes IA...")
                        # En caso de error, continuar sin bloquear (modo seguro)
                    
                    # ====================================================================
                    # 🎯 FILTRO ADAPTATIVO DE RIESGO
                    # ====================================================================
                    try:
                        # Obtener datos de mercado actuales para el filtro adaptativo
                        current_market_data_for_risk = self.fetch_market_data()
                        market_data_for_symbol = current_market_data_for_risk.get(symbol, {})
                        
                        # Ejecutar filtro adaptativo de riesgo
                        risk_result = self.adaptive_risk_filter.calculate_risk_score(
                            symbol=symbol,
                            market_data=market_data_for_symbol,
                            signal_data=signal_data
                        )
                        
                        # 💾 GUARDAR ANÁLISIS DE RIESGO EN BASE DE DATOS (siempre, aprobado o rechazado)
                        # Los datos de mercado ya están calculados en risk_result['market_metrics']
                        market_metrics = risk_result.get('market_metrics', {})
                        market_data_to_save = {
                            'spread_pct': market_metrics.get('spread_pct', 0),
                            'orderbook_depth': market_metrics.get('orderbook_depth', 0),
                            'open_interest': market_metrics.get('open_interest', 0),
                            'volatility': market_metrics.get('volatility', 0),
                            'change_24h': market_metrics.get('change_24h', signal_data.get('price_change_percent', 0)),
                            'volume': market_metrics.get('volume', signal_data.get('volume', 0))
                        }
                        self._save_adaptive_risk_analysis(symbol, risk_result, market_data_to_save, signal_data)
                        
                        if not risk_result.get('approved', True):
                            print(f"❌ SEÑAL RECHAZADA por Filtro Adaptativo de Riesgo:")
                            print(f"   📋 Razón: {risk_result.get('reason', 'Unknown')}")
                            print(f"   📊 Score de Riesgo: {risk_result.get('total_score', 0):.1f}/100")
                            print(f"   📊 Régimen: {risk_result.get('market_regime', 'unknown')}")
                            print(f"{'='*60}\n")
                            
                            # Guardar como señal rechazada
                            self._save_rejected_signal_v2(signal_data, {
                                **filter_result,
                                'risk_filter_rejected': True,
                                'risk_score': risk_result.get('total_score', 0),
                                'risk_reason': risk_result.get('reason')
                            })
                            
                            return False
                        
                        # ✅ Filtro adaptativo aprobado
                        print(f"✅ SEÑAL APROBADA por Filtro Adaptativo de Riesgo:")
                        print(f"   📊 Score: {risk_result.get('total_score', 0):.1f}/100")
                        print(f"   📊 Régimen: {risk_result.get('market_regime', 'normal')}")
                        
                        # Agregar info de riesgo al signal_data
                        signal_data['risk_score'] = risk_result.get('total_score', 0)
                        signal_data['risk_regime'] = risk_result.get('market_regime', 'normal')
                        
                    except Exception as risk_error:
                        print(f"⚠️ Error en Filtro Adaptativo de Riesgo: {risk_error}")
                        import traceback
                        traceback.print_exc()
                        print(f"⚠️ Continuando sin filtro de riesgo...")
                        # En caso de error, continuar sin bloquear (modo seguro)
                    
                    # ====================================================================
                    # 🤖 FILTRO DE MACHINE LEARNING
                    # ====================================================================
                    try:
                        # Obtener funding rate para el filtro ML
                        funding_rate_for_ml = funding_rate_check.get('funding_rate_1')
                        
                        # Obtener datos de mercado actuales
                        current_market_data_for_ml = self.fetch_market_data()
                        market_data_for_ml = current_market_data_for_ml.get(symbol, {})
                        
                        # Ejecutar filtro ML
                        ml_result = self.ml_filter.predict(
                            symbol=symbol,
                            market_data=market_data_for_ml,
                            signal_data=signal_data,
                            funding_rate=funding_rate_for_ml
                        )
                        
                        if not ml_result.get('approved', True):
                            print(f"❌ SEÑAL RECHAZADA por Filtro ML:")
                            print(f"   📋 Razón: {ml_result.get('reason', 'Unknown')}")
                            print(f"   📊 Probabilidad: {ml_result.get('probability', 0):.1%}")
                            print(f"   📊 Confianza: {ml_result.get('confidence', 0):.1%}")
                            print(f"{'='*60}\n")
                            
                            # Guardar como señal rechazada
                            self._save_rejected_signal_v2(signal_data, {
                                **filter_result,
                                'ml_filter_rejected': True,
                                'ml_probability': ml_result.get('probability', 0),
                                'ml_reason': ml_result.get('reason')
                            })
                            
                            return False
                        
                        # ✅ Filtro ML aprobado
                        ml_probability = ml_result.get('probability', 0.5)
                        if ml_probability > 0.5:
                            print(f"✅ SEÑAL APROBADA por Filtro ML:")
                            print(f"   📊 Probabilidad de éxito: {ml_probability:.1%}")
                            print(f"   📊 Confianza: {ml_result.get('confidence', 0):.1%}")
                        
                        # Agregar info de ML al signal_data
                        signal_data['ml_probability'] = ml_probability
                        signal_data['ml_confidence'] = ml_result.get('confidence', 0)
                        
                    except Exception as ml_error:
                        print(f"⚠️ Error en Filtro ML: {ml_error}")
                        import traceback
                        traceback.print_exc()
                        print(f"⚠️ Continuando sin filtro ML...")
                        # En caso de error, continuar sin bloquear (modo seguro)
                        # Crear ml_result por defecto si hubo error
                        ml_result = {'approved': True, 'probability': 0.5, 'confidence': 0.5}
                    
                    # ====================================================================
                    # 🧠 MARKET STRUCTURE AGENT - Análisis de Estructura de Mercado
                    # ====================================================================
                    try:
                        market_structure_result = self.market_structure_agent.analyze_market_structure(
                            symbol=symbol,
                            signal_data=signal_data
                        )
                        
                        if not market_structure_result.get('approved', True):
                            # ❌ Rechazado por Market Structure Agent
                            print(f"❌ SEÑAL RECHAZADA por Market Structure Agent:")
                            print(f"   ⚠️ Nivel de riesgo: {market_structure_result.get('risk_level', 'UNKNOWN')}")
                            print(f"   📊 Confianza: {market_structure_result.get('confidence', 0):.1f}%")
                            print(f"   💡 Recomendación: {market_structure_result.get('recommendation', 'N/A')}")
                            
                            if market_structure_result.get('red_flags'):
                                print(f"\n🚨 Red Flags:")
                                for flag in market_structure_result['red_flags']:
                                    print(f"      {flag}")
                            
                            # Guardar señal rechazada por Market Structure
                            self._save_rejected_signal_v2(signal_data, {
                                'action': filter_result.get('action'),
                                'confidence': filter_result.get('confidence', 0),
                                'reason': 'Market Structure Agent: ' + market_structure_result.get('recommendation', 'Rejected'),
                                'market_structure_rejected': True,
                                'market_structure_confidence': market_structure_result.get('confidence', 0),
                                'market_structure_risk': market_structure_result.get('risk_level', 'UNKNOWN'),
                                'market_structure_red_flags': '; '.join(market_structure_result.get('red_flags', []))
                            })
                            
                            return False
                        
                        # ✅ Aprobado por Market Structure Agent
                        ms_confidence = market_structure_result.get('confidence', 50.0)
                        ms_risk_level = market_structure_result.get('risk_level', 'UNKNOWN')
                        
                        if ms_confidence >= 70:
                            print(f"✅ SEÑAL APROBADA por Market Structure Agent:")
                            print(f"   📊 Confianza: {ms_confidence:.1f}%")
                            print(f"   ⚠️ Nivel de riesgo: {ms_risk_level}")
                        elif ms_confidence >= 55:
                            print(f"⚠️ SEÑAL APROBADA CON PRECAUCIÓN por Market Structure Agent:")
                            print(f"   📊 Confianza: {ms_confidence:.1f}%")
                            print(f"   ⚠️ Nivel de riesgo: {ms_risk_level}")
                        
                        # Mostrar advertencias si existen
                        if market_structure_result.get('warnings'):
                            print(f"\n⚠️ Advertencias:")
                            for warning in market_structure_result['warnings']:
                                print(f"      {warning}")
                        
                        # Agregar info de Market Structure al signal_data
                        signal_data['market_structure_confidence'] = ms_confidence
                        signal_data['market_structure_risk_level'] = ms_risk_level
                        signal_data['market_structure_signals'] = market_structure_result.get('signals', {})
                        
                    except Exception as ms_error:
                        print(f"⚠️ Error en Market Structure Agent: {ms_error}")
                        import traceback
                        traceback.print_exc()
                        print(f"⚠️ Continuando sin Market Structure Agent...")
                        # En caso de error, continuar sin bloquear (modo seguro)
                        market_structure_result = {
                            'approved': True, 
                            'confidence': 50.0, 
                            'risk_level': 'MEDIUM',
                            'warnings': ['Error en análisis - proceder con precaución']
                        }
                    
                    # ====================================================================
                    # 🎯 TODOS LOS FILTROS PASADOS - GUARDAR SEÑAL COMPLETAMENTE APROBADA
                    # ====================================================================
                    print(f"\n{'='*60}")
                    print(f"✅ SEÑAL PASÓ TODOS LOS FILTROS: {symbol}")
                    print(f"{'='*60}")
                    print(f"   ✅ BybitFixed: {filter_result.get('confidence', 0):.1%}")
                    print(f"   ✅ Funding Rate: {funding_rate_check.get('funding_rate_1', 0):.6f}")
                    print(f"   ✅ Agentes IA: {ai_decision.get('combined_score', 0):.1f}/100")
                    print(f"   ✅ Riesgo Adaptativo: {risk_result.get('total_score', 0):.1f}/100")
                    print(f"   ✅ ML Filter: {ml_result.get('probability', 0.5):.1%}")
                    print(f"   ✅ Market Structure: {market_structure_result.get('confidence', 50):.1f}% ({market_structure_result.get('risk_level', 'UNKNOWN')})")
                    print(f"{'='*60}\n")
                    
                    # ====================================================================
                    # 🔧 VERIFICACIÓN: ¿MODO TRADING ACTIVO?
                    # ====================================================================
                    trading_enabled = self.config.get('trading_mode_enabled', True)
                    
                    if not trading_enabled:
                        print(f"\n{'='*60}")
                        print(f"⏸️  MODO SOLO DETECCIÓN ACTIVO")
                        print(f"{'='*60}")
                        print(f"✅ Señal detectada y aprobada: {symbol}")
                        print(f"   📊 Acción: {filter_result.get('action')}")
                        print(f"   📈 Confianza: {filter_result.get('confidence', 0):.1%}")
                        print(f"   💰 Precio: ${filter_result.get('current_price', 0):.6f}")
                        print(f"   ⚠️  NO se ejecutará trade (modo solo detección)")
                        print(f"{'='*60}\n")
                        
                        # 💾 Guardar señal completamente aprobada (sin ejecución)
                        self._save_fully_approved_signal(
                            symbol, signal_data, filter_result, funding_rate_check,
                            ai_decision, risk_result, ml_result, 
                            trade_result=None  # No ejecutado
                        )
                        
                        # Marcar señal como detectada pero no ejecutada
                        self._mark_signal_sent_to_executor(signal_data['symbol'], signal_data['timestamp'])
                        self.signals_detected += 1
                        return True  # Retornar True porque la señal fue procesada correctamente
                    
                    # ====================================================================
                    # 🚀 EJECUCIÓN DE TRADING REAL (solo si trading_mode_enabled = True)
                    # ====================================================================
                    
                    # 🔒 VERIFICACIÓN FINAL ANTES DE EJECUTAR (doble verificación)
                    if not self._check_and_reserve_position(symbol):
                        print(f"🚫 SKIP: Maximum positions reached ({self.config['max_open_positions']}) - Verificación final fallida")
                        return False
                    
                    # 1️⃣ EJECUTAR TRADE EN CUENTA PERSONAL
                    print(f"\n{'='*60}")
                    print(f"💰 EJECUTANDO TRADE REAL: {signal_data['symbol']}")
                    print(f"{'='*60}")
                    
                    master_trade_result = self._execute_master_account_trade(signal_data)
                    
                    # 💾 Guardar señal completamente aprobada (con resultado de ejecución)
                    self._save_fully_approved_signal(
                        symbol, signal_data, filter_result, funding_rate_check,
                        ai_decision, risk_result, ml_result, 
                        trade_result=master_trade_result
                    )
                    
                    if master_trade_result["success"]:
                        actual_entry = master_trade_result.get("actual_entry_price", signal_data['price'])
                        is_simulated = master_trade_result.get("simulated", False)
                        
                        if is_simulated:
                            print(f"✅ SEÑAL PROCESADA EN MODO SIMULACIÓN:")
                            print(f"   📊 Symbol: {signal_data['symbol']}")
                            print(f"   📈 Side: {TRADING_MODE} (SHORT)")
                            print(f"   💵 Price: ${signal_data['price']}")
                            print(f"   🆔 Simulation ID: {master_trade_result.get('order_id', 'N/A')}")
                            print(f"   ⚠️  NOTA: NO se ejecutó orden real en Bybit")
                            print(f"{'='*60}\n")
                        else:
                            print(f"✅ TRADE EJECUTADO EXITOSAMENTE:")
                            print(f"   📊 Symbol: {signal_data['symbol']}")
                            print(f"   📈 Side: {TRADING_MODE} (SHORT)")
                            print(f"   💵 Price (señal): ${signal_data['price']}")
                            print(f"   💵 Price (real): ${actual_entry}")
                            print(f"   🆔 Order ID: {master_trade_result.get('order_id', 'N/A')}")
                            print(f"{'='*60}\n")
                        
                        # Registrar posición activa con entry price REAL y funding rates
                        # (Incluso en modo simulado, para tracking)
                        self._record_active_position(
                            symbol=signal_data['symbol'], 
                            order_id=master_trade_result.get("order_id"),
                            entry_price=actual_entry,
                            funding_rate_1=signal_data.get('funding_rate_1'),
                            funding_rate_2=signal_data.get('funding_rate_2'),
                            funding_rate_1_timestamp=signal_data.get('funding_rate_1_timestamp'),
                            funding_rate_2_timestamp=signal_data.get('funding_rate_2_timestamp')
                        )
                        
                        # Guardar tiempo de última operación para cooldown
                        self.save_last_trade_time()
                    else:
                        print(f"❌ ERROR ejecutando trade para {signal_data['symbol']}")
                        print(f"{'='*60}\n")
                        return False
                    
                    # 2️⃣ MARCAR SEÑAL COMO ENVIADA PARA COOLDOWN
                    self._mark_signal_sent_to_executor(signal_data['symbol'], signal_data['timestamp'])
                    
                    self.signals_detected += 1
                    return True
                    
                except Exception as e:
                    print(f"❌ ERROR ejecutando filtro para {symbol}: {e}")
                    import traceback
                    traceback.print_exc()
                    return False
                
            except Exception as e:
                print(f"❌ Error sending signal: {e}")
                import traceback
                traceback.print_exc()
                return False
    
    # ====================================================================
    # 💰 SECCIÓN DE TRADING - EJECUCIÓN DE ÓRDENES
    # ====================================================================
    
    def _execute_master_account_trade(self, signal_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute trade directly on MASTER ACCOUNT
        
        Configuración:
        - trading_side: SHORT
        - side: Sell
        - leverage: 3x
        - order_value_usdt: 8 USDT
        - take_profit_percentage: 0.34%
        """
        try:
            symbol = signal_data['symbol']
            price = signal_data['price']
            
            # ====================================================================
            # 🔒 VERIFICACIÓN CRÍTICA: ¿TRADING REAL ACTIVADO?
            # ====================================================================
            if not EXECUTE_REAL_TRADES_PAMV2:
                print(f"\n{'='*60}")
                print(f"⚠️  MODO TEST ACTIVADO (EXECUTE_REAL_TRADES_PAMV2 = False)")
                print(f"{'='*60}")
                print(f"📊 SIMULACIÓN de {TRADING_MODE} para {symbol}:")
                print(f"   💰 Precio: ${price}")
                print(f"   📈 Side: {'Sell' if TRADING_MODE == 'SHORT' else 'Buy'}")
                print(f"   💵 Valor: ${self.config['order_value_usdt']} USDT")
                print(f"   🔥 Leverage: {self.config['leverage']}x")
                print(f"   🎯 Take Profit: {self.config['take_profit_percentage']}%")
                print(f"\n✅ SEÑAL DETECTADA Y APROBADA (pero NO ejecutada)")
                print(f"💡 Para ejecutar trades reales, cambia EXECUTE_REAL_TRADES_PAMV2 = True")
                print(f"{'='*60}\n")
                
                # Retornar resultado simulado exitoso
                return {
                    "success": True,
                    "order_id": f"SIMULATED_{symbol}_{int(time.time())}",
                    "actual_entry_price": price,
                    "simulated": True
                }
            
            # ====================================================================
            # 🚀 TRADING REAL ACTIVADO - EJECUTAR ORDEN
            # ====================================================================
            print(f"🎯 Ejecutando {TRADING_MODE} REAL en MASTER ACCOUNT: {symbol} at ${price}")
            
            # Configuración desde self.config
            order_value_usdt = self.config["order_value_usdt"]  # 8 USDT
            leverage = self.config["leverage"]                  # 3x
            
            # SET LEVERAGE PRIMERO Y VERIFICAR
            leverage_set = self._set_leverage(symbol, leverage)
            if not leverage_set:
                print(f"⚠️ Warning: Could not set leverage to {leverage}x for {symbol}, proceeding anyway...")
            
            # GET INSTRUMENT INFO para formato correcto de cantidad
            instrument_info = self.get_instrument_info(symbol)
            if not instrument_info:
                print(f"❌ Error getting instrument info for {symbol}")
                return {"success": False, "order_id": None}
            
            # Calculate quantity based on fixed USDT value - COPIADO DE BotBetaSellBy1H.py
            qty = order_value_usdt / price
            
            # Format quantity according to instrument rules - EXACTO COMO BotBetaSellBy1H.py
            qty_step = float(instrument_info['qtyStep'])
            qty = round(qty / qty_step) * qty_step
            
            # Ensure minimum quantity
            min_qty = float(instrument_info['minOrderQty'])
            if qty < min_qty:
                qty = min_qty
            
            # Format quantity string - EXACTO COMO BotBetaSellBy1H.py
            if qty_step >= 1:
                qty_str = str(int(qty))
            else:
                decimals = len(str(qty_step).split('.')[1]) if '.' in str(qty_step) else 0
                qty_str = f"{qty:.{decimals}f}"
            
            # ====================================================================
            # 💰 VERIFICACIÓN DE BALANCE ANTES DE EJECUTAR ORDEN
            # ====================================================================
            print(f"\n{'='*60}")
            print(f"💰 VERIFICANDO BALANCE DISPONIBLE para {symbol}")
            print(f"{'='*60}")
            
            try:
                # Obtener balance disponible - MÉTODO MEJORADO
                balance_result = self.client.get_wallet_balance(
                    accountType="UNIFIED",
                    coin="USDT"
                )
                
                print(f"   📋 Respuesta de balance API: retCode={balance_result.get('retCode')}")
                
                available_balance = 0.0
                balance_field_used = None
                
                if balance_result.get('retCode') == 0 and balance_result.get('result', {}).get('list'):
                    for account in balance_result['result']['list']:
                        # MÉTODO 1: Intentar obtener balance disponible total de la cuenta
                        acct_available = account.get('totalAvailableBalance')
                        if acct_available and str(acct_available).strip() and str(acct_available) != '0':
                            try:
                                available_balance = float(acct_available)
                                balance_field_used = 'totalAvailableBalance (account level)'
                                print(f"   ✅ Balance obtenido desde '{balance_field_used}': ${available_balance:.2f}")
                                break
                            except (ValueError, TypeError):
                                pass
                        
                        # MÉTODO 2: Si no está en totalAvailableBalance, buscar en coins
                        coins = account.get('coin', [])
                        for coin in coins:
                            if coin.get('coin') == 'USDT':
                                print(f"   🔍 Campos disponibles para USDT: {list(coin.keys())}")
                                
                                # Probar diferentes campos de balance EN ORDEN DE PRIORIDAD
                                # 1. availableToWithdraw = Balance REAL disponible para operar (EL MÁS IMPORTANTE)
                                # 2. availableBalance = Balance disponible
                                # 3. free = Balance libre
                                # NO USAR walletBalance o equity (incluyen margen usado en otras posiciones)
                                for field_name in ['availableToWithdraw', 'availableBalance', 'free']:
                                    val = coin.get(field_name)
                                    # Verificar que el valor existe, no está vacío, y no es '0'
                                    if val is not None and str(val).strip() and str(val) != '0' and str(val) != '':
                                        try:
                                            available_balance = float(val)
                                            balance_field_used = f'{field_name} (coin level)'
                                            print(f"   ✅ Balance obtenido desde '{balance_field_used}': ${available_balance:.2f}")
                                            break
                                        except (ValueError, TypeError):
                                            pass
                                
                                if available_balance > 0:
                                    break
                        
                        # MÉTODO 3: Fallback - usar totalEquity si no hay balance disponible
                        # (solo si no encontramos nada en los métodos anteriores)
                        if available_balance == 0.0:
                            total_equity = account.get('totalEquity')
                            if total_equity and str(total_equity).strip() and str(total_equity) != '0':
                                try:
                                    # totalEquity incluye posiciones abiertas, pero es mejor que nada
                                    # Restar margen usado si está disponible
                                    total_equity_val = float(total_equity)
                                    total_im = account.get('totalInitialMargin', '0')
                                    try:
                                        im_val = float(total_im) if total_im and str(total_im).strip() else 0
                                        available_balance = max(0, total_equity_val - im_val)
                                    except:
                                        available_balance = total_equity_val * 0.5  # Usar 50% como estimación conservadora
                                    
                                    balance_field_used = 'totalEquity (fallback, estimado)'
                                    print(f"   ⚠️ Usando totalEquity como fallback: ${total_equity_val:.2f}")
                                    print(f"   💡 Balance disponible estimado: ${available_balance:.2f}")
                                    break
                                except (ValueError, TypeError):
                                    pass
                        
                        if available_balance > 0:
                            break
                
                # Si no se pudo obtener balance, mostrar advertencia
                if available_balance == 0.0:
                    print(f"   ⚠️ No se pudo leer el balance disponible desde la API")
                    print(f"   📋 Estructura de respuesta:")
                    import json
                    print(json.dumps(balance_result, indent=2)[:500])  # Primeros 500 caracteres
                
                # Calcular margen necesario REAL (más preciso)
                # 1. Valor notional de la orden (qty * price)
                notional_value = qty * price
                
                # 2. Initial Margin (valor notional / leverage)
                initial_margin = notional_value / leverage
                
                # 3. Comisión estimada (Bybit taker fee = 0.055% típicamente, usar 0.06% para margen de seguridad)
                taker_fee_rate = 0.0006  # 0.06%
                estimated_fee = notional_value * taker_fee_rate
                
                # 4. Margen total requerido = initial margin + comisiones + 5% buffer adicional
                required_margin = (initial_margin + estimated_fee) * 1.05
                
                print(f"   💵 Balance disponible: ${available_balance:.2f} USDT")
                print(f"   💰 Valor notional: ${notional_value:.2f} USDT ({qty_str} × ${price})")
                print(f"   🔥 Leverage: {leverage}x")
                print(f"   📊 Initial Margin: ${initial_margin:.2f} USDT")
                print(f"   💸 Comisión estimada: ${estimated_fee:.4f} USDT ({taker_fee_rate*100:.2f}%)")
                print(f"   📊 Margen total requerido: ${required_margin:.2f} USDT (con 5% buffer)")
                print(f"   📦 Cantidad calculada: {qty_str} unidades")
                print(f"   💲 Precio estimado: ${price}")
                
                if available_balance < required_margin:
                    print(f"\n❌ BALANCE INSUFICIENTE:")
                    print(f"   💵 Disponible: ${available_balance:.2f} USDT")
                    print(f"   💰 Requerido: ${required_margin:.2f} USDT")
                    print(f"   📉 Faltante: ${required_margin - available_balance:.2f} USDT")
                    print(f"{'='*60}\n")
                    
                    return {
                        "success": False,
                        "order_id": None,
                        "error": "INSUFFICIENT_BALANCE",
                        "available_balance": available_balance,
                        "required_margin": required_margin
                    }
                
                print(f"✅ Balance suficiente: ${available_balance:.2f} >= ${required_margin:.2f}")
                print(f"{'='*60}\n")
                
            except Exception as balance_error:
                print(f"❌ Error verificando balance: {balance_error}")
                print(f"   🔒 BLOQUEANDO operación por error en verificación de balance")
                import traceback
                traceback.print_exc()
                print(f"{'='*60}\n")
                
                return {
                    "success": False,
                    "order_id": None,
                    "error": "BALANCE_CHECK_ERROR",
                    "error_details": str(balance_error)
                }
            
            print(f"📊 Placing {TRADING_MODE} order for {symbol}: qty={qty_str}, price=${price}")
            print(f"🔍 DEBUG TRADE INFO:")
            print(f"   Entry Price (para TP/SL): ${price}")
            print(f"   Order Side: {'Sell' if TRADING_MODE == 'SHORT' else 'Buy'}")
            print(f"   Signal Data Price: ${signal_data['price']}")
            
            # CORRECCIÓN: Place order sin positionIdx (One-Way Mode)
            order_side = "Sell" if TRADING_MODE == "SHORT" else "Buy"
            try:
                order_result = self.client.place_order(
                    category="linear",
                    symbol=symbol,
                    side=order_side,  # Usar variable maestra
                    orderType="Market",
                    qty=qty_str,
                    timeInForce="IOC"
                )
                
                if order_result.get('retCode') == 0:
                    order_id = order_result.get('result', {}).get('orderId', 'N/A')
                    
                    # 🔥 OBTENER PRECIO REAL DE EJECUCIÓN DESDE BYBIT
                    actual_entry_price = price  # Default al precio de señal
                    try:
                        # Esperar un momento para que la orden se procese
                        time.sleep(0.5)
                        
                        # Obtener posición actual para verificar precio de entrada real
                        positions = self.client.get_positions(
                            category="linear",
                            symbol=symbol
                        )
                        
                        if positions.get('retCode') == 0:
                            for position in positions['result']['list']:
                                if float(position['size']) > 0:
                                    actual_entry_price = float(position['avgPrice'])
                                    print(f"🔍 Precio REAL de ejecución obtenido: ${actual_entry_price}")
                                    break
                    except Exception as e:
                        print(f"⚠️ No se pudo obtener precio real, usando precio de señal: {e}")
                    
                    print(f"✅ MASTER ACCOUNT ORDER SUCCESS:")
                    print(f"   📊 Symbol: {symbol}")
                    print(f"   📈 Side: {TRADING_MODE} ({'Venta' if TRADING_MODE == 'SHORT' else 'Compra'})")
                    print(f"   💰 Quantity: {qty:.6f}")
                    print(f"   💵 Order Value: ${order_value_usdt} USDT")
                    print(f"   🔥 Leverage: {leverage}x")
                    print(f"   📅 Order ID: {order_id}")
                    print(f"   💲 Entry Price (señal): ${price}")
                    print(f"   💲 Entry Price (real): ${actual_entry_price}")
                    
                    # 📡 TELEGRAM NOTIFICATION (después de orden exitosa)
                    self._send_telegram_opening_notification(symbol, TRADING_MODE, actual_entry_price, qty, leverage, order_value_usdt, order_id)
                    
                    # 🎯 SET TAKE PROFIT AUTOMÁTICO (usar precio REAL de ejecución)
                    self._set_take_profit(symbol, actual_entry_price, qty_str, instrument_info)
                    
                    # 🛑 SET STOP LOSS AUTOMÁTICO (si está habilitado, usar precio REAL)
                    if self.config.get("stop_loss_enabled", False):  # Default False para seguridad
                        self._set_stop_loss(symbol, actual_entry_price, qty_str, instrument_info)
                    else:
                        print(f"⚠️ Stop Loss DESHABILITADO - No se establecerá SL para {symbol}")
                    
                    
                    return {"success": True, "order_id": order_id, "actual_entry_price": actual_entry_price}
                else:
                    ret_code = order_result.get('retCode')
                    ret_msg = order_result.get('retMsg', 'Unknown error')
                    
                    print(f"❌ MASTER ACCOUNT ORDER FAILED:")
                    print(f"   💀 Error Code: {ret_code}")
                    print(f"   💀 Error Message: {ret_msg}")
                    print(f"   📋 Full Response: {order_result}")
                    
                    # Manejo específico de errores comunes
                    if ret_code == 110007:
                        print(f"\n{'='*60}")
                        print(f"❌ ERROR 110007: Balance insuficiente")
                        print(f"{'='*60}")
                        print(f"   💡 El error 'ab not enough for new order' indica:")
                        print(f"      - No hay suficiente balance disponible en la cuenta")
                        print(f"      - Puede haber otras posiciones usando el margen")
                        print(f"      - El cálculo de cantidad puede requerir más margen del disponible")
                        print(f"   💰 Valor intentado: ${order_value_usdt} USDT")
                        print(f"   🔥 Leverage: {leverage}x")
                        print(f"   📊 Cantidad: {qty_str} unidades")
                        print(f"   💡 Solución: Verificar balance disponible o reducir order_value_usdt")
                        print(f"{'='*60}\n")
                    elif ret_code == 110006:
                        print(f"\n{'='*60}")
                        print(f"❌ ERROR 110006: Cantidad de orden inválida")
                        print(f"{'='*60}")
                        print(f"   💡 La cantidad calculada ({qty_str}) puede estar fuera de los límites")
                        print(f"   📊 Verificar minOrderQty y maxOrderQty del instrumento")
                        print(f"{'='*60}\n")
                    
                    return {
                        "success": False,
                        "order_id": None,
                        "error_code": ret_code,
                        "error_message": ret_msg
                    }
                    
            except Exception as e:
                error_str = str(e)
                print(f"❌ Error placing order for {symbol}: {e}")
                
                # Detectar errores específicos de Bybit en el mensaje
                if "110007" in error_str or "not enough" in error_str.lower():
                    print(f"\n{'='*60}")
                    print(f"❌ ERROR DETECTADO: Balance insuficiente")
                    print(f"{'='*60}")
                    print(f"   💡 El error indica que no hay suficiente balance disponible")
                    print(f"   💰 Valor intentado: ${order_value_usdt} USDT")
                    print(f"   🔥 Leverage: {leverage}x")
                    print(f"   📊 Cantidad: {qty_str} unidades")
                    print(f"   💡 Solución: Verificar balance o reducir order_value_usdt")
                    print(f"{'='*60}\n")
                
                return {
                    "success": False,
                    "order_id": None,
                    "error": str(e)
                }
                
        except Exception as e:
            print(f"❌ Error executing master account trade: {e}")
            return {"success": False, "order_id": None}
    
    # ====================================================================
    # 🔧 FUNCIONES AUXILIARES DE TRADING
    # ====================================================================
    
    def get_instrument_info(self, symbol):
        """ Get instrument information for proper order formatting - COPIADO DE BotBetaSellBy1H.py """
        try:
            instruments = self.client.get_instruments_info(
                category="linear",
                symbol=symbol
            )
            
            if instruments['result']['list']:
                info = instruments['result']['list'][0]
                
                # Debug: print instrument info
                tick_size = info['priceFilter']['tickSize']
                qty_step = info['lotSizeFilter']['qtyStep']
                print(f"📊 {symbol} - TickSize: {tick_size}, QtyStep: {qty_step}")
                
                return {
                    'tickSize': tick_size,
                    'qtyStep': qty_step,
                    'minOrderQty': info['lotSizeFilter']['minOrderQty'],
                    'maxOrderQty': info['lotSizeFilter']['maxOrderQty']
                }
        except Exception as e:
            print(f"⚠️ Error getting instrument info for {symbol}: {e}")
        
        return None
    
    # ====================================================================
    # ⚙️ CONFIGURACIÓN DE POSICIÓN (LEVERAGE, TP, SL)
    # ====================================================================
    
    def _set_leverage(self, symbol: str, leverage: int) -> bool:
        """Set leverage for symbol - MUST EXECUTE AND RESPECT 3x leverage"""
        try:
            print(f"🔥 Setting leverage to {leverage}x for {symbol}")
            result = self.client.set_leverage(
                category="linear",
                symbol=symbol,
                buyLeverage=f"{leverage}",
                sellLeverage=f"{leverage}"
            )
            
            if result.get('retCode') == 0:
                print(f"✅ Leverage successfully set to {leverage}x for {symbol}")
                return True
            else:
                ret_code = result.get('retCode')
                ret_msg = result.get('retMsg', 'Unknown error')
                
                # If leverage is already set to desired value, it's OK
                if ret_code == 110043:  # leverage not modified
                    print(f"✅ Leverage already set to {leverage}x for {symbol}")
                    return True
                else:
                    print(f"❌ Failed to set leverage for {symbol}: {ret_code} - {ret_msg}")
                    return False
                    
        except Exception as e:
            error_str = str(e)
            if "110043" in error_str or "leverage not modified" in error_str:
                print(f"✅ Leverage already set to {leverage}x for {symbol}")
                return True
            else:
                print(f"❌ Exception setting leverage for {symbol}: {e}")
                return False
    
    def _set_take_profit(self, symbol, entry_price, qty, instrument_info):
        """
        Set take profit automático para SHORT positions
        
        Para SHORT: TP cuando el precio BAJA (profit)
        - TP Price = entry_price * (1 - 0.34% / 100)
        - Side: Buy (para cerrar SHORT)
        - reduceOnly: True
        """
        try:
            print(f"🎯 Setting Take Profit for SHORT position: {symbol}")
            
            # First, check if position actually exists
            try:
                positions = self.client.get_positions(
                    category="linear",
                    symbol=symbol
                )
                
                if positions['retCode'] != 0:
                    print(f"⚠️ Error getting positions for {symbol}: {positions}")
                    return False
                
                
                # Check if there's an active position
                has_position = False
                for position in positions['result']['list']:
                    if float(position['size']) > 0:
                        has_position = True
                        break
                
                if not has_position:
                    print(f"⚠️ No active position found for {symbol}, skipping take profit")
                    return False
                    
            except Exception as e:
                print(f"⚠️ Error checking positions for {symbol}: {e}")
                return False
            
            # Use configured TP percentage from self.config
            tp_percentage = self.config["take_profit_percentage"]  # 0.34%
            tp_percentages = [tp_percentage, tp_percentage + 0.1, tp_percentage + 0.2]
            
            for tp_percent in tp_percentages:
                try:
                    # Para SHORT: TP cuando el precio BAJA (profit)
                    # CORRECCIÓN: Para SHORT, el TP debe ser MENOR que el precio de entrada
                    take_profit_price = entry_price * (1 - tp_percent / 100)
                    tp_side = "Buy"  # Para cerrar SHORT necesitamos BUY
                    
                    # Format price según tickSize - EXACTO COMO master_trading_bot.py
                    price_step = float(instrument_info['tickSize'])
                    
                    if price_step >= 1:
                        price_decimals = 0
                    else:
                        tick_str = f"{price_step:.10f}".rstrip('0')
                        if '.' in tick_str:
                            price_decimals = len(tick_str.split('.')[1])
                        else:
                            price_decimals = 0
                    
                    take_profit_price = round(take_profit_price / price_step) * price_step
                    
                    if price_decimals == 0:
                        price_str = str(int(take_profit_price))
                    else:
                        price_str = f"{take_profit_price:.{price_decimals}f}"
                    
                    if take_profit_price <= 0:
                        print(f"⚠️ Take profit price invalid: {take_profit_price}")
                        continue
                    
                    # DEBUG: Verificar cálculo del TP
                    print(f"🔍 DEBUG TP CALCULATION:")
                    print(f"   Entry Price: {entry_price}")
                    print(f"   TP Percentage: {tp_percent}%")
                    print(f"   Formula: entry_price * (1 - tp_percent / 100)")
                    print(f"   Formula: {entry_price} * (1 - {tp_percent} / 100)")
                    print(f"   Calculated TP (antes de format): {take_profit_price}")
                    print(f"   Calculated TP (después de format): {price_str}")
                    print(f"   TP Side: {tp_side}")
                    
                    # Verificar que el TP sea correcto para SHORT
                    if take_profit_price >= entry_price:
                        print(f"❌ ERROR: TP ({take_profit_price}) >= Entry Price ({entry_price}) para SHORT")
                        print(f"   Para SHORT, el TP debe ser MENOR que el precio de entrada")
                        continue
                    
                    print(f"🎯 Setting TP: {symbol} at ${price_str} ({tp_percent}% profit para SHORT)")
                    
                    # CORRECCIÓN: Place TP order sin positionIdx (One-Way Mode)
                    try:
                        tp_result = self.client.place_order(
                            category="linear",
                            symbol=symbol,
                            side=tp_side,
                            orderType="Limit",
                            qty=qty,
                            price=price_str,
                            timeInForce="GTC",
                            reduceOnly=True
                        )
                        
                        if tp_result['retCode'] == 0:
                            # ⚠️ Copy trading service deshabilitado en modo independiente
                            # Solo detección de señales, no ejecución de trades
                            
                            tp_id = tp_result.get('result', {}).get('orderId', 'N/A')
                            print(f"✅ TAKE PROFIT SET SUCCESSFULLY:")
                            print(f"   🎯 Symbol: {symbol}")
                            print(f"   📈 TP Price: ${price_str} ({tp_percent}% profit)")
                            print(f"   🆔 TP Order ID: {tp_id}")
                            return True
                        else:
                            print(f"⚠️ TP order failed with code {tp_result['retCode']}: {tp_result.get('retMsg', 'Unknown error')}")
                            continue
                            
                    except Exception as e:
                        error_str = str(e)
                        # Skip si es error de positionIdx o posición no existente
                        if "10001" in error_str or "110017" in error_str or "position idx" in error_str:
                            print(f"⚠️ PositionIdx/Position error for {tp_percent}%: {e}")
                            continue
                        else:
                            print(f"⚠️ TP order exception {tp_percent}%: {e}")
                            continue
                        
                except Exception as e:
                    print(f"⚠️ Error setting take profit {tp_percent}%: {e}")
                    continue
            
            print(f"❌ Failed to set take profit for {symbol}")
            return False
            
        except Exception as e:
            print(f"❌ Error in take profit setup: {e}")
            return False
    
    def _set_stop_loss(self, symbol, entry_price, qty, instrument_info):
        """Set stop loss automático para SHORT positions - NUEVO PARA EVITAR PÉRDIDAS"""
        try:
            print(f"🛑 Setting Stop Loss for SHORT position: {symbol}")
            
            # First, check if position actually exists
            try:
                positions = self.client.get_positions(
                    category="linear",
                    symbol=symbol
                )
                
                if positions['retCode'] != 0:
                    print(f"⚠️ Error getting positions for {symbol}: {positions}")
                    return False
                
                # Check if there's an active position
                has_position = False
                for position in positions['result']['list']:
                    if float(position['size']) > 0:
                        has_position = True
                        break
                
                if not has_position:
                    print(f"⚠️ No active position found for {symbol}, skipping stop loss")
                    return False
                    
            except Exception as e:
                print(f"⚠️ Error checking positions for {symbol}: {e}")
                return False
            
            # Use configured SL percentage with fallbacks
            sl_percentages = [self.config["stop_loss_percentage"], 
                            self.config["stop_loss_percentage"] + 0.1, 
                            self.config["stop_loss_percentage"] + 0.2]
            
            for sl_percent in sl_percentages:
                try:
                    # Para SHORT: SL cuando el precio SUBE (loss)
                    stop_loss_price = entry_price * (1 + sl_percent / 100)
                    sl_side = "Buy"  # Para cerrar SHORT necesitamos BUY
                    
                    # Format price según tickSize
                    price_step = float(instrument_info['tickSize'])
                    
                    if price_step >= 1:
                        price_decimals = 0
                    else:
                        tick_str = f"{price_step:.10f}".rstrip('0')
                        if '.' in tick_str:
                            price_decimals = len(tick_str.split('.')[1])
                        else:
                            price_decimals = 0
                    
                    stop_loss_price = round(stop_loss_price / price_step) * price_step
                    
                    if price_decimals == 0:
                        price_str = str(int(stop_loss_price))
                    else:
                        price_str = f"{stop_loss_price:.{price_decimals}f}"
                    
                    if stop_loss_price <= 0:
                        print(f"⚠️ Stop loss price invalid: {stop_loss_price}")
                        continue
                    
                    # Verificar que el SL sea correcto para SHORT
                    if stop_loss_price <= entry_price:
                        print(f"❌ ERROR: SL ({stop_loss_price}) <= Entry Price ({entry_price}) para SHORT")
                        print(f"   Para SHORT, el SL debe ser MAYOR que el precio de entrada")
                        continue
                    
                    print(f"🛑 Setting SL: {symbol} at ${price_str} (-{sl_percent}% loss para SHORT)")
                    
                    # Place stop loss order
                    try:
                        sl_result = self.client.place_order(
                            category="linear",
                            symbol=symbol,
                            side=sl_side,
                            orderType="Limit",
                            qty=qty,
                            price=price_str,
                            timeInForce="GTC",
                            reduceOnly=True
                        )
                    except Exception as e:
                        if "10001" in str(e) or "110017" in str(e) or "position idx not match" in str(e):
                            print(f"⚠️ PositionIdx error {sl_percent}%: {e}")
                            continue
                        else:
                            raise e
                    
                    if sl_result['retCode'] == 0:
                        sl_id = sl_result.get('result', {}).get('orderId', 'N/A')
                        print(f"✅ STOP LOSS SET SUCCESSFULLY:")
                        print(f"   🛑 Symbol: {symbol}")
                        print(f"   📉 SL Price: ${price_str} ({sl_percent}% loss)")
                        print(f"   🆔 SL Order ID: {sl_id}")
                        return True
                    else:
                        print(f"⚠️ SL order failed: {sl_result}")
                        continue
                        
                except Exception as e:
                    print(f"⚠️ Error setting stop loss {sl_percent}%: {e}")
                    continue
            
            print(f"❌ Failed to set stop loss for {symbol}")
            return False
            
        except Exception as e:
            print(f"❌ Error in stop loss setup: {e}")
            return False
    
    def _send_telegram_opening_notification(self, symbol, side, price, qty, leverage, order_value_usdt, order_id):
        """Send Telegram notification when order is opened"""
        try:
            # Telegram deshabilitado en modo independiente
            # from config_local import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
            # import requests
            return  # Deshabilitado
            
            # Calcular TP y SL con nuevos porcentajes
            if side == "SHORT":
                tp_price = price * (1 - self.config["take_profit_percentage"] / 100)  # TP: 0.8% profit
                sl_price = price * (1 + self.config["stop_loss_percentage"] / 100)   # SL: 0.6% loss
                side_emoji = "🔻"
                side_text = "SHORT"
            else:
                tp_price = price * (1 + self.config["take_profit_percentage"] / 100)  # TP: 0.8% profit  
                sl_price = price * (1 - self.config["stop_loss_percentage"] / 100)   # SL: 0.6% loss
                side_emoji = "🔼"
                side_text = "LONG"
            
            message = (
                f"🚀 *¡POSICIÓN ABIERTA!*\n\n"
                f"{side_emoji} *{side_text}*\n"
                f"💰 Symbol: `{symbol}`\n"
                f"💵 Precio Entrada: `${price:.6f}`\n"
                f"📊 Cantidad: `{qty:.6f}`\n"
                f"🔥 Leverage: `{leverage}x`\n"
                f"💎 Valor Orden: `${order_value_usdt}` USDT\n\n"
                f"*🎯 TAKE PROFIT:* `${tp_price:.6f}`\n"
                f"*🛑 STOP LOSS:* `${sl_price:.6f}`\n"
                f"*📋 Order ID:* `{order_id}`\n\n"
                f"⏰ *{datetime.datetime.now().strftime('%d-%m-%Y %H:%M:%S')}*"
            )
            
            self._send_telegram_message(message)
            
        except Exception as e:
            print(f"⚠️ Error sending Telegram notification: {e}")
    
    def _send_telegram_closing_notification(self, symbol, side, entry_price, exit_price, qty, pnl_percent, order_id):
        """Send Telegram notification when position is closed"""
        try:
            from config_local import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
            
            side_emoji = "🔻" if side == "SHORT" else "🔼"
            profit_emoji = "✅" if pnl_percent > 0 else "❌"
            
            message = (
                f"{profit_emoji} *¡POSICIÓN CERRADA!*\n\n"
                f"{side_emoji} *{side}*\n"
                f"💰 Symbol: `{symbol}`\n"
                f"📥 Precio Entrada: `${entry_price:.6f}`\n"
                f"📤 Precio Salida: `${exit_price:.6f}`\n"
                f"📊 Cantidad: `{qty:.6f}`\n\n"
                f"*💹 P&L:* `{pnl_percent:+.2f}%` {'💰' if pnl_percent > 0 else '💸'}\n"
                f"*📋 Order ID:* `{order_id}`\n\n"
                f"⏰ *{datetime.datetime.now().strftime('%d-%m-%Y %H:%M:%S')}*"
            )
            
            self._send_telegram_message(message)
            
        except Exception as e:
            print(f"⚠️ Error sending Telegram closing notification: {e}")
    
    def _send_telegram_message(self, message):
        """Send message to Telegram"""
        try:
            from config_local import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
            import requests
            if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
                return
            
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            data = {
                'chat_id': TELEGRAM_CHAT_ID,
                'text': message,
                'parse_mode': 'Markdown'
            }
            
            response = requests.post(url, data=data, timeout=10)
            if response.status_code == 200:
                print(f"📡 Telegram notification sent")
            else:
                print(f"⚠️ Telegram API error: {response.status_code}")
                
        except Exception as e:
            print(f"⚠️ Error sending Telegram message: {e}")
    
    def _has_open_positions(self) -> bool:
        """
        Verificar rápidamente si se alcanzó el máximo de posiciones abiertas
        Usa BD local para respuesta rápida (no API)
        
        Returns:
            True si se alcanzó el máximo de posiciones (debe pausar), False si hay espacio para más
        """
        try:
            max_positions = self.config["max_open_positions"]
            
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False, timeout=5.0)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT COUNT(*) FROM active_positions WHERE status = 'OPEN'
            """)
            count = cursor.fetchone()[0]
            
            conn.close()
            
            # Retornar True solo si se alcanzó el MÁXIMO (debe pausar)
            # Retornar False si hay espacio para más posiciones
            has_reached_max = count >= max_positions
            
            if has_reached_max:
                # Obtener símbolos de las posiciones abiertas
                conn = sqlite3.connect(self.local_db_path, check_same_thread=False, timeout=5.0)
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT symbol FROM active_positions WHERE status = 'OPEN'
                """)
                results = cursor.fetchall()
                conn.close()
                
                if results:
                    symbols = [r[0] for r in results]
                    print(f"⏸️  Máximo de posiciones alcanzado ({count}/{max_positions}): {', '.join(symbols)} - Pausando análisis de pares")
            
            return has_reached_max
            
        except Exception as e:
            print(f"⚠️ Error verificando posiciones abiertas: {e}")
            # En caso de error, asumir que NO hay posición (para no bloquear)
            return False
    
    def monitor_loop(self):
        """Main monitoring loop (optimized for SHORT detection)"""
        print(f"🚀 {self.name} monitoring started - SHORT signals only")
        print(f"   💡 Optimización: Si se alcanza el máximo de posiciones ({self.config['max_open_positions']}), pausará análisis hasta que se cierre alguna")
        
        self.active_monitoring = True
        consecutive_position_checks = 0
        
        while self.active_monitoring:
            try:
                scan_start = time.time()
                
                # ====================================================================
                # 🔒 VERIFICACIÓN: ¿Se alcanzó el máximo de posiciones?
                # ====================================================================
                has_reached_max = self._has_open_positions()
                
                if has_reached_max:
                    # Se alcanzó el máximo → NO analizar pares, solo monitorear
                    consecutive_position_checks += 1
                    
                    # Mostrar mensaje cada 10 ciclos (para no saturar logs)
                    if consecutive_position_checks == 1 or consecutive_position_checks % 10 == 0:
                        print(f"⏸️  Máximo de posiciones alcanzado - Pausando análisis de pares (ciclo {consecutive_position_checks})")
                        print(f"   📊 Monitoreando posiciones... Esperando cierre para volver a analizar")
                    
                    # Sincronizar posición con Bybit (verificar si se cerró)
                    try:
                        positions = self.client.get_positions(
                            category="linear",
                            settleCoin="USDT"
                        )
                        
                        if positions['retCode'] == 0:
                            exchange_open_symbols = set()
                            for position in positions['result']['list']:
                                size = float(position['size'])
                                if size > 0:
                                    exchange_open_symbols.add(position['symbol'])
                            
                            # Sincronizar (esto cerrará posiciones que ya no existen en Bybit)
                            self._sync_active_positions(exchange_open_symbols)
                            
                            # Verificar nuevamente después de sincronizar
                            if not self._has_open_positions():
                                print(f"✅ Posición cerrada detectada - Reanudando análisis de pares")
                                consecutive_position_checks = 0
                        else:
                            print(f"⚠️ Error verificando posiciones en Bybit: {positions['retMsg']}")
                    except Exception as sync_error:
                        print(f"⚠️ Error sincronizando posiciones: {sync_error}")
                    
                    # Esperar intervalo MÁS LARGO cuando hay posición abierta (ahorra recursos)
                    # Usar check_interval * 2 para no saturar la API
                    wait_time = self.config["check_interval"] * 2
                    time.sleep(wait_time)
                    
                else:
                    # NO hay posición abierta → Analizar pares normalmente
                    consecutive_position_checks = 0
                    
                    print(f"🔍 Analizando pares para detectar señales SHORT...")
                    
                    # Simulate market data fetch (replace with real API calls)
                    market_data = self.fetch_market_data()
                    
                    # Detect SHORT signals only
                    detected_signals = self.detect_short_signals(market_data)
                    
                    # Send signals to executor terminal
                    # IMPORTANTE: Procesar solo UNA señal a la vez para evitar múltiples posiciones
                    if detected_signals:
                        # Ordenar por pump_score (mejor señal primero)
                        sorted_signals = sorted(detected_signals, key=lambda x: x.get('pump_score', 0), reverse=True)
                        
                        print(f"🎯 Se detectaron {len(sorted_signals)} señal(es) en este ciclo")
                        print(f"   📋 Intentando procesar en orden de mejor a peor score...")
                        
                        # Intentar procesar todas las señales en orden hasta que una sea aprobada
                        signal_processed = False
                        for idx, signal in enumerate(sorted_signals, 1):
                            print(f"\n{'─'*60}")
                            print(f"🔍 Procesando señal #{idx}/{len(sorted_signals)}: {signal['symbol']} (Score: {signal.get('pump_score', 0):.1f})")
                            print(f"{'─'*60}")
                            
                            # Intentar procesar esta señal
                            result = self.send_signal_to_executor(signal)
                            
                            if result:
                                # Señal procesada exitosamente (aprobada y ejecutada, o aprobada en modo detección)
                                print(f"✅ Señal #{idx} procesada exitosamente: {signal['symbol']}")
                                signal_processed = True
                                break  # Salir del loop, no procesar más señales en este ciclo
                            else:
                                # Señal rechazada (por filtro fixed, funding rate, cooldown, etc.)
                                print(f"❌ Señal #{idx} rechazada: {signal['symbol']}")
                                print(f"   💡 Continuando con siguiente señal...")
                        
                        if not signal_processed:
                            print(f"\n{'='*60}")
                            print(f"⚠️ TODAS LAS SEÑALES RECHAZADAS ({len(sorted_signals)} señales intentadas)")
                            print(f"{'='*60}\n")
                    else:
                        print(f"📋 No se detectaron señales válidas en este ciclo")
                
                # Update terminal state
                self.update_terminal_state(scan_start)
                
                # Wait for next scan (solo si NO se alcanzó el máximo de posiciones)
                # Nota: Si se alcanzó el máximo, ya se hizo sleep dentro del bloque if has_reached_max
                if not has_reached_max:
                    time.sleep(self.config["check_interval"])
                
            except Exception as e:
                print(f"❌ Error in monitoring loop: {e}")
                import traceback
                traceback.print_exc()
                time.sleep(5)
    
    def get_futures_symbols(self):
        """Get all available futures trading pairs - REAL DATA"""
        for _ in range(MAX_RETRIES):
            try:
                # Get all linear perpetual futures (USDT) - REAL BYBIT API
                instruments = self.client.get_instruments_info(
                    category="linear",
                    status="Trading"
                )
                futures_symbols = [item['symbol'] for item in instruments['result']['list'] if item['symbol'].endswith('USDT')]
                return futures_symbols
            except Exception as e:
                print(f"⚠️ Error getting futures symbols: {e}. Retrying...")
                time.sleep(RETRY_DELAY)
        return []

    def get_futures_tickers(self) -> Dict[str, Any]:
        """Get REAL 24h data from Bybit Futures"""
        for _ in range(MAX_RETRIES):
            try:
                futures_symbols = self.get_futures_symbols()
                tickers = self.client.get_tickers(category="linear")
                ticker_data = {}
                for ticker in tickers['result']['list']:
                    if ticker['symbol'] in futures_symbols:
                        ticker_data[ticker['symbol']] = {
                            "volume": float(ticker['volume24h']) * float(ticker['lastPrice']),
                            "price": float(ticker['lastPrice']),
                            "change_24h": float(ticker.get('price24hPcnt', '0')) * 100
                        }
                print(f"📊 Obtenidos datos REALES de {len(ticker_data)} pares USDT de futuros")
                return ticker_data
            except Exception as e:
                print(f"⚠️ Error fetching Bybit Futures data: {e}. Retrying...")
                time.sleep(RETRY_DELAY)
        return {}
    
    def fetch_market_data(self) -> Dict[str, Any]:
        """Fetch REAL market data from Bybit - Optimized for PANTERPAMP"""
        return self.get_futures_tickers()
    
    def update_terminal_state(self, scan_start_time: float):
        """Update terminal state in local database"""
        try:
            scan_time_ms = (time.time() - scan_start_time) * 1000
            self.last_scan_time = datetime.datetime.now()
            
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            cursor.execute("""
                INSERT OR REPLACE INTO terminal_state 
                (id, terminal_name, last_scan_time, signals_detected, uptime_hours, avg_scan_time_ms)
                VALUES (1, ?, ?, ?, ?, ?)
            """, (
                self.name,
                self.last_scan_time.isoformat(),
                self.signals_detected,
                0,  # Calculate uptime
                scan_time_ms
            ))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            print(f"⚠️ Error updating terminal state: {e}")
    
    def get_terminal_status(self) -> Dict[str, Any]:
        """Get current terminal status"""
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            # Verificar que la tabla existe
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='terminal_state'")
            if not cursor.fetchone():
                # Crear tabla si no existe
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS terminal_state (
                        id INTEGER PRIMARY KEY,
                        status TEXT DEFAULT 'STOPPED',
                        last_update TEXT
                    )
                """)
                cursor.execute("INSERT OR IGNORE INTO terminal_state (id, status) VALUES (1, 'RUNNING')")
            
            cursor.execute("SELECT * FROM terminal_state WHERE id = 1")
            state = cursor.fetchone()
            
            # Verificar que la tabla de señales existe
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='detected_signals'")
            if not cursor.fetchone():
                # Crear tabla si no existe
                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS detected_signals (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        symbol TEXT,
                        signal_time TEXT,
                        signal_type TEXT,
                        price REAL,
                        volume_change REAL,
                        price_change REAL,
                        strategy TEXT
                    )
                """)
            
            cursor.execute("SELECT COUNT(*) FROM detected_signals WHERE DATE(signal_time) = DATE('now')")
            signals_today = cursor.fetchone()[0]
            
            conn.commit()
            conn.close()
            
            return {
                "terminal": self.name,
                "strategy": self.strategy,
                "status": "RUNNING" if self.active_monitoring else "STOPPED",
                "last_scan": self.last_scan_time.isoformat() if self.last_scan_time else None,
                "signals_detected_total": self.signals_detected,
                "signals_today": signals_today,
                "config": self.config
            }
            
        except Exception as e:
            print(f"⚠️ Error getting status: {e}")
            return {"error": str(e)}
    
    def _check_cooldown(self, symbol):
        """Check if symbol is in cooldown period - COPIADO DE master_trading_bot.py"""
        conn = None
        try:
            conn = sqlite3.connect(self.local_db_path, check_same_thread=False)
            cursor = conn.cursor()
            
            # Get last trade time for this symbol
            cursor.execute("""
                SELECT signal_time FROM detected_signals 
                WHERE symbol = ? AND sent_to_executor = 1
                ORDER BY signal_time DESC LIMIT 1
            """, (symbol,))
            
            result = cursor.fetchone()
            
            if result is None:
                # No previous trades found
                return False
            
            last_trade_time = datetime.datetime.fromisoformat(result[0])
            current_time = datetime.datetime.now()
            
            # Calculate hours since last trade
            hours_since_last_trade = (current_time - last_trade_time).total_seconds() / 3600
            
            cooldown_hours = self.config["pair_cooldown_hours"]
            
            if hours_since_last_trade < cooldown_hours:
                remaining_hours = cooldown_hours - hours_since_last_trade
                print(f"⏰ {symbol} COOLDOWN: {remaining_hours:.1f}h remaining (last trade: {hours_since_last_trade:.1f}h ago)")
                return True
            
            return False
            
        except Exception as e:
            print(f"⚠️ Error checking cooldown for {symbol}: {e}")
            return False
        finally:
            if conn is not None:
                conn.close()

    def _sync_positions_on_startup(self):
        """Sincronizar posiciones al iniciar el script - verificar si operaciones cerradas"""
        try:
            print(f"\n{'='*60}")
            print(f"🔄 SINCRONIZANDO POSICIONES AL INICIAR...")
            print(f"{'='*60}")
            
            # Obtener posiciones REALES de Bybit
            positions = self.client.get_positions(
                category="linear",
                settleCoin="USDT"
            )
            
            if positions['retCode'] != 0:
                print(f"⚠️ Error obteniendo posiciones de Bybit: {positions}")
                # Manejo especial para API key expirada
                if positions.get('retCode') == 33004:
                    print(f"❌ API KEY EXPIRADA - Deteniendo bot...")
                    self.active_monitoring = False
                    return
                return
            
            exchange_open_symbols = set()
            for position in positions['result']['list']:
                size = float(position['size'])
                if size > 0:
                    exchange_open_symbols.add(position['symbol'])
            
            # Sincronizar con base de datos local
            tracked_symbols = self._sync_active_positions(exchange_open_symbols)
            
            print(f"📊 Estado de posiciones:")
            print(f"   🔍 Posiciones abiertas en Bybit: {len(exchange_open_symbols)}")
            if exchange_open_symbols:
                print(f"   📋 Símbolos: {', '.join(sorted(exchange_open_symbols))}")
            print(f"   🗂️ Posiciones rastreadas por terminal: {len(tracked_symbols)}/{self.config['max_open_positions']}")
            if tracked_symbols:
                print(f"   📋 Símbolos rastreados: {', '.join(sorted(tracked_symbols))}")
            
            # Verificar posiciones cerradas
            if tracked_symbols:
                closed_symbols = sorted(tracked_symbols - exchange_open_symbols)
                if closed_symbols:
                    print(f"   ✅ {len(closed_symbols)} posición(es) cerrada(s): {', '.join(closed_symbols)}")
            
            print(f"{'='*60}\n")
            
        except Exception as e:
            print(f"⚠️ Error sincronizando posiciones al iniciar: {e}")
            import traceback
            traceback.print_exc()
    
    def start(self):
        """Start terminal"""
        print(f"🚀 Starting {self.name}")
        
        # 🔄 SINCRONIZAR POSICIONES AL INICIAR
        self._sync_positions_on_startup()
        
        # Modo independiente - solo detección de señales (no copy trading)
        threading.Thread(target=self.monitor_loop, daemon=True).start()
        
    
    def stop(self):
        """Stop terminal"""
        print(f"🛑 Stopping {self.name}")
        self.active_monitoring = False
    
    def __del__(self):
        """Cleanup"""
        self.stop()

def main():
    """Main function for independent terminal"""
    print("="*60)
    print("🎯 TERMINAL PANTERPAMP - SHORT SIGNAL DETECTION")
    print("="*60)
    
    terminal = TerminalPanterPamp()
    
    try:
        terminal.start()
        
        # Keep alive
        while True:
            time.sleep(10)
            status = terminal.get_terminal_status()
            
            # Manejar caso cuando hay error en status
            if 'error' in status:
                print(f"⚠️ Error getting status: {status['error']}")
            else:
                terminal_name = status.get('terminal', 'TERMINAL_PANTER_PAMP')
                signals_today = status.get('signals_today', 0)
                print(f"📊 {terminal_name}: {signals_today} signals today")
            
    except KeyboardInterrupt:
        print("\n🛑 Stopping terminal...")
        terminal.stop()

if __name__ == "__main__":
    main()