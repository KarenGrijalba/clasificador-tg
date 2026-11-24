"""Consultas y persistencia de textos y tokens."""

from app.database.db import get_connection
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

