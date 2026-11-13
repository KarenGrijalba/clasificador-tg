"""Consultas y persistencia de documentos."""

from app.database.db import get_connection


def generar_nuevo_codigo():
	"""Asigna un código único usando una secuencia de PostgreSQL."""
	with get_connection() as connection:
		connection.execute("SELECT pg_advisory_xact_lock(%s)", (3743,))
		connection.execute(
			"CREATE SEQUENCE IF NOT EXISTS document_code_seq START WITH 1"
		)
		maximo_existente = connection.execute(
			"""
			SELECT COALESCE(MAX(split_part(code, '-', 3)::BIGINT), 0)
			FROM documents
			WHERE code ~ '^TG-3743-[0-9]+$'
			"""
		).fetchone()[0]
		connection.execute(
			"SELECT setval('document_code_seq', %s, %s)",
			(maximo_existente if maximo_existente else 1, maximo_existente > 0),
		)
		consecutivo = connection.execute(
			"SELECT nextval('document_code_seq')"
		).fetchone()[0]
	return f"TG-3743-{consecutivo:04d}"

def documento_existe_por_hash(sha256):
	with get_connection() as connection:
		return connection.execute(
			"SELECT code FROM documents WHERE sha256 = %s",
			(sha256,),
		).fetchone()

def obtener_pdf_documento(code):
	"""Obtiene el nombre original y el PDF almacenado para reprocesarlo."""
	with get_connection() as connection:
		return connection.execute(
			"SELECT original_filename, pdf_data FROM documents WHERE code = %s",
			(code,),
		).fetchone()

def guardar_documento(documento, pdf_data):
	"""Guarda el PDF y sus metadatos iniciales en una transacción."""
	with get_connection() as connection:
		connection.execute(
			"""
			INSERT INTO documents (
				code, original_filename, pdf_data, sha256, page_count,
				title, publication_year, keywords, status, processing_stage,
				processing_error, uploaded_at, updated_at
			) VALUES (
				%(code)s, %(original_filename)s, %(pdf_data)s, %(sha256)s,
				%(page_count)s, NULL, NULL, ARRAY[]::TEXT[], 'uploaded', 'carga', NULL,
				%(uploaded_at)s, %(updated_at)s
			)
			""",
			{
				"code": documento["id_documento"],
				"original_filename": documento["nombre_original"],
				"pdf_data": pdf_data,
				"sha256": documento["hash"],
				"page_count": documento["paginas"],
				"uploaded_at": documento["fecha_carga"],
				"updated_at": documento["fecha_actualizacion"],
			},
		)

def actualizar_metadatos_documento(code, title, authors, year, keywords, updated_at):
	with get_connection() as connection:
		document = connection.execute(
			"""
			UPDATE documents
			SET title = %s, publication_year = %s, keywords = %s, updated_at = %s
			WHERE code = %s
			RETURNING id
			""",
			(title, year, keywords, updated_at, code),
		).fetchone()
		if document is None:
			raise ValueError(f"Documento {code} no existe en PostgreSQL")

		document_id = document[0]
		connection.execute(
			"DELETE FROM document_authors WHERE document_id = %s",
			(document_id,),
		)
		for position, name in enumerate(authors):
			author_id = connection.execute(
				"""
				INSERT INTO authors (name)
				VALUES (%s)
				ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
				RETURNING id
				""",
				(name,),
			).fetchone()[0]
			connection.execute(
				"""
				INSERT INTO document_authors (document_id, author_id, position)
				VALUES (%s, %s, %s)
				""",
				(document_id, author_id, position),
			)

def actualizar_estado_documento_db(code, status, stage, error, updated_at):
	status_map = {
		"cargado": "uploaded",
		"procesando": "processing",
		"preprocesado": "processing",
		"procesado": "processed",
		"error": "error",
	}
	database_status = status_map.get(status)
	if database_status is None:
		raise ValueError(f"Estado de documento no reconocido: {status}")

	with get_connection() as connection:
		result = connection.execute(
			"""
			UPDATE documents
			SET status = %s, processing_stage = %s,
				processing_error = %s, updated_at = %s
			WHERE code = %s
			""",
			(database_status, stage, error, updated_at, code),
		)
		if result.rowcount == 0:
			raise ValueError(f"Documento {code} no existe en PostgreSQL")
