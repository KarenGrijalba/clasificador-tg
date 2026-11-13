"""Conexion a PostgreSQL."""

import os

import psycopg

from app.core.config import cargar_variables_entorno


cargar_variables_entorno()


def get_connection():
	"""Abre una conexión usando DATABASE_URL o las variables PG* del entorno."""
	database_url = os.getenv("DATABASE_URL")
	if database_url:
		return psycopg.connect(database_url)

	return psycopg.connect(
		host=os.getenv("PGHOST", "localhost"),
		port=os.getenv("PGPORT", "5432"),
		dbname=os.getenv("PGDATABASE", "clasificador_db"),
		user=os.getenv("PGUSER", "postgres"),
		password=os.getenv("PGPASSWORD", ""),
	)
