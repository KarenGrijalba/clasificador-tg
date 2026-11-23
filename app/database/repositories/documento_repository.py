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
			"SELECT code, is_active FROM documents WHERE sha256 = %s",
			(sha256,),
		).fetchone()

def obtener_pdf_documento(code):
	"""Obtiene el nombre original y el PDF almacenado para reprocesarlo."""
	with get_connection() as connection:
		return connection.execute(
			"SELECT original_filename, pdf_data, is_active FROM documents WHERE code = %s",
			(code,),
		).fetchone()

def _mapear_documento(row):
	(
		code,
		original_filename,
		title,
		summary,
		authors,
		publication_year,
		keywords,
		page_count,
		status,
		processing_stage,
		processing_error,
		uploaded_at,
		updated_at,
		is_active,
		category_id,
		category_name,
		predicted_category_id,
		predicted_category_name,
		confidence,
		review_threshold,
	) = row
	return {
		"codigo": code,
		"nombre_original": original_filename,
		"titulo": title,
		"resumen": summary,
		"autores": authors or [],
		"anio_publicacion": publication_year,
		"palabras_clave": keywords or [],
		"cantidad_paginas": page_count,
		"estado": status,
		"etapa_procesamiento": processing_stage,
		"error_procesamiento": processing_error,
		"fecha_carga": uploaded_at,
		"fecha_actualizacion": updated_at,
		"activo": is_active,
		"categoria_id": category_id,
		"categoria_nombre": category_name,
		"categoria_predicha_id": predicted_category_id,
		"categoria_predicha_nombre": predicted_category_name,
		"confianza": confidence,
		"umbral_revision": review_threshold,
	}


_CONSULTA_DOCUMENTO = """
	SELECT d.code, d.original_filename, d.title, d.summary,
	       COALESCE(author_data.names, ARRAY[]::TEXT[]),
	       d.publication_year, d.keywords, d.page_count, d.status,
	       d.processing_stage, d.processing_error, d.uploaded_at, d.updated_at,
	       d.is_active, d.category_id, c.name,
	       dc.predicted_category_id, predicted_category.name,
	       dc.confidence, dc.review_threshold
	FROM documents AS d
	LEFT JOIN public.categories AS c ON c.id = d.category_id
	LEFT JOIN public.document_classifications AS dc
	  ON dc.document_id = d.id
	LEFT JOIN public.categories AS predicted_category
	  ON predicted_category.id = dc.predicted_category_id
	LEFT JOIN LATERAL (
		SELECT array_agg(a.name ORDER BY da.position) AS names
		FROM document_authors AS da
		JOIN authors AS a ON a.id = da.author_id
		WHERE da.document_id = d.id
	) AS author_data ON TRUE
	"""


def obtener_documento_activo(code):
	with get_connection() as connection:
		row = connection.execute(
			_CONSULTA_DOCUMENTO + " WHERE d.code = %s AND d.is_active",
			(code,),
		).fetchone()
	return _mapear_documento(row) if row else None


def asignar_categoria_documento(code, category_id):
	with get_connection() as connection:
		documento = connection.execute(
			"SELECT id, is_active FROM documents WHERE code = %s FOR UPDATE",
			(code,),
		).fetchone()
		if documento is None:
			return "documento_no_encontrado", None
		if not documento[1]:
			return "documento_inactivo", None

		if category_id is not None:
			categoria = connection.execute(
				"""
				SELECT is_active
				FROM public.categories
				WHERE id = %s
				FOR SHARE
				""",
				(category_id,),
			).fetchone()
			if categoria is None:
				return "categoria_no_encontrada", None
			if not categoria[0]:
				return "categoria_inactiva", None

		connection.execute(
			"""
			UPDATE documents
			SET category_id = %s, updated_at = now()
			WHERE code = %s
			""",
			(category_id, code),
		)
		row = connection.execute(
			_CONSULTA_DOCUMENTO + " WHERE d.code = %s",
			(code,),
		).fetchone()
	return "ok", _mapear_documento(row)


def _buscar_documentos(
	query,
	limit,
	offset,
	incluir_inactivos,
	category_id=None,
	activo=None,
	orden_fecha_carga=False,
):
	pattern = f"%{query.strip()}%" if query and query.strip() else None
	estado = True if not incluir_inactivos else activo
	search_cte = "WITH filtro AS (SELECT %s::text AS pattern) "
	search_clause = """
		(
			filtro.pattern IS NULL
			OR d.code ILIKE filtro.pattern
			OR d.original_filename ILIKE filtro.pattern
			OR COALESCE(d.title, '') ILIKE filtro.pattern
			OR COALESCE(d.publication_year::text, '') ILIKE filtro.pattern
			OR array_to_string(d.keywords, ' ') ILIKE filtro.pattern
			OR EXISTS (
				SELECT 1
				FROM document_authors AS da
				JOIN authors AS a ON a.id = da.author_id
				WHERE da.document_id = d.id
				  AND a.name ILIKE filtro.pattern
			)
		)
		"""
	with get_connection() as connection:
		total = connection.execute(
			search_cte
			+ "SELECT COUNT(*) FROM documents AS d "
			+ "LEFT JOIN public.document_classifications AS dc "
			+ "ON dc.document_id = d.id CROSS JOIN filtro "
			+ "WHERE (%s OR d.is_active) "
			+ "AND (%s::bigint IS NULL OR "
			+ "COALESCE(d.category_id, dc.predicted_category_id) = %s) AND "
			+ "(%s::boolean IS NULL OR d.is_active = %s) AND "
			+ search_clause,
			(
				pattern,
				incluir_inactivos,
				category_id,
				category_id,
				estado,
				estado,
			),
		).fetchone()[0]
		rows = connection.execute(
			search_cte
			+ _CONSULTA_DOCUMENTO
			+ " CROSS JOIN filtro WHERE (%s OR d.is_active) "
			+ "AND (%s::bigint IS NULL OR "
			+ "COALESCE(d.category_id, dc.predicted_category_id) = %s) AND "
			+ "(%s::boolean IS NULL OR d.is_active = %s) AND "
			+ search_clause
			+ (
				" ORDER BY d.uploaded_at DESC, d.id DESC"
				if orden_fecha_carga
				else " ORDER BY d.code ASC, d.id ASC"
			)
			+ " LIMIT %s OFFSET %s",
			(
				pattern,
				incluir_inactivos,
				category_id,
				category_id,
				estado,
				estado,
				limit,
				offset,
			),
		).fetchall()
	return total, [_mapear_documento(row) for row in rows]


