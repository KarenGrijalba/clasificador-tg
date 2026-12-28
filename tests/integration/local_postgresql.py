"""Configuración protegida para pruebas de lectura en PostgreSQL local."""

import ipaddress
import os
from pathlib import Path


_RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
_RUTA_ENV = _RAIZ_PROYECTO / ".env"
_VARIABLES_POSTGRES = (
    "PGHOST",
    "PGPORT",
    "PGDATABASE",
    "PGUSER",
    "PGPASSWORD",
)

if not _RUTA_ENV.is_file():
    raise RuntimeError("Se requiere .env para las pruebas de PostgreSQL local.")

_VALORES_ENV = {}
for _linea in _RUTA_ENV.read_text(encoding="utf-8-sig").splitlines():
    _linea = _linea.strip()
    if not _linea or _linea.startswith("#") or "=" not in _linea:
        continue
    _clave, _valor = _linea.split("=", 1)
    _VALORES_ENV[_clave.strip()] = _valor.strip().strip("\"'")

if any(not _VALORES_ENV.get(clave) for clave in _VARIABLES_POSTGRES):
    raise RuntimeError(
        "Faltan variables PG* para conectar con PostgreSQL local."
    )

_host = _VALORES_ENV["PGHOST"].strip("[]").lower()
if _host not in {"localhost", "127.0.0.1", "::1"}:
    raise RuntimeError(
        "Las pruebas requieren un PGHOST local; no se intentó conectar."
    )

for _clave in _VARIABLES_POSTGRES:
    os.environ[_clave] = _VALORES_ENV[_clave]
os.environ["DATABASE_URL"] = ""
os.environ["PGOPTIONS"] = "-c default_transaction_read_only=on"
BASE_DATOS_LOCAL = _VALORES_ENV["PGDATABASE"]

from app.database.db import get_connection


def comprobar_conexion_local():
    with get_connection() as connection:
        servidor, base_datos, solo_lectura = connection.execute(
            """
            SELECT inet_server_addr()::text,
                   current_database(),
                   current_setting('default_transaction_read_only')
            """
        ).fetchone()
        tablas = {
            row[0]
            for row in connection.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN (
                      'categories',
                      'documents',
                      'document_classifications'
                  )
                """
            ).fetchall()
        }

    if not servidor or not ipaddress.ip_interface(servidor).ip.is_loopback:
        raise RuntimeError(
            "La conexión no corresponde a un servidor PostgreSQL local."
        )
    if base_datos != BASE_DATOS_LOCAL:
        raise RuntimeError(
            "La conexión no corresponde a la base local configurada."
        )
    if solo_lectura != "on":
        raise RuntimeError(
            "La conexión de pruebas no está protegida como solo lectura."
        )
    if tablas != {
        "categories",
        "documents",
        "document_classifications",
    }:
        raise RuntimeError(
            "Faltan tablas requeridas en el esquema public de la base local."
        )
