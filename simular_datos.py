"""
Genera datos de prueba en PostgreSQL para desarrollar el dashboard sin necesitar el Wokwi.
Simula un dia con: area vacia, una persona que pasa, una aproximacion sostenida,
un retiro del objeto, la confirmacion desde el dashboard y el regreso del objeto.
"""
import time
import psycopg

DSN = "host=localhost dbname=proteccion user=app_proteccion password=123456789"

ahora = int(time.time())
t0 = ahora - 3600          # empieza hace una hora

# (segundos desde t0, tipo, severidad, modo, origen, usuario, detalle)
EVENTOS = [
    (0,    "armado",            "ninguna", "vigilancia",    "horario",       None,    None),
    (600,  "aproximacion",      "aviso",   "vigilancia",    "sensor",        None,    None),
    (1200, "cambio_modo",       "ninguna", "horario_clase", "dashboard",     "admin", None),
    (1800, "cambio_modo",       "ninguna", "vigilancia",    "horario",       None,    None),
    (2100, "retiro_objeto",     "alerta",  "vigilancia",    "sensor",        None,    None),
    (2130, "alarma_activada",   "critica", "vigilancia",    "temporizador",  None,    None),
    (2190, "alarma_escalada",   "critica", "vigilancia",    "temporizador",  None,    None),
    (2400, "alarma_confirmada", "ninguna", "vigilancia",    "dashboard",     "admin", None),
    (2500, "regreso_objeto",    "ninguna", "vigilancia",    "sensor",        None,    None),
    (2600, "armado_rechazado",  "ninguna", "vigilancia",    "horario",       None,    "objeto_ausente"),
]

with psycopg.connect(DSN) as con:
    cur = con.cursor()
    cur.execute("SELECT COALESCE(MAX(evento_id_esp32), 0) FROM eventos")
    siguiente = cur.fetchone()[0] + 1

    for i, (dt, tipo, sev, modo, origen, usuario, detalle) in enumerate(EVENTOS):
        cur.execute("""
            INSERT INTO eventos (dispositivo_id, evento_id_esp32, ts, tipo, severidad,
                                 modo, origen, usuario_id, detalle)
            VALUES ((SELECT id FROM dispositivos WHERE codigo = 'esp32-01'),
                    %s, to_timestamp(%s), %s, %s, %s, %s,
                    (SELECT id FROM usuarios WHERE usuario = %s), %s)""",
            (siguiente + i, t0 + dt, tipo, sev, modo, origen, usuario, detalle))

    # Estados: uno cada 5 minutos; el objeto "se retira" entre los segundos 2100 y 2500
    for dt in range(0, 3600, 300):
        retirado = 2100 <= dt <= 2500
        cur.execute("""
            INSERT INTO estados (dispositivo_id, ts, armado, modo, modo_anterior, estado,
                                 severidad, presencia, objeto_en_su_lugar, buzzer_silenciado)
            VALUES ((SELECT id FROM dispositivos WHERE codigo = 'esp32-01'),
                    to_timestamp(%s), TRUE, 'vigilancia', NULL, %s, %s, FALSE, %s, FALSE)""",
            (t0 + dt, "alarma" if retirado else "armado",
             "critica" if retirado else "ninguna", not retirado))

    # Salud: una lectura por minuto
    for k, dt in enumerate(range(0, 3600, 60)):
        cur.execute("""
            INSERT INTO salud (dispositivo_id, ts, uptime_s, mem_libre, rssi, pendientes)
            VALUES ((SELECT id FROM dispositivos WHERE codigo = 'esp32-01'),
                    to_timestamp(%s), %s, %s, %s, 0)""",
            (t0 + dt, 3600 + dt, 112000 - k * 20, -60 - (k % 5)))

    cur.execute("UPDATE dispositivos SET en_linea = TRUE, ultima_conexion = now() WHERE codigo = 'esp32-01'")
    con.commit()
    print(f"Listo: {len(EVENTOS)} eventos, 12 estados y 60 lecturas de salud.")
