# integracion.py - Puente entre el dashboard/BD y el broker MQTT
import os
import json
import uuid

import psycopg
from psycopg.rows import dict_row
import paho.mqtt.publish as publish
from dotenv import load_dotenv

load_dotenv()

DISPOSITIVO = os.getenv("DISPOSITIVO", "esp32-01")
PREFIJO = os.getenv("PREFIJO_TOPICO", "")
BASE = (PREFIJO + "/" if PREFIJO else "") + "proteccion/" + DISPOSITIVO

ACCIONES = {"armar", "desarmar", "cambiar_modo", "confirmar_alarma", "silenciar_alarma"}
MODOS = {"vigilancia", "horario_clase", "mantenimiento"}


def topico(tipo):
    return BASE + "/" + tipo


def conectar():
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        row_factory=dict_row,
    )


def _auth():
    usuario = os.getenv("MQTT_USER")
    if usuario:
        return {"username": usuario, "password": os.getenv("MQTT_PASS", "")}
    return None


def publicar(tipo, mensaje, retener=False):
    publish.single(
        topico(tipo),
        json.dumps(mensaje),
        qos=1,
        retain=retener,
        hostname=os.getenv("MQTT_BROKER", "broker.hivemq.com"),
        port=int(os.getenv("MQTT_PORT", "1883")),
        auth=_auth(),
        client_id="dash-pub-" + uuid.uuid4().hex[:8],
    )


def enviar_comando(usuario, accion, valor=None):
    """Guarda el comando en la BD y lo publica. Devuelve el cmd_id."""
    if accion not in ACCIONES:
        raise ValueError("accion_invalida")
    if accion == "cambiar_modo" and valor not in MODOS:
        raise ValueError("modo_invalido")

    cmd_id = "cmd-" + uuid.uuid4().hex[:10]

    with conectar() as conn:
        u = conn.execute(
            "SELECT id FROM usuarios WHERE usuario = %s", (usuario,)
        ).fetchone()
        if not u:
            raise ValueError("usuario_desconocido")

        d = conn.execute(
            "SELECT id FROM dispositivos WHERE codigo = %s", (DISPOSITIVO,)
        ).fetchone()
        if not d:
            d = conn.execute(
                "INSERT INTO dispositivos (codigo) VALUES (%s) RETURNING id",
                (DISPOSITIVO,),
            ).fetchone()

        conn.execute(
            """INSERT INTO comandos (dispositivo_id, cmd_id, ts, accion, valor, usuario_id)
               VALUES (%s, %s, now(), %s, %s, %s)""",
            (d["id"], cmd_id, accion, valor, u["id"]),
        )

    mensaje = {"cmd_id": cmd_id, "usuario": usuario, "accion": accion}
    if valor is not None:
        mensaje["valor"] = valor
    publicar("comando", mensaje)
    return cmd_id


def resultado_comando(cmd_id):
    with conectar() as conn:
        return conn.execute(
            "SELECT cmd_id, accion, valor, exito, detalle, ack_ts FROM comandos WHERE cmd_id = %s",
            (cmd_id,),
        ).fetchone()


def estado_actual():
    """Último estado, última salud y conexión del dispositivo."""
    with conectar() as conn:
        d = conn.execute(
            "SELECT id, codigo, en_linea, ultima_conexion FROM dispositivos WHERE codigo = %s",
            (DISPOSITIVO,),
        ).fetchone()
        if not d:
            return None
        estado = conn.execute(
            "SELECT * FROM estados WHERE dispositivo_id = %s ORDER BY id DESC LIMIT 1",
            (d["id"],),
        ).fetchone()
        salud = conn.execute(
            "SELECT * FROM salud WHERE dispositivo_id = %s ORDER BY id DESC LIMIT 1",
            (d["id"],),
        ).fetchone()
        return {"dispositivo": d, "estado": estado, "salud": salud}