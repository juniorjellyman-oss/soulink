from flask import Flask, render_template, request, jsonify, session
import os
import json
import random
import re
import datetime
from collections import defaultdict
from threading import Lock
import gc

# Importaciones para ctransformers
try:
    from ctransformers import AutoModelForCausalLM
except ImportError:
    print("Instala ctransformers: pip install ctransformers")

app = Flask(__name__)
app.secret_key = 'tu_clave_secreta_aqui_cambiala_por_algo_seguro_y_largo_para_produccion_REAL'

# =============================================================================
# DETECCIÓN AUTOMÁTICA DEL MODELO - CORREGIDO
# =============================================================================

def find_model_file():
    """Busca automáticamente el archivo del modelo en el directorio actual"""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    print(f"🔍 Buscando modelos en: {current_dir}")
    
    # Listar todos los archivos .gguf
    gguf_files = [f for f in os.listdir(current_dir) if f.endswith('.gguf')]
    print(f"📁 Archivos GGUF encontrados: {gguf_files}")
    
    if gguf_files:
        # Tomar el primer archivo GGUF encontrado
        model_file = gguf_files[0]
        print(f"✅ Usando modelo: {model_file}")
        return model_file
    else:
        print("❌ No se encontraron archivos .gguf en el directorio")
        return None

# Buscar el modelo automáticamente
MODEL_FILE = find_model_file()
llm = None
model_lock = Lock()

def load_mistral_model():
    """Carga el modelo Mistral usando ctransformers"""
    global llm
    
    if MODEL_FILE is None:
        print("❌ No se pudo encontrar ningún archivo de modelo")
        return
    
    try:
        model_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), MODEL_FILE)
        
        if os.path.exists(model_path):
            print(f"🚀 Cargando modelo desde: {model_path}")
            
            llm = AutoModelForCausalLM.from_pretrained(
                model_path,
                model_type="mistral",
                gpu_layers=0,  # 0 para CPU, aumenta si tienes GPU
                threads=4,     # Número de hilos para CPU
                context_length=2048,  # Reducido para mejor rendimiento
                max_new_tokens=150,
                temperature=0.7,
                repetition_penalty=1.1
            )
            print("✅ Modelo Mistral cargado exitosamente con ctransformers")
        else:
            print(f"❌ El archivo del modelo no existe en: {model_path}")
            # Mostrar contenido del directorio para debug
            current_dir = os.path.dirname(os.path.abspath(__file__))
            files = os.listdir(current_dir)
            print(f"📂 Archivos en el directorio: {files}")
            
    except Exception as e:
        print(f"❌ Error cargando el modelo: {e}")
        print("💡 Sugerencias:")
        print("1. Verifica que el archivo .gguf esté en la misma carpeta que app.py")
        print("2. Asegúrate de que el archivo no esté corrupto")
        print("3. Verifica que tengas permisos de lectura")

# Cargar el modelo al iniciar
load_mistral_model()

# =============================================================================
# RESTORED DEL CÓDIGO ANTERIOR (sin cambios)
# =============================================================================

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
                    knowledge_base["categories"]["greetings"] = {
                        "keywords": [k.lower() for k in data["saludos"].get("keywords", [])],
                        "palabras_clave": [pk.lower() for pk in data["saludos"].get("palabras_clave", [])],
                        "respuestas_bot": data["saludos"]["mensajes"]
                    }
                if "despedidas" in data and "mensajes" in data["despedidas"]:
                    knowledge_base["farewells"] = data["despedidas"]["mensajes"]
                    knowledge_base["categories"]["farewells"] = {
                        "keywords": [k.lower() for k in data["despedidas"].get("keywords", [])],
                        "palabras_clave": [pk.lower() for pk in data["despedidas"].get("palabras_clave", [])],
                        "respuestas_bot": data["despedidas"]["mensajes"]
                    }
                if "respuestas_por_defecto" in data and "mensajes" in data["respuestas_por_defecto"]:
                    knowledge_base["fallback_responses"] = data["respuestas_por_defecto"]["mensajes"]

                for key in ["saludos", "despedidas", "continuar_tema", "tecnicas_calma", "celebrar_logros", "confirmacion_positiva", "confirmacion_negativa", "cambio_tema"]:
                    if key in data and "keywords" in data[key] and "palabras_clave" in data[key]:
                        category_name = key.replace(" ", "_").lower()
                        knowledge_base["categories"][category_name] = {
                            "keywords": [k.lower() for k in data[key]["keywords"]],
                            "palabras_clave": [pk.lower() for pk in data[key]["palabras_clave"]]
                        }
                
                if "mensajes_calma" in data and "mensajes" in data["mensajes_calma"]:
                    knowledge_base["categories"]["mensajes_calma"] = {
                        "respuestas_bot": data["mensajes_calma"]["mensajes"]
                    }

            elif "categoria" in data:
                category_name_raw = data["categoria"]
                category_name = category_name_raw.replace(" ", "_").lower()
                knowledge_base["categories"][category_name] = {
                    "keywords": [k.lower() for k in data.get("keywords", [])],
                    "palabras_clave": [pk.lower() for pk in data.get("palabras_clave", [])],
                    "respuestas_iniciales": data.get("respuestas_iniciales", []),
                    "respuestas_practicas": data.get("respuestas_practicas", [])
                }

        except Exception as e:
            print(f"Error cargando {filename}: {e}")

    if not knowledge_base["fallback_responses"]:
        knowledge_base["fallback_responses"] = ["Lo siento, no estoy seguro de cómo responder a eso. ¿Podrías reformularlo?"]

    print(f"Base de conocimientos cargada. Total de categorías: {len(knowledge_base['categories'])}")
    return knowledge_base

