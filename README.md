# Sistema IoT de protección de objetos de alto valor

Prototipo educativo (Universidad Tecnológica de Panamá, Desarrollo de Software VIII, Grupo 7).
Un ESP32 con MicroPython vigila un objeto con un sensor de movimiento PIR y un sensor infrarrojo de obstáculos. Distingue entre una **aproximación** y un **retiro del objeto**, y aplica reglas de seguridad configurables. Los datos viajan por MQTT a un servidor que los guarda en PostgreSQL y los muestra en un **dashboard web** que también permite controlar el dispositivo.

> El sistema protege objetos, no vigila personas: no usa cámaras ni micrófonos y no identifica a nadie. Solo registra eventos con su hora. No reemplaza un sistema de seguridad profesional.

---

## 1. Arquitectura

```
┌────────────┐   Wi-Fi    ┌──────────────┐   MQTT    ┌──────────────────┐
│  ESP32     │──────────▶ │ Broker MQTT  │ ────────▶ │ suscriptor.py    │
│ MicroPython│ ◀────────  │ (HiveMQ /    │           │ guarda en        │
│ PIR, IR,   │  comandos  │  Mosquitto)  │ ◀──────── │ PostgreSQL       │
│ LEDs, OLED │            └──────────────┘  comandos └────────┬─────────┘
└────────────┘                   ▲                            │
                                 │ publica comandos           ▼
                          ┌──────┴───────┐             ┌──────────────┐
                          │ app.py       │ ◀────────── │  PostgreSQL  │
                          │ Dashboard    │   consulta  │  (proteccion)│
                          │ Flask        │             └──────────────┘
                          └──────────────┘
```

Cuatro capas: **dispositivo** (ESP32), **comunicación** (MQTT), **procesamiento/almacenamiento** (suscriptor + PostgreSQL) y **aplicación** (dashboard).

El ESP32 decide por sí mismo cuándo avisar o activar la alarma. Hacia el servidor solo viajan estados y eventos en JSON, y desde el dashboard vuelven los comandos.

Hay **dos procesos Python** en el servidor, y ambos deben estar corriendo:
- `suscriptor.py`: escucha al ESP32 y escribe en la base de datos.
- `app.py`: sirve el dashboard y envía comandos al ESP32.

---

## 2. Requisitos

- Python 3.10 o superior
- PostgreSQL 14 o superior (con pgAdmin, opcional pero cómodo)
- Conexión a internet (para el broker público de HiveMQ y para Wokwi)
- VS Code (recomendado)
- Una cuenta de Wokwi, o un ESP32 real con MicroPython

---

## 3. Estructura del proyecto

```
dashboard-proteccion/
├── app.py                  Dashboard web (Flask): rutas, login, API
├── db.py                   Consultas a PostgreSQL para el dashboard
├── integracion.py          Publica comandos por MQTT y guarda su registro
├── suscriptor.py           Recibe los mensajes del ESP32 y los guarda en la BD
├── crear_usuario.py        Crea usuarios del dashboard (contraseña con hash)
├── esquema_proteccion.sql  Script para crear las tablas
├── simular_datos.py        Apoyo: genera datos de prueba sin el ESP32
├── probar_publicacion.py   Apoyo: publica mensajes de prueba por MQTT
├── requirements.txt        Dependencias de Python
├── .env                    Configuración y credenciales (NO se sube al repositorio)
├── .env.example            Plantilla del .env
├── templates/              base.html, login.html, inicio.html, historial.html
└── static/                 Estilos y recursos del dashboard
```

---

## 4. Instalación paso a paso

Los comandos son para **Windows (PowerShell)**. En Linux o Mac cambia `.venv\Scripts\activate` por `source .venv/bin/activate`.

### 4.1 Obtener el proyecto

Copia la carpeta `dashboard-proteccion` a tu PC y ábrela en VS Code (*File → Open Folder*). Abre una terminal en esa carpeta (*Terminal → New Terminal*).

### 4.2 Entorno virtual y dependencias

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Si PowerShell bloquea el script de activación, ejecuta antes:
`Set-ExecutionPolicy -Scope Process RemoteSigned`

El prompt debe empezar con `(.venv)`. Verifica que `paho-mqtt` sea de la versión 2 o superior:

