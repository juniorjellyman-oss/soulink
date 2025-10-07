import json
import random
import datetime
from flask import Flask, render_template, request, jsonify, session
from collections import defaultdict
import os
import re
# --- AÑADE ESTA NUEVA SECCIÓN DEBAJO DE TUS OTRAS FUNCIONES ---
from phonemizer import phonemize
from phonemizer.backend import EspeakBackend

# Configura el backend una sola vez para mejorar el rendimiento
# Esto asume que tienes espeak-ng instalado
try:
    backend = EspeakBackend(language='es', with_stress=True)
except Exception as e:
    print(f"ADVERTENCIA: No se pudo cargar el backend de Espeak. El lip-sync no funcionará. Error: {e}")
    backend = None

def generar_datos_lipsync(texto):
    """
    Convierte un texto en una lista de fonemas y su duración estimada para lip-sync.
    Devuelve una lista de diccionarios, ej: [{'fonema': 'o', 'duracion': 0.12}, ...]
    """
    if not backend:
        return []

    # Mapeo simple de fonemas a visemas (formas de boca)
    # Puedes hacer este mapeo tan complejo como quieras
    viseme_map = {
        # Vocales
        'a': 'A', 'e': 'E', 'i': 'I', 'o': 'O', 'u': 'U',
        # Consonantes bilabiales
        'p': 'M', 'b': 'M', 'm': 'M',
        # Consonantes labiodentales
        'f': 'F', 'v': 'F',
        # ... otros mapeos para 'L', 'S', 'T', 'K', etc.
        # Por defecto, usamos una forma neutral o cerrada
        'default': 'neutral'
    }

    try:
        # 1. Obtener fonemas del texto
        # El formato 'ipa' es el Alfabeto Fonético Internacional
        fonemas_texto = phonemize(texto, backend=backend, language='es', strip=True)
        
        # Limpiamos caracteres que no son fonemas (ej. espacios, acentos)
        fonemas_limpios = [p for p in fonemas_texto if p in 'aãeẽiĩoõuũpbmnfvszʃʒtdθðlʎrkɾɣxɡ' or p.isalpha()]

        # 2. Estimar duración y asignar visema
        duracion_por_fonema = 0.12  # segundos (ajusta este valor)
        datos_animacion = []
        for fonema_char in fonemas_limpios:
            # Simplificamos el fonema para el mapeo (ej. 'ã' -> 'a')
            base_fonema = fonema_char[0] 
            visema = viseme_map.get(base_fonema, viseme_map['default'])
            datos_animacion.append({'visema': visema, 'duracion': duracion_por_fonema})

        return datos_animacion
    except Exception as e:
        print(f"Error generando datos de lip-sync: {e}")
        return []

app = Flask(__name__)
app.secret_key = 'tu_clave_secreta_aqui_cambiala_por_algo_seguro_y_largo_para_produccion_REAL'

