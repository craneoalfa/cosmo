from flask import Flask, request, jsonify
import requests
import os

app = Flask(__name__)

#  PEGA TU TOKEN AQUÍ (solo para prueba rápida)
HF_TOKEN = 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  # ← ¡REEMPLAZA ESTO!
HF_HEADERS = {"Authorization": f"Bearer {HF_TOKEN}"}

def traducir_es_a_en(texto):
    payload = {"inputs": texto}
    try:
        response = requests.post(
            "https://api-inference.huggingface.co/models/Helsinki-NLP/opus-mt-es-en",
            headers=HF_HEADERS,
            json=payload
        )
        return response.json()[0]["translation_text"]
    except:
        return texto

def interpretar_comando(texto_en):
    prompt = f"You are Cosmo. User says: '{texto_en}'. Respond ONLY in JSON: {{\"action\":\"play_music|turn_off_lights|focus_mode|weather|unknown\",\"details\":\"\"}}"
    payload = {"inputs": prompt, "parameters": {"max_new_tokens": 100, "temperature": 0.1}}
    try:
        response = requests.post(
            "https://api-inference.huggingface.co/models/microsoft/Phi-3-mini-4k-instruct",
            headers=HF_HEADERS,
            json=payload
        )
        raw = response.json()[0]["generated_text"]
        start = raw.find("{")
        end = raw.rfind("}") + 1
        if start != -1 and end != -1:
            return eval(raw[start:end])
        else:
            return {"action": "unknown", "details": ""}
    except:
        return {"action": "unknown", "details": ""}

def ejecutar_accion(accion):
    acciones = {
        "play_music": "Reproduciendo música relajante.",
        "turn_off_lights": "Apagando luces inteligentes.",
        "focus_mode": "Activando modo concentración.",
        "weather": "Consultando el clima...",
        "unknown": "No entendí. ¿Puedes repetir?"
    }
    return acciones.get(accion["action"], "Comando no reconocido.")

@app.route('/comando', methods=['POST'])
def recibir_comando():
    data = request.json
    comando_es = data.get("comando", "")
    comando_en = traducir_es_a_en(comando_es)
    accion = interpretar_comando(comando_en)
    respuesta = ejecutar_accion(accion)
    return jsonify({"respuesta": respuesta})

@app.route('/')
def home():
    return " Cosmo está en línea."

if __name__ == '__main__':

    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))