```
pip show paho-mqtt
```

`requirements.txt` debe contener:

```
Flask
psycopg[binary]
paho-mqtt>=2.0
python-dotenv
```

### 4.3 Crear la base de datos

**Opción A: pgAdmin**
1. Clic derecho en *Databases → Create → Database…* y ponle el nombre `proteccion`.
2. Clic derecho en la base `proteccion` → *Query Tool*.
3. Abre `esquema_proteccion.sql` (icono de carpeta), ejecútalo (▶) y confirma que no da errores.

**Opción B: línea de comandos**

```
psql -U postgres -c "CREATE DATABASE proteccion;"
psql -U postgres -d proteccion -f esquema_proteccion.sql
```

### 4.4 Usuario de la aplicación en PostgreSQL

El dashboard no se conecta como `postgres`, sino con un usuario propio con permisos limitados. Si el script no lo crea, ejecútalo en la Query Tool, con **tu propia contraseña** (no uses una de ejemplo):

```sql
CREATE USER app_proteccion WITH PASSWORD 'PON_AQUI_TU_CONTRASENA';
GRANT CONNECT ON DATABASE proteccion TO app_proteccion;
GRANT USAGE ON SCHEMA public TO app_proteccion;
```

Si el usuario ya existe y solo quieres cambiar su contraseña:
`ALTER USER app_proteccion WITH PASSWORD 'PON_AQUI_TU_CONTRASENA';`

### 4.5 Ajustes obligatorios al esquema

Ejecuta esto **una vez** en la Query Tool de `proteccion`, después del script. Se puede repetir sin problema:

```sql
-- La hora del comando se pone sola al guardarlo
ALTER TABLE comandos ALTER COLUMN ts SET DEFAULT now();

-- El ESP32 puede mandar rssi vacío si no logra leer la señal
ALTER TABLE salud ALTER COLUMN rssi DROP NOT NULL;

-- Permisos del usuario de la aplicación sobre todas las tablas
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO app_proteccion;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_proteccion;
```

Para comprobar que las tablas existen:

```sql
SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';
```

Deben aparecer: `comandos`, `configuraciones`, `dispositivos`, `estados`, `eventos`, `salud`, `usuarios`.

### 4.6 Archivo `.env`

Copia `.env.example` como `.env` y complétalo. **Nunca subas el `.env` al repositorio.**

```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=proteccion
DB_USER=app_proteccion
DB_PASSWORD=LA_CONTRASENA_DEL_PASO_4.4
SECRET_KEY=GENERA_UNA_CLAVE_NUEVA
DISPOSITIVO=esp32-01

MQTT_BROKER=broker.hivemq.com
MQTT_PORT=1883
MQTT_USER=
MQTT_PASS=
PREFIJO_TOPICO=axaarxn
```

Genera la `SECRET_KEY` con:

```
python -c "import secrets; print(secrets.token_hex(32))"
```

Qué significa cada variable:

| Variable | Para qué sirve |
|---|---|
| `DB_*` | Conexión a PostgreSQL |
| `SECRET_KEY` | Firma las sesiones del dashboard. Debe ser secreta y larga |
| `DISPOSITIVO` | Nombre del ESP32. Debe coincidir con `DISPOSITIVO` de `protocolo.py` en el ESP32 |
| `MQTT_BROKER`, `MQTT_PORT` | Dirección del broker |
| `MQTT_USER`, `MQTT_PASS` | Credenciales del broker. Vacías en el broker público |
| `PREFIJO_TOPICO` | Prefijo de todos los tópicos. **Debe ser idéntico al de `secretos.py` del ESP32** |

El `.env` solo se lee al arrancar: si lo cambias, reinicia `suscriptor.py` y `app.py`.

### 4.7 Crear un usuario del dashboard

```
python crear_usuario.py
```

Sigue las instrucciones en pantalla. La contraseña se guarda con hash, nunca en texto plano. Para comprobar:

```sql
SELECT usuario, rol FROM usuarios;
```

### 4.8 Verificar la conexión

Con el `.venv` activado:

```
python -c "import integracion as I; print(I.conectar().execute('select 1 as ok').fetchone()); print(I.BASE)"
```