KNOWLEDGE_BASE = load_knowledge_base()

# --- FUNCIONES MEJORADAS CON MISTRAL ---
def analyze_sentiment(text):
    """Análisis de sentimiento mejorado"""
    text_lower = text.lower()
    positive_keywords = ["bien", "feliz", "contento", "genial", "excelente", "mejor", "positivo", "logro", "gracias", "superar", "éxito", "orgullo", "avanzar", "sí", "claro", "me gusta", "quiero", "ayuda", "dime"]
    negative_keywords = ["mal", "triste", "enojado", "ansioso", "miedo", "culpa", "solo", "preocupado", "estrés", "difícil", "no puedo", "rendirse", "vacío", "problema", "decepción", "abandono", "celos", "inseguro", "presión", "fracaso", "no", "no quiero", "basta", "otro tema"]

    if any(keyword in text_lower for keyword in positive_keywords):
        return "positivo"
    elif any(keyword in text_lower for keyword in negative_keywords):
        return "negativo"
    else:
        return "neutral"

def check_keyword_match(user_input_lower, data):
    """Verifica coincidencia de palabras clave"""
    return any(re.search(r'\b' + re.escape(k) + r'\b', user_input_lower) for k in data.get("keywords", [])) or \
           any(re.search(r'\b' + re.escape(pk) + r'\b', user_input_lower) for pk in data.get("palabras_clave", []))

def generate_mistral_response(user_input, conversation_history, category_context=None):
    """Genera respuesta usando Mistral con ctransformers"""
    
    if llm is None:
        return "Estoy aquí para escucharte. ¿Podrías contarme más sobre lo que te preocupa?"
    
    try:
        # Construir el contexto de manera eficiente
        history_text = ""
        if conversation_history:
            recent_history = conversation_history[-2:]
            history_text = "\n".join([f"Usuario: {msg['user']}\nAsistente: {msg['bot']}" 
                                    for msg in recent_history])
        
        prompt = f"""Eres un asistente de apoyo emocional. Responde de manera breve (1-2 frases), empática y termina con una pregunta relevante.Siempre habla en español.

Contexto: {category_context or 'Apoyo emocional'}
Historial reciente:
{history_text}

Usuario: {user_input}

Asistente:"""
        
        with model_lock:
            response = llm(
                prompt,
                max_new_tokens=120,
                temperature=0.7,
                repetition_penalty=1.1,
                stop=["\n\n", "Usuario:", "###"]
            )
        
        bot_response = response.strip()
        bot_response = re.sub(r'\s+', ' ', bot_response)
        bot_response = re.sub(r'^Asistente:\s*', '', bot_response)
        
        # Asegurar pregunta final
        if not re.search(r'[¿?]\s*$', bot_response):
            questions = [
                "¿Qué piensas sobre esto?",
                "¿Podrías contarme más?",
                "¿Cómo te sientes al respecto?",
                "¿Hay algo específico que te gustaría conversar?"
            ]
            bot_response += " " + random.choice(questions)
        
        return bot_response[:300]
        
    except Exception as e:
        print(f"Error con Mistral: {e}")
        fallbacks = [
            "Entiendo lo que dices. ¿Podrías contarme más sobre cómo te sientes?",
            "Interesante punto. ¿Qué más te gustaría compartir?",
            "Comprendo. ¿Hay algo específico en lo que te gustaría que nos enfoquemos?"
        ]
        return random.choice(fallbacks)

