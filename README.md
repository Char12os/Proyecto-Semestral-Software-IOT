# Sistema IoT de protección de objetos de alto valor

Proyecto N°3 · Desarrollo de Software VIII · Universidad Tecnológica de Panamá · **Grupo 7**
Docente: Kexy Rodríguez

Sistema IoT de bajo costo que supervisa un objeto de alto valor, **distingue una aproximación de un retiro no autorizado** y aplica **reglas de seguridad configurables**. Un ESP32 (MicroPython) lee un sensor PIR y un sensor infrarrojo de obstáculos y decide en el propio dispositivo; un servidor guarda los datos en PostgreSQL y un dashboard web permite monitorear y controlar el sistema a distancia.

> Prototipo educativo: no reemplaza un sistema de seguridad profesional. No usa cámaras ni micrófonos y no identifica personas; solo registra eventos con su hora.

## ¿Cómo funciona?

```mermaid
flowchart LR
  ESP["ESP32 / Wokwi<br/>sensores y reglas"] -- "MQTT (JSON)" --> BR[("Broker MQTT")]
  BR --> SUB["suscriptor.py"]
  SUB --> DB[("PostgreSQL")]
  DB --> APP["Dashboard (Flask)"]
  APP -- "comando / config" --> BR
  BR --> ESP
```

1. El ESP32 detecta presencia (PIR) y si el objeto sigue en su lugar (infrarrojo), aplica las reglas y activa LEDs, buzzer y pantalla OLED.
2. Publica por MQTT solo **estados y eventos** en JSON (no las señales crudas).
3. `suscriptor.py` recibe esos mensajes y los **guarda en PostgreSQL**.
4. El dashboard **lee de la base de datos** y muestra el estado, el historial y el dispositivo.
5. Desde el dashboard se envían **órdenes** (armar, desarmar, cambiar modo, confirmar o silenciar alarma) y **reglas** (tiempos y horarios). El ESP32 responde con un acuse (`ack`) que se muestra en pantalla.

### Modos y alarmas
| Modo | Comportamiento |
|---|---|
| Vigilancia | Una aproximación genera un aviso; el retiro del objeto activa la alarma |
| Horario de clase | Se ignora la presencia de personas; solo el retiro genera alarma |
| Mantenimiento | No hay alarmas; todo se registra. Vuelve al modo anterior tras una duración máxima |

Estados: `desarmado → armado → aviso → alerta → alarma → confirmada`. Severidades: `ninguna`, `aviso`, `alerta`, `critica`.

## Qué incluye el dashboard
- Acceso con usuario y contraseña (contraseñas guardadas como *hash*).
- **Inicio:** presencia, objeto en su lugar, modo, estado y severidad de la alarma (con color), conexión y salud del dispositivo, y últimos eventos. Se actualiza solo cada 3 segundos.
- **Controles:** armar, desarmar, cambiar modo, confirmar y silenciar alarma, con el resultado de cada orden (pendiente, aceptada o rechazada).
- **Historial** de eventos con filtros y **exportación a CSV**.
- **Reglas:** edición de tiempos y horarios con validación (solo administradores).

## Requisitos
- Python 3.11 o superior
- PostgreSQL 16 o superior (con pgAdmin 4 para administrarlo; probado con 16, instalado con 19)
- Un broker MQTT: `broker.hivemq.com` (público, solo pruebas) o un Mosquitto propio
- El ESP32 real o el proyecto de Wokwi

## Estructura del proyecto
```
├── app.py                          Páginas del dashboard (login, inicio, historial, reglas, CSV)
├── db.py                           Conexión y consultas a PostgreSQL
├── suscriptor.py                   Puente MQTT → PostgreSQL
├── mqtt_util.py                    Publica órdenes (comando) y reglas (config)
├── validacion.py                   Valida las reglas antes de enviarlas
├── crear_usuario.py                Crea usuarios del dashboard (contraseña con hash)
├── simular_datos.py                Carga datos de prueba en la base
├── simulador_esp32.py              Simula al ESP32 (para probar sin Wokwi)
├── probar_publicacion.py           Publica mensajes de ejemplo
├── esquema_proteccion_postgres.sql Crea las 7 tablas
├── migracion_v2.sql                Ajustes para bases creadas con una versión anterior
├── requirements.txt
├── .env.example                    Plantilla de configuración
├── templates/  y  static/          Páginas HTML y estilos
```

## Instalación

### 1. Base de datos (PostgreSQL)

**a) Instalar PostgreSQL.** Descarga el instalador de postgresql.org (incluye pgAdmin 4). Instala *PostgreSQL Server*, *pgAdmin 4* y *Command Line Tools*, deja el puerto **5432** y **anota la contraseña** que elijas para el usuario `postgres`.

**b) Crear la base de datos.** En pgAdmin: clic derecho en *Databases* → *Create* → *Database* → nombre `proteccion`. O con SQL:
```sql
CREATE DATABASE proteccion;
```

**c) Crear las tablas.** En pgAdmin abre el *Query Tool* **sobre la base `proteccion`**, abre el archivo `esquema_proteccion_postgres.sql` y ejecútalo (F5). También con la terminal:
```
psql -U postgres -d proteccion -f esquema_proteccion_postgres.sql
```
Quedan creadas 7 tablas: `dispositivos`, `usuarios`, `eventos`, `estados`, `salud`, `comandos` y `configuraciones`.

> Si ya tenías la base creada con una versión anterior, ejecuta además `migracion_v2.sql` (una sola vez).

