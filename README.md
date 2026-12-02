# Dashboard del sistema de proteccion de objetos

Dashboard web (Flask + PostgreSQL) del Proyecto 3 - Desarrollo de Software VIII, UTP.

## Instalacion (Windows)
1. `python -m venv .venv`
2. `.venv\Scripts\activate`
3. `pip install -r requirements.txt`
4. Copiar `.env.example` a `.env` y completar los datos de la base de datos.
5. Crear la base con `esquema_proteccion_postgres.sql` (ver informe, seccion 2.5).
6. `python crear_usuario.py` para crear el usuario del dashboard.
7. (Opcional) `python simular_datos.py` para cargar datos de prueba.
8. `python app.py` y abrir http://127.0.0.1:5000

## Archivos
- `app.py`: rutas del dashboard (login, inicio, historial, CSV, API de estado).
- `db.py`: conexion y consultas a PostgreSQL.
- `crear_usuario.py`: crea usuarios con la contrasena guardada como hash.
- `templates/` y `static/`: paginas y estilos.

Las credenciales viven en `.env`, que no se sube al repositorio.
