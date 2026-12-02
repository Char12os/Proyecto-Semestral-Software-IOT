-- Base de datos del sistema de proteccion de objetos (PostgreSQL)
-- Ejecutar conectado a la base "proteccion":  psql -U postgres -d proteccion -f esquema_proteccion_postgres.sql

CREATE TABLE dispositivos (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo          TEXT        NOT NULL UNIQUE,          -- "dispositivo" en los mensajes (esp32-01)
    ubicacion       TEXT,
    en_linea        BOOLEAN     NOT NULL DEFAULT FALSE,   -- conexion: online = TRUE
    ultima_conexion TIMESTAMPTZ                           -- la marca el servidor al recibir "conexion"
);

CREATE TABLE usuarios (
    id              INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    usuario         TEXT NOT NULL UNIQUE,
    contrasena_hash TEXT NOT NULL,
    rol             TEXT NOT NULL CHECK (rol IN ('administrador','operador'))
);

CREATE TABLE eventos (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id  INTEGER     NOT NULL REFERENCES dispositivos(id),
    evento_id_esp32 INTEGER     NOT NULL,                 -- "id" del mensaje (contador del ESP32)
    ts              TIMESTAMPTZ NOT NULL,
    tipo            TEXT NOT NULL CHECK (tipo IN (
        'aproximacion','retiro_objeto','alarma_activada','regreso_objeto',
        'alarma_confirmada','alarma_silenciada','alarma_escalada',
        'cambio_modo','armado','desarmado','armado_rechazado')),
    severidad       TEXT NOT NULL CHECK (severidad IN (
        'ninguna','aviso','alerta','critica')),
    modo            TEXT NOT NULL CHECK (modo IN (
        'vigilancia','horario_clase','mantenimiento')),
    origen          TEXT NOT NULL CHECK (origen IN (
        'sensor','boton','dashboard','horario','temporizador')),
    usuario_id      INTEGER REFERENCES usuarios(id),      -- "usuario" del mensaje
    detalle         TEXT,
    UNIQUE (dispositivo_id, evento_id_esp32),
    CHECK (origen <> 'dashboard' OR usuario_id IS NOT NULL)
);
CREATE INDEX idx_eventos_ts ON eventos (ts DESC);

CREATE TABLE estados (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id     INTEGER     NOT NULL REFERENCES dispositivos(id),
    ts                 TIMESTAMPTZ NOT NULL,
    armado             BOOLEAN     NOT NULL,
    modo               TEXT NOT NULL CHECK (modo IN (
        'vigilancia','horario_clase','mantenimiento')),
    modo_anterior      TEXT CHECK (modo_anterior IS NULL OR modo_anterior IN (
        'vigilancia','horario_clase','mantenimiento')),
    estado             TEXT NOT NULL CHECK (estado IN (
        'desarmado','armado','aviso','alerta','alarma','confirmada')),
    severidad          TEXT NOT NULL CHECK (severidad IN (
        'ninguna','aviso','alerta','critica')),
    presencia          BOOLEAN     NOT NULL,
    objeto_en_su_lugar BOOLEAN     NOT NULL,
    buzzer_silenciado  BOOLEAN     NOT NULL
);
CREATE INDEX idx_estados_ts ON estados (ts DESC);

CREATE TABLE salud (
    id             BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id INTEGER     NOT NULL REFERENCES dispositivos(id),
    ts             TIMESTAMPTZ NOT NULL,
    uptime_s       INTEGER     NOT NULL,
    mem_libre      INTEGER     NOT NULL,
    rssi           INTEGER     NOT NULL,
    pendientes     INTEGER     NOT NULL DEFAULT 0
);
CREATE INDEX idx_salud_ts ON salud (ts DESC);

CREATE TABLE comandos (
    id             INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id INTEGER     NOT NULL REFERENCES dispositivos(id),
    cmd_id         TEXT        NOT NULL UNIQUE,
    ts             TIMESTAMPTZ NOT NULL,
    accion         TEXT        NOT NULL CHECK (accion IN (
        'armar','desarmar','cambiar_modo',
        'confirmar_alarma','silenciar_alarma')),
    valor          TEXT,                                  -- solo en cambiar_modo
    usuario_id     INTEGER     NOT NULL REFERENCES usuarios(id),
    exito          BOOLEAN,                               -- "resultado" del ack: ok = TRUE, error = FALSE
    detalle        TEXT CHECK (detalle IS NULL OR detalle IN (
        'objeto_ausente','accion_invalida','modo_invalido','configuracion_invalida')),
    ack_ts         TIMESTAMPTZ,
    CHECK (accion <> 'cambiar_modo' OR valor IN (
        'vigilancia','horario_clase','mantenimiento'))
);

CREATE TABLE configuraciones (
    id                 INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dispositivo_id     INTEGER     NOT NULL REFERENCES dispositivos(id),
    version            INTEGER     NOT NULL,
    ts                 TIMESTAMPTZ NOT NULL,
    usuario_id         INTEGER     NOT NULL REFERENCES usuarios(id),
    armado_por_horario BOOLEAN     NOT NULL,
    armado_inicio      TIME,                              -- vigilancia.horario.inicio
    armado_fin         TIME,                              -- vigilancia.horario.fin
    persistencia_s     INTEGER     NOT NULL CHECK (persistencia_s > 0),
    gracia_s           INTEGER     NOT NULL CHECK (gracia_s > 0),
    clase_inicio       TIME,                              -- horario_clase.franja.inicio
    clase_fin          TIME,                              -- horario_clase.franja.fin
    ignorar_presencia  BOOLEAN     NOT NULL,
    duracion_max_min   INTEGER     NOT NULL CHECK (duracion_max_min > 0),
    enfriamiento_s     INTEGER     NOT NULL CHECK (enfriamiento_s >= 0),
    escalamiento_s     INTEGER     NOT NULL CHECK (escalamiento_s > 0),
    exito              BOOLEAN,                           -- ack con cmd_id = cfg-<version>
    detalle            TEXT,
    ack_ts             TIMESTAMPTZ,
    UNIQUE (dispositivo_id, version)
);
