"""Consultas y persistencia de categorías."""

from app.database.db import get_connection


_CAMPOS_CATEGORIA = """
	id, name, description, is_active, created_at, updated_at,
	(SELECT COUNT(*)
	 FROM public.documents AS d
	 LEFT JOIN public.document_classifications AS dc
	   ON dc.document_id = d.id
	 WHERE d.is_active
	   AND COALESCE(d.category_id, dc.predicted_category_id)
	   = public.categories.id) AS cantidad_documentos
"""


def _mapear_categoria(row):
    if row is None:
        return None
    (
        category_id,
        name,
        description,
        is_active,
        created_at,
        updated_at,
        cantidad_documentos,
    ) = row
    return {
        "id": category_id,
        "nombre": name,
        "descripcion": description,
        "activo": is_active,
        "fecha_creacion": created_at,
        "fecha_actualizacion": updated_at,
        "cantidad_documentos": cantidad_documentos,
    }


def crear_categoria(nombre, descripcion):
    with get_connection() as connection:
        row = connection.execute(
            f"""
            INSERT INTO public.categories (name, description)
            VALUES (%s, %s)
            RETURNING {_CAMPOS_CATEGORIA}
            """,
            (nombre, descripcion),
        ).fetchone()
    return _mapear_categoria(row)


def listar_categorias(query, incluir_inactivas, limit, offset, activo=None):
    pattern = f"%{query.strip()}%" if query and query.strip() else None
    estado = activo if activo is not None else (
        None if incluir_inactivas else True
    )
    where_clause = """
        (%s::boolean IS NULL OR is_active = %s)
        AND (
            %s::text IS NULL
            OR name ILIKE %s
            OR description ILIKE %s
        )
    """
    parameters = (estado, estado, pattern, pattern, pattern)
    with get_connection() as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM public.categories WHERE " + where_clause,
            parameters,
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT {_CAMPOS_CATEGORIA}
            FROM public.categories
            WHERE {where_clause}
            ORDER BY lower(name), id
            LIMIT %s OFFSET %s
            """,
            (*parameters, limit, offset),
        ).fetchall()
    return total, [_mapear_categoria(row) for row in rows]


def obtener_categoria(category_id, incluir_inactiva=True):
    filtro_activo = "" if incluir_inactiva else " AND is_active"
    with get_connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_CAMPOS_CATEGORIA}
            FROM public.categories
            WHERE id = %s{filtro_activo}
            """,
            (category_id,),
        ).fetchone()
    return _mapear_categoria(row)


def listar_categorias_activas():
    with get_connection() as connection:
        rows = connection.execute(
            f"""
            SELECT {_CAMPOS_CATEGORIA}
            FROM public.categories
            WHERE is_active
            ORDER BY lower(name), id
            """
        ).fetchall()
    return [_mapear_categoria(row) for row in rows]