# --- CARGA DE LA BASE DE CONOCIMIENTOS ---
def load_knowledge_base():
    knowledge_base = {
        "greetings": [],
        "farewells": [],
        "categories": {},
        "fallback_responses": []
    }
    base_dir = os.path.dirname(os.path.abspath(__file__))
    json_files = [f for f in os.listdir(base_dir) if f.endswith('.json')]

    print(f"Archivos JSON encontrados en {base_dir}: {json_files}")

    for filename in json_files:
        filepath = os.path.join(base_dir, filename)
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                print(f"Cargando {filename}...")

            if filename == 'mensajes_predeterminados_bot.json':
                if "saludos" in data and "mensajes" in data["saludos"]:
                    knowledge_base["greetings"] = data["saludos"]["mensajes"]
                if "despedidas" in data and "mensajes" in data["despedidas"]:
                    knowledge_base["farewells"] = data["despedidas"]["mensajes"]
                if "respuestas_por_defecto" in data and "mensajes" in data["respuestas_por_defecto"]:
                    knowledge_base["fallback_responses"] = data["respuestas_por_defecto"]["mensajes"]

                # Cargar keywords y palabras_clave de los predeterminados para la detección
                for key in ["saludos", "despedidas", "continuar_tema", "tecnicas_calma", "celebrar_logros", "confirmacion_positiva", "confirmacion_negativa", "cambio_tema"]: # Añadir "confirmacion_positiva", "confirmacion_negativa", "cambio_tema"
                    if key in data:
                        knowledge_base["categories"][key] = {
                            "keywords": [k.lower() for k in data[key].get("keywords", [])],
                            "palabras_clave": [pk.lower() for pk in data[key].get("palabras_clave", [])],
                            "respuestas_bot": data[key].get("mensajes", []) # Se mantiene para compatibilidad, aunque para confirmación/cambio no siempre se usa directamente
                        }

            elif "categoria" in data:
                category_name_raw = data["categoria"]
                category_name = category_name_raw.replace(" ", "_").lower()
                knowledge_base["categories"][category_name] = {
                    "keywords": [k.lower() for k in data.get("keywords", [])],
                    "palabras_clave": [pk.lower() for pk in data.get("palabras_clave", [])],
                    "respuestas_iniciales": data.get("respuestas_iniciales", []), # Nueva clave
                    "respuestas_practicas": data.get("respuestas_practicas", [])  # Nueva clave
                }
                print(f"Categoría '{category_name_raw}' cargada con {len(knowledge_base['categories'][category_name].get('respuestas_iniciales', []))} respuestas iniciales y {len(knowledge_base['categories'][category_name].get('respuestas_practicas', []))} respuestas prácticas.")

        except FileNotFoundError:
            print(f"Error: No se encontró el archivo '{filename}' en la ruta: {filepath}")
        except json.JSONDecodeError as e:
            print(f"Error: El archivo '{filename}' no tiene un formato JSON válido. Detalle: {e}")
        except Exception as e:
            print(f"Ocurrió un error inesperado al cargar el archivo '{filename}': {e}")

    if not knowledge_base["fallback_responses"]:
        knowledge_base["fallback_responses"] = ["Lo siento, no estoy seguro de cómo responder a eso. ¿Podrías reformularlo?", "Hmm, no estoy seguro de haberte entendido. ¿Puedes darme más detalles?", "Estoy aquí para escucharte, pero necesito un poco más de claridad. ¿Qué tienes en mente?"]
        print("Advertencia: Las respuestas por defecto estaban vacías, se han cargado respuestas predeterminadas.")

    print(f"Base de conocimientos cargada. Total de categorías: {len(knowledge_base['categories'])}")
    return knowledge_base

KNOWLEDGE_BASE = load_knowledge_base()

# --- FUNCIONES DE PROCESAMIENTO DEL LENGUAJE ---
def analyze_sentiment(text):
    text_lower = text.lower()
    positive_keywords = ["bien", "feliz", "contento", "genial", "excelente", "mejor", "positivo", "logro", "gracias", "superar", "éxito", "orgullo", "avanzar", "sí", "claro", "me gusta", "quiero", "ayuda", "dime"] # Añadidos para detección de confirmación
    negative_keywords = ["mal", "triste", "enojado", "ansioso", "miedo", "culpa", "solo", "preocupado", "estrés", "difícil", "no puedo", "rendirse", "vacío", "problema", "decepción", "abandono", "celos", "inseguro", "presión", "fracaso", "no", "no quiero", "basta", "otro tema"] # Añadidos para detección de negación/cambio

    if any(keyword in text_lower for keyword in positive_keywords):
        return "positivo"
    elif any(keyword in text_lower for keyword in negative_keywords):
        return "negativo"
    else:
        return "neutral"