**d) Crear el usuario de la aplicación** (la aplicación no debe usar la cuenta administradora). Cambia la clave:
```sql
CREATE USER app_proteccion WITH PASSWORD 'cambia_esta_clave';
GRANT CONNECT ON DATABASE proteccion TO app_proteccion;
GRANT USAGE ON SCHEMA public TO app_proteccion;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO app_proteccion;
```
Este usuario puede leer, insertar y actualizar, pero **no borrar**, para proteger el historial.

**e) Registrar el dispositivo.** Los mensajes se guardan asociados a un dispositivo, así que debe existir:
```sql
INSERT INTO dispositivos (codigo, ubicacion) VALUES ('esp32-01', 'Laboratorio');
```

### 2. Dashboard (Python)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
Abre `.env` y completa:

| Variable | Qué poner |
|---|---|
| `DB_PASSWORD` | La clave de `app_proteccion` |
| `SECRET_KEY` | Un texto largo aleatorio: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `MQTT_HOST` | `broker.hivemq.com` (pruebas) o la IP de tu Mosquitto |
| `MQTT_PREFIJO` | Debe ser **igual** a `PREFIJO_TOPICO` de `secretos.py` del Wokwi (con un Mosquitto propio, vacío) |

Crea tu usuario del dashboard (te pide nombre, rol y contraseña):
```
python crear_usuario.py
```

### 3. Ejecutar
Se necesitan dos terminales con el entorno `(.venv)` activo, más el ESP32 o el Wokwi:

```
# Terminal 1: guarda en la base lo que publica el ESP32
python suscriptor.py

# Terminal 2: el dashboard
python app.py
```
Abre **http://127.0.0.1:5000**, inicia sesión y arranca la simulación en Wokwi (o el ESP32).

**Sin Wokwi**, para probar el dashboard:
```
python simulador_esp32.py     # responde a órdenes y reglas como el ESP32
python simular_datos.py       # alternativa: carga datos de ejemplo directo en la base
```
(No uses el simulador y el Wokwi a la vez: ambos se presentan como `esp32-01`.)

## ¿Por qué el dashboard muestra datos?
El dashboard **no se comunica con el ESP32**: solo lee PostgreSQL. Los datos llegan así:

| Tópico MQTT | Dirección | Se guarda en |
|---|---|---|
| `estado` | ESP32 → servidor (retenido) | `estados` |
| `evento` | ESP32 → servidor | `eventos` |
| `salud` (cada 30 s) | ESP32 → servidor | `salud` |
| `conexion` | ESP32 → servidor (retenido) | `dispositivos` (en línea / última conexión) |
| `ack` | ESP32 → servidor | `comandos` y `configuraciones` (resultado) |
| `comando` | servidor → ESP32 (nunca retenido) | `comandos` |
| `config` | servidor → ESP32 (siempre retenido) | `configuraciones` |

Los tópicos tienen la forma `<prefijo>/proteccion/esp32-01/<tipo>`.

Por eso, si el dashboard dice **"Sin datos"** o el dispositivo aparece **"Fuera de línea"**, significa que todavía no ha llegado ningún mensaje: revisa que `suscriptor.py` esté corriendo, que el prefijo y el broker coincidan con los del Wokwi, y que la simulación esté en marcha.

## Usuarios del sistema

| Usuario | Tipo | Para qué sirve | Cómo se crea |
|---|---|---|---|
| `postgres` | Superusuario de PostgreSQL | Instalar el esquema y administrar la base | Al instalar PostgreSQL |
| `app_proteccion` | Usuario de la base de datos | Lo usan `app.py` y `suscriptor.py` (leer, insertar y actualizar; sin borrar) | SQL del paso 1d |
| `admin` | Usuario del dashboard, rol **administrador** | Todo: órdenes, historial y editar reglas | `python crear_usuario.py` |
| Operadores | Usuarios del dashboard, rol **operador** | Enviar órdenes y ver el historial; **no** editan reglas | `python crear_usuario.py` (rol `operador`) |

Las contraseñas las define cada persona al instalar y **nunca se suben al repositorio**.

## Seguridad básica
- Contraseñas guardadas como *hash* (PBKDF2), nunca en texto plano.
- Credenciales en `.env`, que está en `.gitignore`.
- Consultas parametrizadas (contra inyección SQL) y token CSRF en los formularios de órdenes y reglas.
- Cada orden y cada cambio de reglas queda registrado con el usuario que lo hizo.

## Limitaciones conocidas
- El broker público de HiveMQ no tiene autenticación: cualquiera que conozca el prefijo podría publicar. Sirve para la demostración, no para uso real (el montaje final usa un Mosquitto propio con usuario y contraseña).
- El dashboard funciona por HTTP, sin HTTPS.
- Una sola simulación activa por prefijo a la vez.
- Wokwi corre más lento que el tiempo real y reinicia el contador de eventos en cada corrida; por eso la base evita duplicados con la combinación dispositivo + id + hora.

## Solución de problemas
| Síntoma | Causa probable |
|---|---|
| `KeyError: 'DB_NAME'` (o `SECRET_KEY`) | Falta el archivo `.env` o está mal escrito |
| `password authentication failed` | `DB_PASSWORD` no coincide con la clave de `app_proteccion` |
| `permission denied for table ...` | Faltan los `GRANT` del paso 1d |
| `relation "usuarios" does not exist` | Las tablas no se crearon en la base `proteccion` |
| El dashboard dice "Sin datos" | No ha llegado ningún mensaje: revisar `suscriptor.py`, broker y prefijo |
| `[RECHAZADO] ... check constraint` en el suscriptor | Un mensaje trae un valor fuera de los definidos (tipo, severidad, modo, origen) |

## Integrantes
Aaron · Elisa · Joselyn · Kevyn · Luisa
