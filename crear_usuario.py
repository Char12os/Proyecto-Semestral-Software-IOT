"""Crea un usuario del dashboard (o cambia su clave) guardandola como hash.
Uso:  python crear_usuario.py
"""
from getpass import getpass
from werkzeug.security import generate_password_hash
import db

usuario = input("Usuario (por ejemplo admin): ").strip()
rol = input("Rol (administrador/operador) [administrador]: ").strip() or "administrador"
clave = getpass("Contrasena: ")
if getpass("Repite la contrasena: ") != clave or not clave:
    raise SystemExit("Las contrasenas no coinciden o estan vacias.")

with db.conectar() as con:
    con.execute(
        """INSERT INTO usuarios (usuario, contrasena_hash, rol) VALUES (%s, %s, %s)
           ON CONFLICT (usuario) DO UPDATE
           SET contrasena_hash = EXCLUDED.contrasena_hash, rol = EXCLUDED.rol""",
        (usuario, generate_password_hash(clave, method="pbkdf2:sha256"), rol),
    )
print(f"Usuario '{usuario}' guardado.")
