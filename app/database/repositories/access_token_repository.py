"""Consultas y persistencia de tokens de acceso revocados."""

from datetime import datetime

from app.database.db import get_connection


def access_token_revocado(token_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM public.revoked_access_tokens
                WHERE token_id = %s AND expires_at > now()
            )
            """,
            (token_id,),
        ).fetchone()[0]


def revocar_access_token(token_id, expires_at: datetime):
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM public.revoked_access_tokens WHERE expires_at <= now()"
        )
        connection.execute(
            """
            INSERT INTO public.revoked_access_tokens (token_id, expires_at)
            VALUES (%s, %s)
            ON CONFLICT (token_id) DO NOTHING
            """,
            (token_id, expires_at),
        )
