"""Acceso y persistencia de datos en PostgreSQL."""

import os

import psycopg
from psycopg.types.json import Jsonb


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


def execute_many(connection, query, parameters):
	with connection.cursor() as cursor:
		cursor.executemany(query, parameters)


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


def guardar_texto_documento(code, extracted_text, cleaned_text):
	with get_connection() as connection:
		document_id = connection.execute(
			"SELECT id FROM documents WHERE code = %s",
			(code,),
		).fetchone()
		if document_id is None:
			raise ValueError(f"Documento {code} no existe en PostgreSQL")

		connection.execute(
			"""
			INSERT INTO document_texts (document_id, extracted_text, cleaned_text)
			VALUES (%s, %s, %s)
			ON CONFLICT (document_id) DO UPDATE SET
				extracted_text = EXCLUDED.extracted_text,
				cleaned_text = EXCLUDED.cleaned_text
			""",
			(document_id[0], extracted_text, cleaned_text),
		)


def guardar_tokens_documento(code, tokens, stems):
	with get_connection() as connection:
		document_id = connection.execute(
			"SELECT id FROM documents WHERE code = %s",
			(code,),
		).fetchone()
		if document_id is None:
			raise ValueError(f"Documento {code} no existe en PostgreSQL")

		connection.execute(
			"DELETE FROM document_tokens WHERE document_id = %s",
			(document_id[0],),
		)
		execute_many(connection,
			"""
			INSERT INTO document_tokens (document_id, position, token, stem)
			VALUES (%s, %s, %s, %s)
			""",
			[
				(document_id[0], position, token, stems[position] if position < len(stems) else "")
				for position, token in enumerate(tokens)
			],
		)


def obtener_documentos_pln():
	with get_connection() as connection:
		rows = connection.execute(
			"""
			SELECT d.code,
				   array_agg(t.token ORDER BY t.position) AS tokens
			FROM documents AS d
			JOIN document_tokens AS t ON t.document_id = d.id
			GROUP BY d.id, d.code
			ORDER BY d.id
			"""
		).fetchall()
	return [
		{"id_documento": code, "tokens_filtrados": tokens}
		for code, tokens in rows
	]


def guardar_representaciones(representaciones, document_codes):
	"""Guarda matrices dispersas y vocabularios en una transacción."""
	with get_connection() as connection:
		document_rows = connection.execute(
			"SELECT id, code FROM documents WHERE code = ANY(%s)",
			(document_codes,),
		).fetchall()
		ids_by_code = {code: document_id for document_id, code in document_rows}
		missing_codes = set(document_codes) - ids_by_code.keys()
		if missing_codes:
			raise ValueError(
				"Documentos no encontrados en PostgreSQL: "
				+ ", ".join(sorted(missing_codes))
			)

		for technique, vectorizer, matrix in representaciones:
			connection.execute(
				"UPDATE representation_runs SET is_active = false WHERE technique = %s AND is_active",
				(technique,),
			)
			run_id = connection.execute(
				"""
				INSERT INTO representation_runs (technique, parameters, is_active)
				VALUES (%s, %s, false)
				RETURNING id
				""",
				(
					technique,
					Jsonb({
						key: value.__name__ if isinstance(value, type) else value
						for key, value in vectorizer.get_params().items()
					}),
				),
			).fetchone()[0]

			execute_many(connection,
				"""
				INSERT INTO representation_documents (run_id, document_id, row_index)
				VALUES (%s, %s, %s)
				""",
				[
					(run_id, ids_by_code[code], row_index)
					for row_index, code in enumerate(document_codes)
				],
			)

			terms_by_index = sorted(
				vectorizer.vocabulary_.items(),
				key=lambda item: item[1],
			)
			idf_values = getattr(vectorizer, "idf_", None)
			execute_many(connection,
				"""
				INSERT INTO representation_vocabulary
					(run_id, column_index, term, idf_value)
				VALUES (%s, %s, %s, %s)
				""",
				[
					(
						run_id,
						column_index,
						term,
						float(idf_values[column_index]) if idf_values is not None else None,
					)
					for term, column_index in terms_by_index
				],
			)

			sparse_matrix = matrix.tocoo()
			execute_many(connection,
				"""
				INSERT INTO document_term_weights
					(run_id, document_id, column_index, value)
				VALUES (%s, %s, %s, %s)
				""",
				[
					(
						run_id,
						ids_by_code[document_codes[row_index]],
						int(column_index),
						float(value),
					)
					for row_index, column_index, value in zip(
						sparse_matrix.row,
						sparse_matrix.col,
						sparse_matrix.data,
					)
				],
			)
			connection.execute(
				"UPDATE representation_runs SET is_active = true WHERE id = %s",
				(run_id,),
			)