def asignar_categorias_a_documentos(asignaciones):
    if not asignaciones:
        return 0, {}

    codigos = list(asignaciones)
    nombres_categorias = sorted(set(asignaciones.values()))
    with get_connection() as connection:
        categorias = connection.execute(
            """
            SELECT id, name
            FROM public.categories
            WHERE is_active AND name = ANY(%s)
            """,
            (nombres_categorias,),
        ).fetchall()
        ids_por_nombre = {nombre: category_id for category_id, nombre in categorias}
        faltantes = set(nombres_categorias) - set(ids_por_nombre)
        if faltantes:
            raise ValueError(
                "No existen categorías activas para: "
                + ", ".join(sorted(faltantes))
            )

        documentos = connection.execute(
            "SELECT code FROM public.documents WHERE code = ANY(%s)",
            (codigos,),
        ).fetchall()
        codigos_existentes = {row[0] for row in documentos}
        codigos_faltantes = set(codigos) - codigos_existentes
        if codigos_faltantes:
            raise ValueError(
                "No existen documentos para los códigos: "
                + ", ".join(sorted(codigos_faltantes))
            )

        ids_categorias = [
            ids_por_nombre[asignaciones[codigo]]
            for codigo in codigos
        ]
        resultado = connection.execute(
            """
            UPDATE public.documents AS d
            SET category_id = asignacion.category_id,
                updated_at = now()
            FROM unnest(%s::text[], %s::bigint[])
                AS asignacion(code, category_id)
            WHERE d.code = asignacion.code
              AND d.category_id IS DISTINCT FROM asignacion.category_id
            """,
            (codigos, ids_categorias),
        )
        cantidad_actualizada = resultado.rowcount

        filas_actuales = connection.execute(
            """
            SELECT d.code, c.name
            FROM public.documents AS d
            LEFT JOIN public.categories AS c ON c.id = d.category_id
            WHERE d.code = ANY(%s)
            """,
            (codigos,),
        ).fetchall()
        asignaciones_actuales = dict(filas_actuales)
        if asignaciones_actuales != asignaciones:
            raise RuntimeError(
                "La verificación posterior no coincide con las etiquetas del CSV."
            )

        conteos = connection.execute(
            """
            SELECT c.name, COUNT(*)
            FROM public.documents AS d
            JOIN public.categories AS c ON c.id = d.category_id
            WHERE d.code = ANY(%s)
            GROUP BY c.name
            """,
            (codigos,),
        ).fetchall()

    return cantidad_actualizada, dict(conteos)


def actualizar_categoria(category_id, cambios):
    nombres_columnas = {
        "nombre": "name",
        "descripcion": "description",
    }
    asignaciones = [
        f"{nombres_columnas[campo]} = %s"
        for campo in cambios
        if campo in nombres_columnas
    ]
    valores = [
        valor for campo, valor in cambios.items()
        if campo in nombres_columnas
    ]
    if not asignaciones:
        return obtener_categoria(category_id)

    asignaciones.append("updated_at = now()")
    with get_connection() as connection:
        row = connection.execute(
            f"""
            UPDATE public.categories
            SET {", ".join(asignaciones)}
            WHERE id = %s
            RETURNING {_CAMPOS_CATEGORIA}
            """,
            (*valores, category_id),
        ).fetchone()
    return _mapear_categoria(row)


def cambiar_estado_categoria(category_id, activa):
    with get_connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_CAMPOS_CATEGORIA}
            FROM public.categories
            WHERE id = %s
            FOR UPDATE
            """,
            (category_id,),
        ).fetchone()
        if row is None:
            return None

        categoria = _mapear_categoria(row)
        cambio = categoria["activo"] != activa
        if not activa:
            cantidad_documentos = connection.execute(
                "SELECT COUNT(*) FROM public.documents WHERE category_id = %s",
                (category_id,),
            ).fetchone()[0]
            if cantidad_documentos:
                return {
                    **categoria,
                    "cambio": False,
                    "bloqueada_por_documentos": True,
                    "cantidad_documentos": cantidad_documentos,
                }

        if cambio:
            row = connection.execute(
                f"""
                UPDATE public.categories
                SET is_active = %s, updated_at = now()
                WHERE id = %s
                RETURNING {_CAMPOS_CATEGORIA}
                """,
                (activa, category_id),
            ).fetchone()
        else:
            return {**categoria, "cambio": False}
    return {
        **_mapear_categoria(row),
        "cambio": cambio,
        "bloqueada_por_documentos": False,
    }


def eliminar_categoria(category_id):
    with get_connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_CAMPOS_CATEGORIA}
            FROM public.categories
            WHERE id = %s
            FOR UPDATE
            """,
            (category_id,),
        ).fetchone()
        if row is None:
            return None, False

        categoria = _mapear_categoria(row)
        cantidad_documentos = connection.execute(
            "SELECT COUNT(*) FROM public.documents WHERE category_id = %s",
            (category_id,),
        ).fetchone()[0]
        if cantidad_documentos:
            return categoria, True

        connection.execute(
            "DELETE FROM public.categories WHERE id = %s",
            (category_id,),
        )
    return categoria, False
