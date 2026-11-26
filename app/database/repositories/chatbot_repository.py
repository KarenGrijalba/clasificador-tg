"""Búsqueda de trabajos de grado para el chatbot."""

from collections.abc import Sequence
from typing import Any

from app.database.db import get_connection


def listar_nombres_categorias_activas() -> list[str]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT name
            FROM public.categories
            WHERE is_active
            ORDER BY lower(name), id
            """
        ).fetchall()
    return [row[0] for row in rows]


def buscar_trabajos_chatbot(
    consulta: str,
    palabras_clave: Sequence[str],
    categoria: str | None,
    anio: int | None,
    limite: int,
    pagina: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    if not consulta.strip() and not (
        categoria is not None or anio is not None or palabras_clave
    ):
        raise ValueError("La consulta del chatbot no puede estar vacía.")
    if not 1 <= limite <= 10:
        raise ValueError("El límite debe estar entre 1 y 10.")
    if not 0 <= pagina <= 2:
        raise ValueError("La página debe estar entre 0 y 2.")

    permitir_solo_filtros = categoria is not None or anio is not None

    with get_connection() as connection:
        rows = connection.execute(
            """
            WITH terminos AS (
                SELECT
                    websearch_to_tsquery('spanish'::regconfig, %s)
                    || plainto_tsquery(
                        'spanish'::regconfig,
                        array_to_string(%s::text[], ' ')
                    ) AS consulta
                    , %s::boolean AS permitir_solo_filtros
            ),
            filtrados AS NOT MATERIALIZED (
                SELECT
                    d.id,
                    d.code,
                    d.title,
                    COALESCE(
                        categoria_real.name,
                        categoria_predicha.name,
                        'Sin categoría'
                    ) AS categoria,
                    d.publication_year,
                    d.keywords AS palabras_clave,
                    to_tsvector(
                        'spanish'::regconfig,
                        COALESCE(d.title, '') || ' '
                        || COALESCE(d.summary, '')
                    ) AS contenido_busqueda
                FROM public.documents AS d
                LEFT JOIN public.categories AS categoria_real
                  ON categoria_real.id = d.category_id
                 AND categoria_real.is_active
                LEFT JOIN public.document_classifications AS dc
                  ON dc.document_id = d.id
                LEFT JOIN public.categories AS categoria_predicha
                  ON categoria_predicha.id = dc.predicted_category_id
                 AND categoria_predicha.is_active
                WHERE d.is_active
                  AND d.status = 'processed'
                  AND (
                      %s::text IS NULL
                      OR lower(btrim(COALESCE(
                          categoria_real.name,
                          categoria_predicha.name,
                          ''
                      ))) = lower(btrim(%s))
                  )
                  AND (
                      %s::smallint IS NULL
                      OR d.publication_year = %s
                  )
            ),
            coincidencias AS (
                SELECT filtrados.id, 0::real AS relevancia
                FROM filtrados
                CROSS JOIN terminos
                WHERE terminos.consulta = ''::tsquery
                  AND terminos.permitir_solo_filtros

                UNION ALL

                SELECT
                    filtrados.id,
                    ts_rank_cd(
                        filtrados.contenido_busqueda,
                        terminos.consulta
                    ) AS relevancia
                FROM filtrados
                CROSS JOIN terminos
                WHERE terminos.consulta <> ''::tsquery
                  AND filtrados.contenido_busqueda @@ terminos.consulta

                UNION ALL

                SELECT
                    filtrados.id,
                    ts_rank_cd(
                        to_tsvector('spanish'::regconfig, palabra.texto),
                        terminos.consulta
                    ) AS relevancia
                FROM filtrados
                CROSS JOIN terminos
                CROSS JOIN LATERAL unnest(filtrados.palabras_clave)
                    AS palabra(texto)
                WHERE terminos.consulta <> ''::tsquery
                  AND to_tsvector(
                      'spanish'::regconfig,
                      palabra.texto
                  ) @@ terminos.consulta
            ),
            mejores_coincidencias AS (
                SELECT id, MAX(relevancia) AS relevancia
                FROM coincidencias
                GROUP BY id
            ),
            conteo AS (
                SELECT COUNT(*) AS total
                FROM mejores_coincidencias
            ),
            pagina AS (
                SELECT
                    filtrados.id,
                    filtrados.code,
                    filtrados.title,
                    filtrados.categoria,
                    filtrados.publication_year,
                    ROW_NUMBER() OVER (
                        ORDER BY
                            mejores_coincidencias.relevancia DESC,
                            filtrados.publication_year DESC NULLS LAST,
                            filtrados.code ASC
                    ) AS orden
                FROM filtrados
                JOIN mejores_coincidencias
                  ON mejores_coincidencias.id = filtrados.id
                ORDER BY
                    mejores_coincidencias.relevancia DESC,
                    filtrados.publication_year DESC NULLS LAST,
                    filtrados.code ASC
                LIMIT %s
                OFFSET %s
            )
            SELECT
                conteo.total,
                pagina.id,
                pagina.code,
                pagina.title,
                pagina.categoria,
                pagina.publication_year
            FROM conteo
            LEFT JOIN pagina ON TRUE
            ORDER BY pagina.orden
            """,
            (
                consulta,
                list(palabras_clave),
                permitir_solo_filtros,
                categoria,
                categoria,
                anio,
                anio,
                limite,
                pagina * limite,
            ),
        ).fetchall()

    total_resultados = rows[0][0]
    trabajos = [
        {
            "id_documento": row[1],
            "codigo": row[2],
            "titulo": row[3],
            "categoria": row[4],
            "anio": row[5],
        }
        for row in rows
        if row[1] is not None
    ]
    return trabajos, total_resultados