Debe imprimir `{'ok': 1}` y luego `axaarxn/proteccion/esp32-01`. Si da `password authentication failed`, revisa `DB_PASSWORD`.

### 4.9 Ejecutar

Se necesitan **dos terminales**, cada una con el `.venv` activado.

**Terminal 1: suscriptor**

```
python suscriptor.py
```

Debe decir `Conectado al broker. Base de tópicos: axaarxn/proteccion/esp32-01`.

**Terminal 2: dashboard**

```
python app.py
```

Abre `http://127.0.0.1:5000` e inicia sesión.

Orden recomendado: suscriptor, dashboard y por último el ESP32 o Wokwi. Para detener un proceso: `Ctrl + C`.

---

## 5. Cómo usar el dashboard

Todas las páginas exigen iniciar sesión. La barra superior muestra el usuario y su rol.

### Inicio (`/`)

Se actualiza solo cada 3 segundos.

| Tarjeta | Qué muestra |
|---|---|
| **Área** | Si el sensor PIR detecta una persona o no |
| **Objeto** | Si el objeto está en su lugar o fue retirado |
| **Modo** | Modo activo (vigilancia, horario de clase o mantenimiento) y si el sistema está armado |
| **Alarma** | Estado actual, severidad y si el buzzer está silenciado |
| **Conexión** | Si el ESP32 está en línea y su última conexión |
| **Tiempo encendido** | Cuánto lleva encendido el ESP32 |
| **Memoria libre** | RAM libre del ESP32 |
| **Señal Wi-Fi** | Intensidad en dBm y mensajes pendientes de enviar |
| **Últimos eventos** | Los 8 eventos más recientes con hora, tipo, severidad, origen y usuario |

### Control remoto

Cada botón envía un comando al ESP32 **a nombre del usuario que inició sesión**. Después de pulsar, el dashboard muestra "esperando respuesta del dispositivo" y luego el resultado del ESP32 ("Aplicado" o "Rechazado" con el motivo).

| Botón | Qué hace |
|---|---|
| **Armar** | Activa la vigilancia. Se rechaza si el objeto no está en su lugar |
| **Desarmar** | Desactiva el sistema y cierra cualquier alarma abierta |
| **Confirmar alarma** | Da por atendida una alarma activa |
| **Silenciar buzzer** | Apaga el sonido, pero la alarma sigue abierta |
| **Cambiar modo** | Cambia entre vigilancia, horario de clase y mantenimiento |

En modo mantenimiento, el ESP32 solo acepta **cambiar modo**. Los otros cuatro botones se desactivan.

### Historial (`/historial`)

Lista todos los eventos con filtros por tipo, severidad, origen y rango de fechas. El enlace de exportación descarga el resultado filtrado como **CSV** (`/historial.csv`), con las columnas hora, tipo, severidad, modo, origen, usuario y detalle. Las horas se muestran en zona horaria de Panamá.

### Rutas

| Ruta | Descripción |
|---|---|
| `/login`, `/logout` | Inicio y cierre de sesión |
| `/` | Panel principal |
| `/historial`, `/historial.csv` | Historial y exportación |
| `GET /api/estado` | Estado actual en JSON (lo usa el refresco automático) |
| `POST /api/comando` | Envía un comando. Cuerpo: `{"accion": "...", "valor": "..."}` |
| `GET /api/comando/<cmd_id>` | Resultado del comando. `exito` es `null` hasta que el ESP32 responde |

---

## 6. Cómo funciona la lógica

### Estados

```
desarmado ──armar──▶ armado ──persona > 5 s──▶ aviso
                        │                        │ (vuelve a armado
                        │                        │  si se va la persona)
                        └──objeto retirado──▶ alerta ──10 s sin regresar──▶ alarma
                                                │                            │
                                  objeto regresa│                    confirmar│
                                                ▼                            ▼
                                             armado ◀──objeto regresa── confirmada
```

| Estado | Severidad | Indicador en el ESP32 |
|---|---|---|
| `desarmado` | ninguna | LED verde parpadeante |
| `armado` | ninguna | LED verde fijo |
| `aviso` | aviso | LED amarillo |
| `alerta` | alerta | LED rojo parpadeante y pitidos cortos |
| `alarma` | crítica | LED rojo fijo y buzzer continuo |
| `confirmada` | ninguna | LED amarillo parpadeante |