def buscar_documentos_activos(query, limit, offset, category_id=None):
	return _buscar_documentos(query, limit, offset, False, category_id)


def listar_documentos_admin(
	limit,
	offset,
	category_id=None,
	activo=None,
	orden_fecha_carga=False,
):
	return _buscar_documentos(
		None,
		limit,
		offset,
		True,
		category_id,
		activo,
		orden_fecha_carga,
	)


def obtener_estados_procesamiento_documentos(codigos):
	with get_connection() as connection:
		rows = connection.execute(
			"""
			SELECT code, status, processing_stage, processing_error
			FROM public.documents
			WHERE code = ANY(%s)
			ORDER BY code
			""",
			(codigos,),
		).fetchall()
	return [
		{
			"codigo": code,
			"estado": status,
			"etapa_procesamiento": stage,
			"error_procesamiento": error,
		}
		for code, status, stage, error in rows
	]


def buscar_documentos_admin(
	query,
	limit,
	offset,
	category_id=None,
	activo=None,
):
	return _buscar_documentos(query, limit, offset, True, category_id, activo)


def cambiar_estado_activo(code, is_active):
	with get_connection() as connection:
		row = connection.execute(
			"SELECT id, is_active FROM documents WHERE code = %s FOR UPDATE",
			(code,),
		).fetchone()
		if row is None:
			return None
		document_id, current_state = row
		if current_state != is_active:
			connection.execute(
				"""
				UPDATE documents
				SET is_active = %s, updated_at = NOW()
				WHERE id = %s
				""",
				(is_active, document_id),
			)
	return {
		"codigo": code,
		"activo": is_active,
		"cambio": current_state != is_active,
	}


def eliminar_documento(code):
	with get_connection() as connection:
		document = connection.execute(
			"SELECT id FROM documents WHERE code = %s FOR UPDATE",
			(code,),
		).fetchone()
		if document is None:
			return False
		document_id = document[0]
		connection.execute(
			"UPDATE representation_runs SET is_active = false WHERE is_active"
		)
		connection.execute(
			"DELETE FROM document_classifications WHERE document_id = %s",
			(document_id,),
		)
		author_ids = [
			row[0]
			for row in connection.execute(
				"SELECT author_id FROM document_authors WHERE document_id = %s",
				(document_id,),
			).fetchall()
		]

		connection.execute(
			"DELETE FROM representation_documents WHERE document_id = %s",
			(document_id,),
		)
		connection.execute(
			"DELETE FROM document_authors WHERE document_id = %s",
			(document_id,),
		)
		connection.execute(
			"DELETE FROM document_tokens WHERE document_id = %s",
			(document_id,),
		)
		connection.execute(
			"DELETE FROM document_texts WHERE document_id = %s",
			(document_id,),
		)
		connection.execute("DELETE FROM documents WHERE id = %s", (document_id,))
		if author_ids:
			connection.execute(
				"""
				DELETE FROM authors AS a
				WHERE a.id = ANY(%s)
				  AND NOT EXISTS (
					SELECT 1 FROM document_authors AS da
					WHERE da.author_id = a.id
				  )
				""",
				(author_ids,),
			)
	return True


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

def actualizar_metadatos_documento(
	code,
	title,
	summary,
	authors,
	year,
	keywords,
	updated_at,
	*,
	preservar_resumen=False,
):
	with get_connection() as connection:
		document = connection.execute(
			"""
			UPDATE documents
			SET title = %s,
				summary = CASE WHEN %s THEN summary ELSE %s END,
				publication_year = %s,
				keywords = %s, updated_at = %s
			WHERE code = %s AND is_active
			RETURNING id
			""",
			(
				title,
				preservar_resumen,
				summary,
				year,
				keywords,
				updated_at,
				code,
			),
		).fetchone()
		if document is None:
			raise ValueError(
				f"Documento {code} no existe o está inactivo en PostgreSQL"
			)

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
			WHERE code = %s AND is_active
			""",
			(database_status, stage, error, updated_at, code),
		)
		if result.rowcount == 0:
			raise ValueError(f"Documento {code} no existe en PostgreSQL")
