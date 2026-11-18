"""Consultas y persistencia de textos y tokens."""

from app.database.db import get_connection
from app.database.repositories.helpers import execute_many


def guardar_texto_documento(code, extracted_text, cleaned_text):
	with get_connection() as connection:
		document_id = connection.execute(
			"SELECT id FROM documents WHERE code = %s AND is_active",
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
			"SELECT id FROM documents WHERE code = %s AND is_active",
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
			WHERE d.is_active
			GROUP BY d.id, d.code
			ORDER BY d.id
			"""
		).fetchall()
	return [
		{"id_documento": code, "tokens_filtrados": tokens}
		for code, tokens in rows
	]

def obtener_textos_limpios():
	"""Obtiene el texto limpio con el mismo orden de códigos documentales."""
	with get_connection() as connection:
		rows = connection.execute(
			"""
			SELECT d.code, dt.cleaned_text
			FROM documents AS d
			JOIN document_texts AS dt ON dt.document_id = d.id
			WHERE d.is_active
			ORDER BY d.id
			"""
		).fetchall()
	return [
		{"id_documento": code, "texto_limpio": texto}
		for code, texto in rows
	]

def obtener_campos_experimentales():
	"""Obtiene metadatos y textos para experimentos por secciones."""
	with get_connection() as connection:
		rows = connection.execute(
			"""
			SELECT d.code, d.title, d.keywords,
			       dt.extracted_text, dt.cleaned_text
			FROM documents AS d
			JOIN document_texts AS dt ON dt.document_id = d.id
			WHERE d.is_active
			ORDER BY d.id
			"""
		).fetchall()
	return [
		{
			"id_documento": code,
			"titulo": title or "",
			"palabras_clave": keywords or [],
			"texto_crudo": texto or "",
			"texto_limpio": texto_limpio or "",
		}
		for code, title, keywords, texto, texto_limpio in rows
	]