La pantalla OLED repite el estado en texto.

### Modos de operación

| Modo | Comportamiento |
|---|---|
| **vigilancia** | Una persona que se queda cerca genera un aviso. Si se retira el objeto, se llega a la alarma |
| **horario_clase** | Se ignora la presencia de personas. Solo el retiro del objeto genera alarma |
| **mantenimiento** | No hay alarmas. Todo se registra. Dura máximo 30 min y luego vuelve al modo anterior |

### Reglas y tiempos (valores por defecto)

| Regla | Valor |
|---|---|
| Estabilización del PIR al encender | 5 s en Wokwi (60 s en hardware real) |
| Persistencia de presencia para avisar | 5 s |
| Gracia entre el retiro del objeto y la alarma | 10 s |
| Escalamiento si nadie confirma la alarma | 60 s |
| Enfriamiento tras confirmar (sin nuevas alarmas) | 30 s |
| Duración máxima de mantenimiento | 30 min |

Otras reglas:
- No se puede armar si el objeto no está en su lugar (evento `armado_rechazado`).
- El botón físico arma, desarma durante la gracia y confirma la alarma.
- Al salir de mantenimiento, si el sistema estaba armado y el objeto está presente, se vuelve a armar.

### Pines del ESP32

| Componente | Pin |
|---|---|
| PIR (movimiento) | GPIO 27 |
| Sensor IR del objeto (en Wokwi, un interruptor) | GPIO 26 |
| LED verde / amarillo / rojo | GPIO 16 / 17 / 18 |
| Botón físico | GPIO 25 |
| Buzzer | GPIO 19 |
| OLED SSD1306 (SCL / SDA) | GPIO 22 / 21 |

El sensor IR vale **0 cuando el objeto está presente** (`OBJETO_PRESENTE = 0` en `config.py`).

---

## 7. Protocolo MQTT

Los tópicos tienen la forma `<PREFIJO>/proteccion/<DISPOSITIVO>/<tipo>`. Por ejemplo: `axaarxn/proteccion/esp32-01/estado`.

| Tipo | Quién publica | QoS | Retenido | Contenido |
|---|---|---|---|---|
| `estado` | ESP32 | 1 | Sí | Estado actual (solo cuando cambia) |
| `evento` | ESP32 | 1 | No | Un mensaje por cada evento |
| `salud` | ESP32 | 0 | No | Memoria, uptime y señal, cada 30 s |
| `conexion` | ESP32 y broker | 1 | Sí | `online` al conectar, `offline` por Last Will |
| `ack` | ESP32 | 1 | No | Respuesta a cada comando o configuración |
| `comando` | Dashboard | 1 | No | Orden para el ESP32 |
| `config` | Dashboard | 1 | Sí | Reglas y tiempos |

### Mensajes del ESP32 al servidor

`estado`:
```json
{"dispositivo":"esp32-01","ts":1796084029,"armado":true,"modo":"vigilancia",
 "modo_anterior":null,"estado":"armado","severidad":"ninguna",
 "presencia":false,"objeto_en_su_lugar":true,"buzzer_silenciado":false}
```

`evento`:
```json
{"id":12,"dispositivo":"esp32-01","ts":1796084029,"tipo":"retiro_objeto",
 "severidad":"alerta","modo":"vigilancia","origen":"sensor",
 "usuario":null,"detalle":null}
```

`salud`:
```json
{"ts":1796084029,"dispositivo":"esp32-01","uptime_s":316,
 "mem_libre":112576,"rssi":-75,"pendientes":0}
```

`conexion`:
```json
{"dispositivo":"esp32-01","estado":"online"}
```

`ack`:
```json
{"cmd_id":"cmd-58018d74a0","ts":1796084029,"resultado":"ok","detalle":null}
```

