# suscriptor.py - Recibe los mensajes del ESP32 por MQTT y los guarda en PostgreSQL
import json
import logging
import os
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

import integracion as I

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("suscriptor")

_conn = None
_cache_disp = {}


def cx():
    """Conexión a la BD con reconexión automática."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = I.conectar()
        _conn.autocommit = True
    return _conn


def a_fecha(epoch):
    """Epoch -> datetime. Si el ESP32 aún no sincronizaba la hora (año ~2000), usa la del servidor."""
    if isinstance(epoch, (int, float)) and epoch > 1_700_000_000:
        return datetime.fromtimestamp(epoch, tz=timezone.utc)
    return datetime.now(timezone.utc)


def id_dispositivo(codigo):
    codigo = codigo or I.DISPOSITIVO
    if codigo in _cache_disp:
        return _cache_disp[codigo]
    fila = cx().execute("SELECT id FROM dispositivos WHERE codigo = %s", (codigo,)).fetchone()
    if not fila:
        fila = cx().execute(
            "INSERT INTO dispositivos (codigo) VALUES (%s) RETURNING id", (codigo,)
        ).fetchone()
    _cache_disp[codigo] = fila["id"]
    return fila["id"]


def id_usuario(nombre):
    if not nombre:
        return None
    fila = cx().execute("SELECT id FROM usuarios WHERE usuario = %s", (nombre,)).fetchone()
    return fila["id"] if fila else None


# ---------------------------------------------------------------
# Un manejador por tipo de tópico
# ---------------------------------------------------------------
def guardar_estado(d, retenido):
    did = id_dispositivo(d.get("dispositivo"))
    ts = a_fecha(d.get("ts"))
    # El estado es retenido: al reconectar el suscriptor llega repetido; no se duplica
    if retenido and cx().execute(
        "SELECT 1 FROM estados WHERE dispositivo_id=%s AND ts=%s", (did, ts)
    ).fetchone():
        return
    cx().execute(
        """INSERT INTO estados
           (dispositivo_id, ts, armado, modo, modo_anterior, estado, severidad,
            presencia, objeto_en_su_lugar, buzzer_silenciado)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            did, ts, d.get("armado"), d.get("modo"), d.get("modo_anterior"),
            d.get("estado"), d.get("severidad"), d.get("presencia"),
            d.get("objeto_en_su_lugar"), d.get("buzzer_silenciado", False),
        ),
    )
    log.info("estado: %s | modo=%s | objeto=%s", d.get("estado"), d.get("modo"), d.get("objeto_en_su_lugar"))


def guardar_evento(d, retenido):
    did = id_dispositivo(d.get("dispositivo"))
    uid = id_usuario(d.get("usuario"))
    # ON CONFLICT sin destino: ignora cualquier duplicado (UNIQUE dispositivo + evento_id_esp32)
    cx().execute(
        """INSERT INTO eventos
           (dispositivo_id, evento_id_esp32, ts, tipo, severidad, modo, origen, usuario_id, detalle)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
           ON CONFLICT DO NOTHING""",
        (
            did, d.get("id"), a_fecha(d.get("ts")), d.get("tipo"), d.get("severidad"),
            d.get("modo"), d.get("origen"), uid, d.get("detalle"),
        ),
    )
    log.info("evento #%s: %s (%s, origen=%s)", d.get("id"), d.get("tipo"), d.get("severidad"), d.get("origen"))


def guardar_salud(d, retenido):
    did = id_dispositivo(d.get("dispositivo"))
    cx().execute(
        """INSERT INTO salud (dispositivo_id, ts, uptime_s, mem_libre, rssi, pendientes)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (
            did, a_fecha(d.get("ts")), d.get("uptime_s"), d.get("mem_libre"),
            d.get("rssi"), d.get("pendientes", 0),
        ),
    )
    log.info("salud: uptime=%ss mem=%s rssi=%s", d.get("uptime_s"), d.get("mem_libre"), d.get("rssi"))


def guardar_conexion(d, retenido):
    did = id_dispositivo(d.get("dispositivo"))
    online = d.get("estado") == "online"
    if online:
        cx().execute(
            "UPDATE dispositivos SET en_linea = true, ultima_conexion = now() WHERE id = %s", (did,)
        )
    else:
        cx().execute("UPDATE dispositivos SET en_linea = false WHERE id = %s", (did,))
    log.info("conexion: %s", d.get("estado"))


def guardar_ack(d, retenido):
    exito = d.get("resultado") == "ok"
    cx().execute(
        "UPDATE comandos SET exito = %s, detalle = %s, ack_ts = %s WHERE cmd_id = %s",
        (exito, d.get("detalle"), a_fecha(d.get("ts")), d.get("cmd_id")),
    )
    log.info("ack %s: %s %s", d.get("cmd_id"), d.get("resultado"), d.get("detalle") or "")


MANEJADORES = {
    "estado": guardar_estado,
    "evento": guardar_evento,
    "salud": guardar_salud,
    "conexion": guardar_conexion,
    "ack": guardar_ack,
}


# ---------------------------------------------------------------
# MQTT
# ---------------------------------------------------------------
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code != 0:
        log.error("No se pudo conectar al broker: %s", reason_code)
        return
    log.info("Conectado al broker. Base de tópicos: %s", I.BASE)
    for tipo in MANEJADORES:
        client.subscribe(I.topico(tipo), qos=1)


def on_message(client, userdata, msg):
    global _conn
    tipo = msg.topic.rsplit("/", 1)[-1]
    manejador = MANEJADORES.get(tipo)
    if not manejador:
        return
    try:
        datos = json.loads(msg.payload.decode())
    except Exception:
        log.warning("JSON inválido en %s", msg.topic)
        return
    try:
        manejador(datos, msg.retain)
    except Exception:
        log.exception("Error guardando mensaje de %s", msg.topic)
        try:
            _conn.close()
        except Exception:
            pass
        _conn = None  # fuerza reconexión a la BD en el próximo mensaje


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="suscriptor-" + (I.PREFIJO or "dash") + "-" + I.DISPOSITIVO,
    )
    usuario = os.getenv("MQTT_USER")
    if usuario:
        client.username_pw_set(usuario, os.getenv("MQTT_PASS", ""))
    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(os.getenv("MQTT_BROKER", "broker.hivemq.com"), int(os.getenv("MQTT_PORT", "1883")), 60)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()