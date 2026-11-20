"""Consultas y persistencia de representaciones vectoriales."""

from psycopg.types.json import Jsonb
from scipy.sparse import csr_matrix

from app.database.db import get_connection
from app.database.repositories.helpers import execute_many


def desactivar_representaciones_activas():
	with get_connection() as connection:
		connection.execute(
			"UPDATE representation_runs SET is_active = false WHERE is_active"
		)


def guardar_representaciones(representaciones, document_codes):
	"""Guarda matrices dispersas y vocabularios en una transacción."""
	with get_connection() as connection:
		document_rows = connection.execute(
			"SELECT id, code FROM documents WHERE code = ANY(%s) AND is_active",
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

def obtener_representacion_activa(technique):
	"""Carga una matriz dispersa activa y el código de cada fila."""
	if technique not in {"bow", "tfidf"}:
		raise ValueError(f"Técnica de representación no reconocida: {technique}")

	with get_connection() as connection:
		run = connection.execute(
			"""
			SELECT id
			FROM representation_runs
			WHERE technique = %s AND is_active
			ORDER BY created_at DESC
			LIMIT 1
			""",
			(technique,),
		).fetchone()
		if run is None:
			raise ValueError(
				f"No existe una representación activa para la técnica {technique}"
			)

		run_id = run[0]
		document_rows = connection.execute(
			"""
			SELECT rd.row_index, d.code
			FROM representation_documents AS rd
			JOIN documents AS d ON d.id = rd.document_id
			WHERE rd.run_id = %s AND d.is_active
			ORDER BY rd.row_index
			""",
			(run_id,),
		).fetchall()
		row_indices = {
			original_index: active_index
			for active_index, (original_index, _) in enumerate(document_rows)
		}
		vocabulary_size = connection.execute(
			"""
			SELECT COUNT(*)
			FROM representation_vocabulary
			WHERE run_id = %s
			""",
			(run_id,),
		).fetchone()[0]
		weights = connection.execute(
			"""
			SELECT rd.row_index, dtw.column_index, dtw.value
			FROM document_term_weights AS dtw
			JOIN representation_documents AS rd
			  ON rd.run_id = dtw.run_id AND rd.document_id = dtw.document_id
			JOIN documents AS d ON d.id = rd.document_id
			WHERE dtw.run_id = %s AND d.is_active
			""",
			(run_id,),
		).fetchall()

	matrix = csr_matrix(
		(
			[value for _, _, value in weights],
			(
				[row_indices[row_index] for row_index, _, _ in weights],
				[column_index for _, column_index, _ in weights],
			),
		),
		shape=(len(document_rows), vocabulary_size),
	)
	return {
		"run_id": run_id,
		"document_codes": [code for _, code in document_rows],
		"matrix": matrix,
	}