Valores posibles:
- **estado**: `desarmado, armado, aviso, alerta, alarma, confirmada`
- **severidad**: `ninguna, aviso, alerta, critica` (sin tilde)
- **tipo de evento**: `aproximacion, retiro_objeto, alarma_activada, regreso_objeto, alarma_confirmada, alarma_silenciada, alarma_escalada, cambio_modo, armado, desarmado, armado_rechazado`
- **origen**: `sensor, boton, dashboard, horario, temporizador`
- **modo**: `vigilancia, horario_clase, mantenimiento`

Notas:
- En mantenimiento, el `estado` se reporta como `desarmado` y el `modo` como `mantenimiento`.
- El `id` del evento es un contador guardado en el ESP32. Sirve para descartar duplicados en el servidor.
- `ts` está en segundos desde 1970. Si el ESP32 aún no sincronizó la hora (NTP), el `ts` cae en el año 2000, y el suscriptor usa la hora del servidor en su lugar.
- `conexion` no lleva `ts` porque el Last Will lo publica el broker.

### Comandos del dashboard al ESP32

```json
{"cmd_id":"cmd-58018d74a0","usuario":"admin","accion":"cambiar_modo","valor":"horario_clase"}
```

| `accion` | `valor` | Notas |
|---|---|---|
| `armar` | no lleva | Se rechaza con `objeto_ausente` si el objeto no está |
| `desarmar` | no lleva | |
| `confirmar_alarma` | no lleva | Solo con alarma activa |
| `silenciar_alarma` | no lleva | Solo con alarma activa |
| `cambiar_modo` | `vigilancia`, `horario_clase` o `mantenimiento` | |

Reglas importantes:
- Todo comando **debe llevar `usuario`**. Si no, el ESP32 responde `accion_invalida`.
- El `cmd_id` debe ser **único**: el ESP32 ignora sin responder los últimos 20 que ya vio.
- Los comandos **no se publican con Retain**. Si quedara uno retenido, se ejecutaría en cada arranque.
- Errores posibles en el `ack`: `accion_invalida`, `modo_invalido`, `objeto_ausente`, `configuracion_invalida`.

### Configuración (tópico `config`, retenido)

```json
{"version":1,"ts":1796076400,"usuario":"admin",
 "vigilancia":{"armado_por_horario":true,"horario":{"inicio":"15:00","fin":"07:00"},
               "persistencia_s":5,"gracia_s":10},
 "horario_clase":{"franja":{"inicio":"07:00","fin":"15:00"},"ignorar_presencia":true},
 "mantenimiento":{"duracion_max_min":30},
 "alarmas":{"enfriamiento_s":30,"escalamiento_s":60}}
```

La `version` debe subir en cada envío. Todos los tiempos deben ser positivos y las franjas de vigilancia y horario de clase **no pueden solaparse**. Si no se cumple, el ESP32 responde `configuracion_invalida` y conserva la anterior. Los valores se guardan en `reglas.json` dentro del ESP32.

---

## 8. Modelo de datos

| Tabla | Para qué sirve | Campos principales |
|---|---|---|
| `dispositivos` | Cada ESP32 | `id, codigo, ubicacion, en_linea, ultima_conexion` |
| `usuarios` | Usuarios del dashboard | `id, usuario, contrasena_hash, rol` |
| `estados` | Cada cambio de estado | `dispositivo_id, ts, armado, modo, modo_anterior, estado, severidad, presencia, objeto_en_su_lugar, buzzer_silenciado` |
| `eventos` | Historial de eventos | `dispositivo_id, evento_id_esp32, ts, tipo, severidad, modo, origen, usuario_id, detalle` |
| `salud` | Monitoreo del dispositivo | `dispositivo_id, ts, uptime_s, mem_libre, rssi, pendientes` |
| `comandos` | Comandos enviados y su resultado | `dispositivo_id, cmd_id, ts, accion, valor, usuario_id, exito, detalle, ack_ts` |
| `configuraciones` | Versiones de las reglas | `dispositivo_id, version, ts, usuario_id`, tiempos y horarios, `exito, detalle, ack_ts` |

Claves de diseño:
- `comandos.exito` queda en `NULL` hasta que llega el `ack`. Así el dashboard distingue "pendiente" de "rechazado".
- `eventos` tiene una restricción de unicidad por dispositivo y `evento_id_esp32` para no duplicar eventos reenviados por QoS 1.
- Cada acción del dashboard queda ligada a un `usuario_id`.

