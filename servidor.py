"""
servidor.py — Distribuidora K30
================================
Servidor Flask que:
1. Recibe pedidos desde la web (carrito.js)
2. Envía el mensaje via WhatsApp Business API (Meta)
3. Guarda los pedidos en pedidos.json
4. Maneja el webhook de verificación de Meta
"""

import os
import json
import requests
from datetime import datetime
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # Permite llamadas desde el sitio web (Netlify)

# ----------------------------------------------------------
# CONFIGURACIÓN — se cargan desde variables de entorno
# (las configurás en Railway, no acá)
# ----------------------------------------------------------
WHATSAPP_TOKEN        = os.environ.get("WHATSAPP_TOKEN")
PHONE_NUMBER_ID       = os.environ.get("PHONE_NUMBER_ID")
WEBHOOK_VERIFY_TOKEN  = os.environ.get("WEBHOOK_VERIFY_TOKEN", "k30_webhook_secret")
ARCHIVO_PEDIDOS       = "pedidos.json"

# ----------------------------------------------------------
# HELPERS
# ----------------------------------------------------------
def leer_pedidos():
    if not os.path.exists(ARCHIVO_PEDIDOS):
        return []
    with open(ARCHIVO_PEDIDOS, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except:
            return []

def guardar_pedido(pedido):
    pedidos = leer_pedidos()
    pedidos.append(pedido)
    with open(ARCHIVO_PEDIDOS, "w", encoding="utf-8") as f:
        json.dump(pedidos, f, ensure_ascii=False, indent=2)

def generar_numero_orden():
    pedidos = leer_pedidos()
    numero = len(pedidos) + 1
    return "PED-" + str(numero).zfill(8)

def enviar_whatsapp(numero_destino, mensaje):
    """
    Envía un mensaje de texto via WhatsApp Business API.
    numero_destino: número con código de país sin + (ej: 5491122978922)
    """
    url = f"https://graph.facebook.com/v19.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": numero_destino,
        "type": "text",
        "text": { "body": mensaje }
    }
    response = requests.post(url, headers=headers, json=payload)
    return response.status_code, response.json()

# ----------------------------------------------------------
# WEBHOOK — verificación de Meta (GET)
# ----------------------------------------------------------
@app.route("/webhook", methods=["GET"])
def webhook_verificar():
    mode      = request.args.get("hub.mode")
    token     = request.args.get("hub.verify_token")
    challenge = request.args.get("hub.challenge")

    if mode == "subscribe" and token == WEBHOOK_VERIFY_TOKEN:
        print("✅ Webhook verificado por Meta")
        return challenge, 200
    else:
        return "Token inválido", 403

# ----------------------------------------------------------
# WEBHOOK — mensajes entrantes de Meta (POST)
# ----------------------------------------------------------
@app.route("/webhook", methods=["POST"])
def webhook_mensajes():
    data = request.get_json()
    print("📩 Mensaje recibido:", json.dumps(data, indent=2))
    # Acá podés procesar respuestas de clientes si querés
    return jsonify({"status": "ok"}), 200

# ----------------------------------------------------------
# ENDPOINT PRINCIPAL — recibe pedido desde carrito.js
# ----------------------------------------------------------
@app.route("/pedido", methods=["POST"])
def recibir_pedido():
    try:
        data = request.get_json()

        nombre    = data.get("cliente", "").strip()
        zona      = data.get("zona", "").strip()
        telefono  = data.get("telefono", "").strip()
        productos = data.get("productos", [])

        if not nombre or not productos:
            return jsonify({"error": "Faltan datos"}), 400

        # Generar datos del pedido
        ahora        = datetime.now()
        fecha        = ahora.strftime("%d/%m/%Y")
        hora         = ahora.strftime("%H:%M")
        numero_orden = generar_numero_orden()
        total_items  = sum(p["cantidad"] for p in productos)

        # Guardar en JSON
        pedido_obj = {
            "numero_orden": numero_orden,
            "fecha": fecha,
            "hora": hora,
            "cliente": nombre,
            "zona": zona or "No especificada",
            "telefono": telefono or "No proporcionado",
            "productos": productos,
            "total_items": total_items,
            "estado": "pendiente",
        }
        guardar_pedido(pedido_obj)

        # Armar mensaje WhatsApp
        lineas_productos = "\n".join(
            f"  ✅ {p['cantidad']} x {p['nombre']} [{p['categoria']}]"
            for p in productos
        )

        mensaje = f"""🛒🔥 *NUEVO PEDIDO — DISTRIBUIDORA K30*

📋 *Orden Nº* {numero_orden}
🕐 {hora}   {fecha}

*Detalle del pedido:*
{lineas_productos}

━━━━━━━━━━━━━━━━━━━━
📦 *Total:* {total_items} producto{"s" if total_items != 1 else ""}

👤 *Cliente:* {nombre}
{"📍 *Zona:* " + zona if zona else ""}{"" if not telefono else chr(10) + "📱 *Tel:* " + telefono}

━━━━━━━━━━━━━━━━━━━━
🏪 *Distribuidora K30*
📍 Los Polvorines, Buenos Aires, Argentina
🗺️ https://maps.google.com/maps?q=-34.50185012817383,-58.6644287109375
🕐 Lun a Vie · Consultanos por horario

_Pedido enviado desde el catálogo online_"""

        # Enviar por WhatsApp API
        # El mensaje se manda al número de K30 (el negocio lo recibe)
        numero_k30 = os.environ.get("NUMERO_K30", "5491122978922")
        status_code, respuesta_api = enviar_whatsapp(numero_k30, mensaje)

        if status_code == 200:
            return jsonify({
                "ok": True,
                "numero_orden": numero_orden,
                "mensaje": "Pedido enviado correctamente"
            }), 200
        else:
            print("❌ Error API WhatsApp:", respuesta_api)
            return jsonify({
                "ok": False,
                "error": "Error al enviar por WhatsApp",
                "detalle": respuesta_api
            }), 500

    except Exception as e:
        print("❌ Error en /pedido:", str(e))
        return jsonify({"error": str(e)}), 500

# ----------------------------------------------------------
# ENDPOINT — ver pedidos (solo para vos)
# ----------------------------------------------------------
@app.route("/pedidos", methods=["GET"])
def ver_pedidos():
    token = request.args.get("token")
    if token != WEBHOOK_VERIFY_TOKEN:
        return jsonify({"error": "No autorizado"}), 401
    return jsonify(leer_pedidos()), 200

# ----------------------------------------------------------
# HEALTH CHECK — Railway lo usa para saber si el server vive
# ----------------------------------------------------------
@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok", "app": "Distribuidora K30"}), 200

# ----------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
