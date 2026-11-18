"""Configuracion del entorno de la aplicacion."""

import os
from pathlib import Path


def cargar_variables_entorno():
	"""Carga variables de entorno desde un archivo .env en la raíz del proyecto
	si no están ya definidas en el entorno."""
	env_path = Path(__file__).resolve().parents[2] / ".env"
	if env_path.exists():
		with env_path.open("r", encoding="utf-8") as f:
			for linea in f:
				linea = linea.strip()
				if not linea or linea.startswith("#"):
					continue
				if "=" in linea:
					clave, valor = linea.split("=", 1)
					clave = clave.strip()
					valor = valor.strip()
					os.environ.setdefault(clave, valor)


def es_entorno_desarrollo():
	cargar_variables_entorno()
	return os.getenv("APP_ENV", "production").strip().lower() == "development"

