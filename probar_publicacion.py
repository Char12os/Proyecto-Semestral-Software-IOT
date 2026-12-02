"""Simula al ESP32: publica mensajes de ejemplo (los JSON del documento) para probar el puente
sin necesitar el Wokwi.  Uso:  python probar_publicacion.py
"""
import json
import os
import time

import paho.mqtt.publish as publish
from dotenv import load_dotenv

load_dotenv()
HOST = os.environ.get("MQTT_HOST", "localhost")
PORT = int(os.environ.get("MQTT_PORT", "1883"))
USER = os.environ.get("MQTT_USER", "")
CLAVE = os.environ.get("MQTT_PASSWORD", "")
PREFIJO = os.environ.get("MQTT_PREFIJO", "").strip("/")
BASE = f"{PREFIJO}/proteccion" if PREFIJO else "proteccion"
DISP = "esp32-01"
auth = {"username": USER, "password": CLAVE} if USER else None

ahora = int(time.time())
id_evento = int(time.time()) % 1000000          # id distinto en cada ejecucion

mensajes = [
    ("conexion", {"dispositivo": DISP, "estado": "online"}, True),
    ("estado", {"dispositivo": DISP, "ts": ahora, "armado": True, "modo": "vigilancia",
                "modo_anterior": None, "estado": "alerta", "severidad": "alerta",
                "presencia": False, "objeto_en_su_lugar": False, "buzzer_silenciado": False}, True),
    ("evento", {"id": id_evento, "dispositivo": DISP, "ts": ahora, "tipo": "retiro_objeto",
                "severidad": "alerta", "modo": "vigilancia", "origen": "sensor",
                "usuario": None, "detalle": None}, False),
    ("salud", {"dispositivo": DISP, "ts": ahora, "uptime_s": 7200, "mem_libre": 110000,
               "rssi": -58, "pendientes": 0}, False),
]

for tipo, cuerpo, retenido in mensajes:
    publish.single(f"{BASE}/{DISP}/{tipo}", json.dumps(cuerpo), qos=1, retain=retenido,
                   hostname=HOST, port=PORT, auth=auth)
    print("Publicado:", tipo)
print("Listo. Revisa la terminal del suscriptor y el dashboard.")