def check_keyword_match(user_input_lower, data):
    """
    Verifica si el input del usuario coincide con alguna keyword o palabra_clave en los datos proporcionados.
    """
    return any(re.search(r'\b' + re.escape(k) + r'\b', user_input_lower) for k in data.get("keywords", [])) or \
           any(re.search(r'\b' + re.escape(pk) + r'\b', user_input_lower) for pk in data.get("palabras_clave", []))

@app.route('/get_response', methods=['POST'])
def get_bot_response_route():
    user_input = request.json.get('message')

    # ... (toda tu lógica de sesión y stats se queda igual) ...
    if 'stats' not in session:
        session['stats'] = {
            'total_interactions': 0,
            'mood_distribution': {'positivo': 0, 'negativo': 0, 'neutral': 0},
            'preferred_topics': [],
            'current_emotional_state': 'neutral',
            'last_interaction_time': None
        }
    if not isinstance(session['stats']['mood_distribution'], dict):
        session['stats']['mood_distribution'] = dict(session['stats']['mood_distribution'])
    
    # Obtienes la respuesta de texto como antes
    response_text, category = get_bot_response(user_input)

    # --- NUEVA LÍNEA ---
    # Generas los datos para la animación a partir de la respuesta de texto
    lip_sync_data = generar_datos_lipsync(response_text)
    # --- FIN DE LA NUEVA LÍNEA ---

    # ... (toda tu lógica de análisis de sentimiento y actualización de stats se queda igual) ...
    sentiment = analyze_sentiment(user_input)
    session['stats']['total_interactions'] += 1
    session['stats']['mood_distribution'][sentiment] += 1
    # ... etc ...
    
    session.modified = True

    stats_for_json = {
        **session['stats'],
        'preferred_topics': list(session['stats']['preferred_topics'])
    }
    
    # --- RESPUESTA MODIFICADA ---
    # Ahora devuelves un objeto más completo
    return jsonify({
        'bot_response': response_text,       # El texto que debe decir
        'lip_sync_data': lip_sync_data,     # Las instrucciones para la boca
        'emotional_state': sentiment,       # El sentimiento detectado
        'stats': stats_for_json             # Las estadísticas
    })


# --- RUTAS DE LA APLICACIÓN ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/get_response', methods=['POST'])
def get_bot_response_route():
    user_input = request.json.get('message')

    if 'stats' not in session:
        session['stats'] = {
            'total_interactions': 0,
            'mood_distribution': {'positivo': 0, 'negativo': 0, 'neutral': 0},
            'preferred_topics': [],
            'current_emotional_state': 'neutral',
            'last_interaction_time': None
        }
    if not isinstance(session['stats']['mood_distribution'], dict):
        session['stats']['mood_distribution'] = dict(session['stats']['mood_distribution'])

    response, category = get_bot_response(user_input)

    sentiment = analyze_sentiment(user_input)
    session['stats']['total_interactions'] += 1
    session['stats']['mood_distribution'][sentiment] += 1
    session['stats']['current_emotional_state'] = sentiment
    session['stats']['last_interaction_time'] = datetime.datetime.now().isoformat()

    # Actualizar temas preferidos solo si es una categoría emocional principal
    if category not in ['farewells', 'greetings', 'fallback', 'confirmacion_positiva', 'confirmacion_negativa', 'cambio_tema', 'neutral_response']:
        display_category_name = ' '.join(word.capitalize() for word in category.split('_'))
        if display_category_name not in session['stats']['preferred_topics']:
            session['stats']['preferred_topics'].append(display_category_name)

    session.modified = True

    stats_for_json = {
        **session['stats'],
        'preferred_topics': list(session['stats']['preferred_topics'])
    }

    return jsonify({
        'bot_response': response,
        'emotional_state': sentiment,
        'stats': stats_for_json
    })

@app.route('/reset_session', methods=['POST'])
def reset_session_route():
    session.clear()
    return jsonify({'message': 'Session reset successfully'})

if __name__ == '__main__':
    app.run(debug=True)