"""Acceso a PostgreSQL: conexion y consultas del dashboard."""
import os
import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

FORMATO_HORA = "YYYY-MM-DD HH24:MI:SS"
DISPOSITIVO = os.environ.get("DISPOSITIVO", "esp32-01")


def conectar():
    """Abre una conexion nueva. Las horas se muestran en zona horaria de Panama."""
    return psycopg.connect(
        host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"),
        dbname=os.environ["DB_NAME"],
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        options="-c timezone=America/Panama",
        row_factory=dict_row,
    )


def consultar(sql, params=()):
    with conectar() as con:
        return con.execute(sql, params).fetchall()


def consultar_uno(sql, params=()):
    with conectar() as con:
        return con.execute(sql, params).fetchone()


def usuario_por_nombre(nombre):
    return consultar_uno(
        "SELECT id, usuario, contrasena_hash, rol FROM usuarios WHERE usuario = %s",
        (nombre,),
    )


def estado_actual():
    return consultar_uno(
        f"""SELECT to_char(e.ts, '{FORMATO_HORA}') AS hora, e.armado, e.modo, e.modo_anterior,
                   e.estado, e.severidad, e.presencia, e.objeto_en_su_lugar, e.buzzer_silenciado
            FROM estados e JOIN dispositivos d ON d.id = e.dispositivo_id
            WHERE d.codigo = %s ORDER BY e.ts DESC, e.id DESC LIMIT 1""",
        (DISPOSITIVO,),
    )


def dispositivo():
    return consultar_uno(
        f"""SELECT codigo, ubicacion, en_linea,
                   to_char(ultima_conexion, '{FORMATO_HORA}') AS ultima_conexion
            FROM dispositivos WHERE codigo = %s""",
        (DISPOSITIVO,),
    )


def salud_actual():
    return consultar_uno(
        f"""SELECT to_char(s.ts, '{FORMATO_HORA}') AS hora, s.uptime_s, s.mem_libre, s.rssi, s.pendientes
            FROM salud s JOIN dispositivos d ON d.id = s.dispositivo_id
            WHERE d.codigo = %s ORDER BY s.ts DESC, s.id DESC LIMIT 1""",
        (DISPOSITIVO,),
    )


def buscar_eventos(tipo=None, severidad=None, origen=None, desde=None, hasta=None, limite=200):
    """Historial de eventos con filtros opcionales (todos parametrizados)."""
    condiciones, params = ["d.codigo = %s"], [DISPOSITIVO]
    if tipo:
        condiciones.append("ev.tipo = %s"); params.append(tipo)
    if severidad:
        condiciones.append("ev.severidad = %s"); params.append(severidad)
    if origen:
        condiciones.append("ev.origen = %s"); params.append(origen)
    if desde:
        condiciones.append("ev.ts >= %s::date"); params.append(desde)
    if hasta:
        condiciones.append("ev.ts < (%s::date + 1)"); params.append(hasta)
    params.append(limite)
    return consultar(
        f"""SELECT to_char(ev.ts, '{FORMATO_HORA}') AS hora, ev.tipo, ev.severidad, ev.modo,
                   ev.origen, u.usuario, ev.detalle
            FROM eventos ev
            JOIN dispositivos d ON d.id = ev.dispositivo_id
            LEFT JOIN usuarios u ON u.id = ev.usuario_id
            WHERE {' AND '.join(condiciones)}
            ORDER BY ev.ts DESC, ev.id DESC LIMIT %s""",
        params,
    )