def get_bot_response(user_input):
    """Función principal del chatbot"""
    user_input_lower = user_input.lower()
    
    conversation_history = session.get('conversation_history', [])
    
    # 1. Detección de saludos/despedidas
    greetings_data = KNOWLEDGE_BASE["categories"].get("greetings", {})
    farewells_data = KNOWLEDGE_BASE["categories"].get("farewells", {})
    
    if check_keyword_match(user_input_lower, greetings_data):
        response = random.choice(KNOWLEDGE_BASE["greetings"])
        category_matched = "greetings"
        session.update({
            'conversation_state': 0,
            'last_detected_topic': None,
            'current_topic_for_tips': None
        })
        return response, category_matched

    if check_keyword_match(user_input_lower, farewells_data):
        response = random.choice(KNOWLEDGE_BASE["farewells"])
        category_matched = "farewells"
        session.update({
            'conversation_state': 0,
            'last_detected_topic': None,
            'current_topic_for_tips': None
        })
        return response, category_matched

    # 2. Búsqueda en JSON
    current_state = session.get('conversation_state', 0)
    best_match_score = 0
    matched_category = None
    
    for category_name, data in KNOWLEDGE_BASE["categories"].items():
        if category_name in ["greetings", "farewells", "mensajes_calma"]:
            continue
            
        if check_keyword_match(user_input_lower, data):
            current_score = sum(1 for k in data.get("keywords", []) if k in user_input_lower) + \
                          sum(1 for pk in data.get("palabras_clave", []) if pk in user_input_lower)
            
            if current_score > best_match_score:
                best_match_score = current_score
                matched_category = category_name

    # 3. Decisión híbrida
    if matched_category and best_match_score >= 1:
        category_data = KNOWLEDGE_BASE["categories"][matched_category]
        
        if current_state == 0 and category_data.get("respuestas_iniciales"):
            response = random.choice(category_data["respuestas_iniciales"])
            session['conversation_state'] = 1
            session['last_detected_topic'] = matched_category
        elif current_state == 1 and category_data.get("respuestas_practicas"):
            calm_message = random.choice(KNOWLEDGE_BASE["categories"]["mensajes_calma"]["respuestas_bot"])
            practical_tip = random.choice(category_data["respuestas_practicas"])
            response = f"{calm_message} {practical_tip}"
            session['conversation_state'] = 2
            session['current_topic_for_tips'] = matched_category
        else:
            response = random.choice(category_data.get("respuestas_practicas", 
                                                     category_data.get("respuestas_iniciales", 
                                                     KNOWLEDGE_BASE["fallback_responses"])))
        
        category_matched = matched_category
        
        if not response.endswith('?'):
            response += " ¿Te gustaría que profundice más en este tema?"
        
    else:
        response = generate_mistral_response(user_input, conversation_history, matched_category)
        category_matched = "mistral_contextual"

    # 4. Actualizar historial
    conversation_history.append({
        'user': user_input,
        'bot': response,
        'timestamp': datetime.datetime.now().isoformat(),
        'category': category_matched
    })
    
    session['conversation_history'] = conversation_history[-8:]
    session.modified = True
    
    return response, category_matched

# --- RUTAS ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/get_response', methods=['POST'])
def get_bot_response_route():
    user_input = request.json.get('message', '').strip()
    
    if not user_input:
        return jsonify({'bot_response': 'Por favor, escribe un mensaje.'})

    if 'stats' not in session:
        session['stats'] = {
            'total_interactions': 0,
            'mood_distribution': {'positivo': 0, 'negativo': 0, 'neutral': 0},
            'preferred_topics': []
        }
    
    if 'conversation_history' not in session:
        session['conversation_history'] = []

    try:
        response, category = get_bot_response(user_input)
        sentiment = analyze_sentiment(user_input)
        
        session['stats']['total_interactions'] += 1
        session['stats']['mood_distribution'][sentiment] = session['stats']['mood_distribution'].get(sentiment, 0) + 1

        if session['stats']['total_interactions'] % 5 == 0:
            gc.collect()

        return jsonify({
            'bot_response': response,
            'emotional_state': sentiment,
            'category': category,
            'model_used': 'json' if category != 'mistral_contextual' else 'mistral',
            'model_loaded': llm is not None
        })
        
    except Exception as e:
        print(f"Error: {e}")
        fallbacks = [
            "Estoy aquí para escucharte. ¿Podrías contarme más?",
            "Entiendo. ¿Hay algo específico en lo que te gustaría conversar?",
            "Gracias por compartir. ¿Quieres que hablemos más sobre esto?"
        ]
        
        return jsonify({
            'bot_response': random.choice(fallbacks),
            'emotional_state': 'neutral',
            'category': 'error'
        })

@app.route('/reset_session', methods=['POST'])
def reset_session_route():
    session.clear()
    gc.collect()
    return jsonify({'message': 'Sesión reiniciada correctamente'})

@app.route('/debug/files')
def debug_files():
    """Endpoint para ver qué archivos hay en el directorio"""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    files = os.listdir(current_dir)
    gguf_files = [f for f in files if f.endswith('.gguf')]
    
    return jsonify({
        'current_directory': current_dir,
        'all_files': files,
        'gguf_files': gguf_files,
        'model_loaded': llm is not None,
        'model_file_used': MODEL_FILE
    })

if __name__ == '__main__':
    app.run(debug=True, threaded=True)
    print("Esto va para Sofía:")
    print("Te amo miamor, si este proyecto gana, te dedico la victoria (que no es mia, pero le estoy ayudando a oliver a mejorar su proyecto)")