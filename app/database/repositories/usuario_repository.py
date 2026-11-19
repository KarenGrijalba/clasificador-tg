"""Consultas y persistencia de usuarios."""

from app.database.db import get_connection


_CAMPOS_USUARIO = """
	id, name, email, role, is_active, created_at, updated_at
"""


def _mapear_usuario(row):
    if row is None:
        return None
    (
        user_id,
        name,
        email,
        role,
        is_active,
        created_at,
        updated_at,
    ) = row
    return {
        "id": user_id,
        "nombre": name,
        "correo": email,
        "rol": role,
        "activo": is_active,
        "fecha_creacion": created_at,
        "fecha_actualizacion": updated_at,
    }


def crear_usuario(nombre, correo, password_hash, rol):
    with get_connection() as connection:
        row = connection.execute(
            f"""
            INSERT INTO public.users (name, email, password_hash, role)
            VALUES (%s, %s, %s, %s)
            RETURNING {_CAMPOS_USUARIO}
            """,
            (nombre, correo, password_hash, rol),
        ).fetchone()
    return _mapear_usuario(row)


def obtener_credenciales_por_correo(correo):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT id, password_hash, role, is_active
            FROM public.users
            WHERE email = %s
            """,
            (correo,),
        ).fetchone()


def obtener_usuario_por_id(user_id, incluir_inactivo=True):
    filtro_activo = "" if incluir_inactivo else " AND is_active"
    with get_connection() as connection:
        row = connection.execute(
            f"""
            SELECT {_CAMPOS_USUARIO}
            FROM public.users
            WHERE id = %s{filtro_activo}
            """,
            (user_id,),
        ).fetchone()
    return _mapear_usuario(row)


def listar_usuarios(query, incluir_inactivos, limit, offset, activo=None):
    pattern = f"%{query.strip()}%" if query and query.strip() else None
    estado = activo if activo is not None else (
        None if incluir_inactivos else True
    )
    where_clause = """
        (%s::boolean IS NULL OR is_active = %s)
        AND (
            %s::text IS NULL
            OR name ILIKE %s
            OR email ILIKE %s
        )
    """
    parameters = (estado, estado, pattern, pattern, pattern)
    with get_connection() as connection:
        total = connection.execute(
            "SELECT COUNT(*) FROM public.users WHERE " + where_clause,
            parameters,
        ).fetchone()[0]
        rows = connection.execute(
            f"""
            SELECT {_CAMPOS_USUARIO}
            FROM public.users
            WHERE {where_clause}
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            (*parameters, limit, offset),
        ).fetchall()
    return total, [_mapear_usuario(row) for row in rows]


def actualizar_usuario(user_id, cambios):
    nombres_columnas = {
        "nombre": "name",
        "correo": "email",
        "rol": "role",
        "password_hash": "password_hash",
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
        return obtener_usuario_por_id(user_id, incluir_inactivo=False)

    asignaciones.append("updated_at = now()")
    with get_connection() as connection:
        row = connection.execute(
            f"""
            UPDATE public.users
            SET {", ".join(asignaciones)}
            WHERE id = %s AND is_active
            RETURNING {_CAMPOS_USUARIO}
            """,
            (*valores, user_id),
        ).fetchone()
    return _mapear_usuario(row)


def cambiar_estado_usuario(user_id, activo):
    with get_connection() as connection:
        usuario = connection.execute(
            "SELECT is_active FROM public.users WHERE id = %s FOR UPDATE",
            (user_id,),
        ).fetchone()
        if usuario is None:
            return None

        cambio = usuario[0] != activo
        if cambio:
            row = connection.execute(
                """
                UPDATE public.users
                SET is_active = %s, updated_at = now()
                WHERE id = %s
                RETURNING id, name, email, role, is_active, created_at, updated_at
                """,
                (activo, user_id),
            ).fetchone()
        else:
            row = connection.execute(
                """
                SELECT id, name, email, role, is_active, created_at, updated_at
                FROM public.users
                WHERE id = %s
                """,
                (user_id,),
            ).fetchone()
    return {**_mapear_usuario(row), "cambio": cambio}
