"""Dashboard web del sistema de proteccion de objetos (Flask + PostgreSQL)."""
import csv
import io
import os
from datetime import datetime
from functools import wraps

import psycopg
from dotenv import load_dotenv
from flask import (Flask, Response, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash

load_dotenv()
import db  # noqa: E402  (despues de cargar el .env)
import integracion  # noqa: E402  (publica comandos por MQTT)

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

TIPOS = ["aproximacion", "retiro_objeto", "alarma_activada", "regreso_objeto",
         "alarma_confirmada", "alarma_silenciada", "alarma_escalada",
         "cambio_modo", "armado", "desarmado", "armado_rechazado"]
SEVERIDADES = ["ninguna", "aviso", "alerta", "critica"]
ORIGENES = ["sensor", "boton", "dashboard", "horario", "temporizador"]

# En mantenimiento el ESP32 rechaza estas acciones (solo acepta cambiar_modo)
ACCIONES_BLOQUEADAS_EN_MANTENIMIENTO = {
    "armar", "desarmar", "confirmar_alarma", "silenciar_alarma"}


# ---------- Seguridad ----------
def login_requerido(vista):
    @wraps(vista)
    def envoltura(*args, **kwargs):
        if "usuario" not in session:
            if request.path.startswith("/api/"):
                return jsonify(error="no autenticado"), 401
            return redirect(url_for("login"))
        return vista(*args, **kwargs)
    return envoltura


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        usuario = request.form.get("usuario", "").strip()
        clave = request.form.get("clave", "")
        fila = db.usuario_por_nombre(usuario)
        if fila and check_password_hash(fila["contrasena_hash"], clave):
            session.clear()
            session["usuario"] = fila["usuario"]
            session["rol"] = fila["rol"]
            return redirect(url_for("inicio"))
        flash("Usuario o contrasena incorrectos.")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# ---------- Vista del estado ----------
def duracion(segundos):
    h, resto = divmod(int(segundos), 3600)
    return f"{h} h {resto // 60} min"


def armar_vista():
    """Prepara los textos y clases que se muestran (los usan la pagina y la API)."""
    est, disp, sal = db.estado_actual(), db.dispositivo(), db.salud_actual()
    campos, clases = {}, {}

    if est:
        campos["area"] = "Persona detectada" if est["presencia"] else "Sin presencia"
        clases["area"] = "aviso" if est["presencia"] else "ok"
        campos["objeto"] = "En su lugar" if est["objeto_en_su_lugar"] else "Retirado"
        clases["objeto"] = "ok" if est["objeto_en_su_lugar"] else "critica"
        campos["modo"] = est["modo"]
        campos["armado"] = "Armado" if est["armado"] else "Desarmado"
        campos["estado"] = est["estado"]
        campos["severidad"] = est["severidad"]
        clases["estado"] = est["severidad"]
        campos["buzzer"] = "Silenciado" if est["buzzer_silenciado"] else "Normal"
        campos["hora_estado"] = est["hora"]
    else:
        for k in ("area", "objeto", "modo", "armado", "estado", "severidad", "buzzer", "hora_estado"):
            campos[k] = "Sin datos"

    if disp:
        campos["en_linea"] = "En linea" if disp["en_linea"] else "Fuera de linea"
        clases["en_linea"] = "ok" if disp["en_linea"] else "critica"
        campos["ultima_conexion"] = disp["ultima_conexion"] or "Sin datos"
        campos["codigo"] = f'{disp["codigo"]} ({disp["ubicacion"] or "sin ubicacion"})'
    if sal:
        campos["uptime"] = duracion(sal["uptime_s"])
        campos["mem_libre"] = f'{sal["mem_libre"] // 1024} KB'
        # El ESP32 puede mandar rssi vacio si no logra leer la senal
        campos["rssi"] = f'{sal["rssi"]} dBm' if sal["rssi"] is not None else "Sin datos"
        campos["pendientes"] = str(sal["pendientes"])
    return {"campos": campos, "clases": clases, "eventos": db.buscar_eventos(limite=8)}


@app.route("/")
@login_requerido
def inicio():
    return render_template("inicio.html", vista=armar_vista())


@app.route("/api/estado")
@login_requerido
def api_estado():
    return jsonify(armar_vista())


# ---------- Control remoto (comandos hacia el ESP32 por MQTT) ----------
@app.route("/api/comando", methods=["POST"])
@login_requerido
def api_comando():
    """Envia un comando al ESP32 a nombre del usuario que inicio sesion."""
    datos = request.get_json(silent=True) or {}
    accion = datos.get("accion")
    valor = datos.get("valor")

    # En mantenimiento no tiene sentido enviar estas acciones: el ESP32 las rechaza
    est = db.estado_actual()
    if (est and est["modo"] == "mantenimiento"
            and accion in ACCIONES_BLOQUEADAS_EN_MANTENIMIENTO):
        return jsonify(error="no disponible en modo mantenimiento"), 400

    try:
        cmd_id = integracion.enviar_comando(session["usuario"], accion, valor)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except psycopg.Error:
        app.logger.exception("Error de base de datos al guardar el comando")
        return jsonify(error="error al guardar el comando en la base de datos"), 500
    except Exception:
        app.logger.exception("No se pudo enviar el comando")
        return jsonify(error="no se pudo contactar al broker MQTT"), 502
    return jsonify(cmd_id=cmd_id)


@app.route("/api/comando/<cmd_id>")
@login_requerido
def api_resultado_comando(cmd_id):
    """Resultado (ack) de un comando. exito = null mientras el ESP32 no responda."""
    fila = integracion.resultado_comando(cmd_id)
    if not fila:
        return jsonify(error="no existe"), 404
    return jsonify(fila)


# ---------- Historial ----------
def filtros_actuales():
    def fecha(valor):
        try:
            datetime.strptime(valor, "%Y-%m-%d")
            return valor
        except (TypeError, ValueError):
            return None
    return {
        "tipo": request.args.get("tipo") if request.args.get("tipo") in TIPOS else None,
        "severidad": request.args.get("severidad") if request.args.get("severidad") in SEVERIDADES else None,
        "origen": request.args.get("origen") if request.args.get("origen") in ORIGENES else None,
        "desde": fecha(request.args.get("desde")),
        "hasta": fecha(request.args.get("hasta")),
    }


@app.route("/historial")
@login_requerido
def historial():
    f = filtros_actuales()
    enlace_csv = url_for("historial_csv", **{k: v for k, v in f.items() if v})
    return render_template("historial.html", eventos=db.buscar_eventos(**f), f=f,
                           enlace_csv=enlace_csv,
                           tipos=TIPOS, severidades=SEVERIDADES, origenes=ORIGENES)


@app.route("/historial.csv")
@login_requerido
def historial_csv():
    eventos = db.buscar_eventos(**filtros_actuales(), limite=100000)
    salida = io.StringIO()
    escritor = csv.writer(salida)
    escritor.writerow(["hora", "tipo", "severidad", "modo", "origen", "usuario", "detalle"])
    for e in eventos:
        escritor.writerow([e["hora"], e["tipo"], e["severidad"], e["modo"], e["origen"],
                           e["usuario"] or "", e["detalle"] or ""])
    return Response("\ufeff" + salida.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=historial_eventos.csv"})


if __name__ == "__main__":
    app.run(debug=True)