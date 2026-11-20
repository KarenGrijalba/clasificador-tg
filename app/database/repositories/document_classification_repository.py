"""Persistencia de predicciones actuales de documentos."""

from psycopg.types.json import Jsonb

from app.database.db import get_connection


def obtener_documentos_para_entrenamiento():
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT d.code, dt.cleaned_text, c.name, c.id
            FROM public.documents AS d
            JOIN public.document_texts AS dt ON dt.document_id = d.id
            JOIN public.categories AS c ON c.id = d.category_id
            WHERE d.is_active
              AND d.category_id IS NOT NULL
              AND dt.cleaned_text IS NOT NULL
              AND btrim(dt.cleaned_text) <> ''
            ORDER BY d.code
            """
        ).fetchall()
    return [
        {
            "codigo_documento": code,
            "texto_limpio": cleaned_text,
            "categoria": category_name,
            "categoria_id": category_id,
        }
        for code, cleaned_text, category_name, category_id in rows
    ]


def guardar_prediccion_documento(
    codigo,
    categoria_predicha_id,
    model_name,
    model_parameters,
    scores_by_category,
    confidence,
    review_threshold,
    artifact_sha256=None,
):
    with get_connection() as connection:
        document = connection.execute(
            """
            SELECT id
            FROM public.documents
            WHERE code = %s AND is_active
            """,
            (codigo,),
        ).fetchone()
        if document is None:
            raise ValueError(
                f"Documento {codigo} no existe o está inactivo en PostgreSQL"
            )

        category = connection.execute(
            """
            SELECT id
            FROM public.categories
            WHERE id = %s AND is_active
            """,
            (categoria_predicha_id,),
        ).fetchone()
        if category is None:
            raise ValueError(
                "La categoría predicha no existe o está inactiva: "
                f"{categoria_predicha_id}"
            )

        row = connection.execute(
            """
            INSERT INTO public.document_classifications (
                document_id,
                predicted_category_id,
                model_name,
                model_parameters,
                scores_by_category,
                confidence,
                review_threshold,
                artifact_sha256,
                classified_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, now())
            ON CONFLICT (document_id) DO UPDATE SET
                predicted_category_id = EXCLUDED.predicted_category_id,
                model_name = EXCLUDED.model_name,
                model_parameters = EXCLUDED.model_parameters,
                scores_by_category = EXCLUDED.scores_by_category,
                confidence = EXCLUDED.confidence,
                review_threshold = EXCLUDED.review_threshold,
                artifact_sha256 = EXCLUDED.artifact_sha256,
                classified_at = EXCLUDED.classified_at
            RETURNING classified_at
            """,
            (
                document[0],
                category[0],
                model_name,
                Jsonb(model_parameters),
                Jsonb(scores_by_category),
                confidence,
                review_threshold,
                artifact_sha256,
            ),
        ).fetchone()
    return row[0]