---

## 9. Conectar el ESP32

### 9.1 En Wokwi

1. Abre el proyecto de Wokwi. Debe tener todos los archivos: `main.py, config.py, sensores.py, reglas.py, alarmas.py, red.py, protocolo.py, modos.py, configuracion.py, secretos.py, ssd1306.py` y `diagram.json`.
2. En `secretos.py` revisa que `PREFIJO_TOPICO` sea **idéntico** al `PREFIJO_TOPICO` del `.env`.
3. Pulsa ▶. En la consola serial deben salir, en orden: `WiFi conectado`, `Hora sincronizada por NTP` y `MQTT conectado a broker.hivemq.com`.
4. Con `suscriptor.py` corriendo, el dashboard debe mostrar "En línea" en unos segundos.

Controles del simulador:

| Elemento | Qué representa | Cómo se usa |
|---|---|---|
| Sensor blanco con cúpula (PIR) | Una persona cerca | Clic en el sensor y pulsar **Simulate motion**. Dura unos segundos |
| Interruptor deslizante | El objeto | Un lado es "en su lugar"; el otro es "retirado" |
| Botón verde | Botón físico del equipo | Clic |

Wokwi corre más lento que el tiempo real. Los primeros 5 s tras dar ▶ el PIR no cuenta.

### 9.2 En un ESP32 real

1. Instala MicroPython en la placa y copia los archivos con Thonny.
2. En `secretos.py` pon el nombre y la contraseña reales de tu Wi-Fi (`WIFI_SSID`, `WIFI_PASSWORD`).
3. En `config.py` pon `ESTABILIZACION_PIR_MS = 60000`, que es el tiempo real de calibración del PIR.
4. Si falta la librería MQTT, instálala desde Thonny: `import mip; mip.install("umqtt.simple")`.
5. Verifica que el sensor IR dé 0 con el objeto presente. Si tu módulo da el valor contrario, cambia `OBJETO_PRESENTE` en `config.py`.

### 9.3 Broker propio con autenticación (recomendado para la entrega final)

El broker público de HiveMQ no tiene autenticación: quien conozca el prefijo puede mandar comandos. Para la entrega final usa Mosquitto en la PC del servidor, con usuario y contraseña:

1. Instala Mosquitto y crea el usuario: `mosquitto_passwd -c passwd tu_usuario`.
2. En `mosquitto.conf`:
   ```
   listener 1883
   allow_anonymous false
   password_file ruta/al/archivo/passwd
   ```
3. En el `.env`: `MQTT_BROKER=IP_DE_LA_PC`, `MQTT_USER` y `MQTT_PASS`.
4. En `secretos.py` del ESP32: `BROKER = "IP_DE_LA_PC"`, `MQTT_USUARIO` y `MQTT_CLAVE`.
5. Con un broker propio, deja `PREFIJO_TOPICO` vacío en ambos lados si lo prefieres.
6. El ESP32 y la PC deben estar en la misma red, y el firewall debe permitir el puerto 1883. Usa la IP real de la PC, no `localhost`.

Wokwi **no puede alcanzar** un broker en tu PC local: para el simulador sigue usando el broker público.

---

## 10. Probar el sistema

Empieza con el sistema desarmado y todo conectado (suscriptor, dashboard y Wokwi).

| # | Haz esto | Debe pasar |
|---|---|---|
| 1 | Dashboard: **Armar** | LED verde fijo, estado `armado` |
| 2 | PIR: movimiento por menos de 5 s | No pasa nada |
| 3 | PIR: movimiento sostenido más de 5 s | Estado `aviso`, LED amarillo, evento `aproximacion` |
| 4 | Interruptor: retirar el objeto | `alerta` y, a los 10 s, `alarma` con buzzer |
| 5 | Dashboard: **Silenciar buzzer** | El buzzer calla, la alarma sigue |
| 6 | Dashboard: **Confirmar alarma** | Estado `confirmada` |
| 7 | Interruptor: devolver el objeto | Vuelve a `armado` |
| 8 | Dashboard: modo **Horario de clase** y PIR sostenido | No hay aviso |
| 9 | Dashboard: modo **Mantenimiento** | Los 4 botones de control se desactivan; retirar el objeto no genera alarma |
| 10 | Dashboard: **Desarmar**, retirar el objeto y pulsar **Armar** | Se rechaza (`objeto_ausente`) |

Comprobaciones en la base de datos:

```sql
SELECT ts, tipo, severidad, origen FROM eventos ORDER BY id DESC LIMIT 10;
SELECT cmd_id, accion, valor, exito, detalle FROM comandos ORDER BY id DESC LIMIT 5;
```

También se puede probar el ESP32 solo, sin el dashboard, con el cliente web de HiveMQ (https://www.hivemq.com/demos/websocket-client/): suscríbete a `PREFIJO/proteccion/esp32-01/#` y publica comandos en `PREFIJO/proteccion/esp32-01/comando` con QoS 1 y Retain desmarcado. En los comandos usa `"usuario":"admin"` (un usuario que exista en la tabla `usuarios`).

---

## 11. Solución de problemas

| Síntoma | Causa y solución |
|---|---|
| El dashboard no muestra datos | Revisa que `suscriptor.py` esté corriendo y que el prefijo sea igual en el `.env` y en `secretos.py` |
| `password authentication failed` | Contraseña incorrecta en `DB_PASSWORD`. Compárala con la del usuario `app_proteccion` |
| `permission denied for table` | Ejecuta de nuevo los `GRANT` del apartado 4.5 |
| `NotNullViolation ... «ts» ... «comandos»` | Falta `ALTER TABLE comandos ALTER COLUMN ts SET DEFAULT now();` (apartado 4.5) |
| `CallbackAPIVersion` no existe | `paho-mqtt` es de la versión 1. Ejecuta `pip install -r requirements.txt` con `paho-mqtt>=2.0` |
| "El dispositivo no respondió" | Wokwi detenido, `suscriptor.py` apagado o prefijo distinto |
| Un comando no responde | El `cmd_id` estaba repetido. El dashboard genera ids únicos solos |
| `MQTT desconectado: -1` una y otra vez en el ESP32 | Otra persona usa el mismo prefijo. Cada uno debe usar uno propio |
| Los eventos nuevos no aparecen tras reiniciar Wokwi | El contador de eventos del ESP32 se reinicia y la BD descarta los repetidos. Ejecuta `TRUNCATE eventos RESTART IDENTITY;` antes de cada simulación |
| El sistema se arma o cambia de modo solo al arrancar | Se publicó un comando con Retain. Publica un mensaje vacío con Retain en `.../comando` para borrarlo |
| El evento de un comando no se guarda | El `usuario` del comando no existe en la tabla `usuarios` |
| El botón físico no hace nada | El sistema está en mantenimiento. Cambia de modo desde el dashboard |
| Fecha del año 2000 en un mensaje | Normal en los primeros segundos, antes de sincronizar la hora |

---

## 12. Seguridad y privacidad

- Credenciales (`.env`, `secretos.py`) fuera del código principal y fuera del repositorio. Usa contraseñas propias y una `SECRET_KEY` generada.
- Acceso al dashboard con usuario y contraseña (hash con Werkzeug). Cada comando y cada configuración queda registrado con el usuario que lo hizo.
- Las consultas a la base de datos están parametrizadas.
- El broker público de pruebas no tiene autenticación: para la entrega final usa uno propio con usuario y contraseña (apartado 9.3).
- El sistema no usa cámaras ni micrófonos y no identifica personas. Las personas presentes deben saber que el sistema está funcionando (aviso visible).
- Es un prototipo educativo. Si se usara en otro contexto, quedarían riesgos de seguridad (broker sin cifrado TLS, sin respaldo de energía, sin sirena independiente) y de privacidad que habría que evaluar.

---

## 13. Pendientes y mejoras futuras

- Formulario del dashboard para editar reglas, tiempos y horarios (publicar en el tópico `config` y guardar en la tabla `configuraciones`).
- Confirmar con el equipo del dispositivo el almacenamiento temporal en el ESP32 cuando no hay conexión (el campo `pendientes` ya viaja en `salud`).
- Cifrado TLS y autenticación en el broker.
- Armado y desarmado automático por horario (campo `armado_por_horario` de la configuración).
