"""Reglas de negocio para crear y administrar usuarios."""

import psycopg

from app.core.security import hash_password, verify_password
from app.database.repositories.usuario_repository import (
    actualizar_usuario,
    cambiar_estado_usuario,
    crear_usuario,
    listar_usuarios,
    obtener_credenciales_por_correo,
    obtener_usuario_por_id,
)
from app.services.errores_usuario import (
    CorreoUsuarioDuplicadoError,
    UsuarioNoEncontradoError,
)


def crear_usuario_service(nombre, correo, contrasena, rol="consultor"):
    try:
        return crear_usuario(
            nombre.strip(),
            correo.strip().lower(),
            hash_password(contrasena),
            rol,
        )
    except psycopg.errors.UniqueViolation as error:
        raise CorreoUsuarioDuplicadoError from error


def registrar_usuario_service(nombre, correo, contrasena):
    return crear_usuario_service(nombre, correo, contrasena, "consultor")


def autenticar_usuario_service(correo, contrasena):
    credenciales = obtener_credenciales_por_correo(correo.strip().lower())
    if (
        credenciales is None
        or not credenciales[3]
        or not verify_password(contrasena, credenciales[1])
    ):
        return None
    return obtener_usuario_por_id(credenciales[0], incluir_inactivo=False)


def obtener_usuario_service(user_id, incluir_inactivo=True):
    usuario = obtener_usuario_por_id(user_id, incluir_inactivo)
    if usuario is None:
        raise UsuarioNoEncontradoError(user_id)
    return usuario


def listar_usuarios_service(
    query,
    incluir_inactivos,
    pagina,
    por_pagina,
    activo=None,
):
    total, usuarios = listar_usuarios(
        query,
        incluir_inactivos,
        por_pagina,
        (pagina - 1) * por_pagina,
        activo,
    )
    return {
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "usuarios": usuarios,
    }


def actualizar_usuario_service(user_id, cambios):
    cambios_normalizados = dict(cambios)
    if cambios_normalizados.get("correo") is not None:
        cambios_normalizados["correo"] = cambios_normalizados["correo"].strip().lower()
    if cambios_normalizados.get("contrasena") is not None:
        cambios_normalizados["password_hash"] = hash_password(
            cambios_normalizados.pop("contrasena")
        )
    try:
        usuario = actualizar_usuario(user_id, cambios_normalizados)
    except psycopg.errors.UniqueViolation as error:
        raise CorreoUsuarioDuplicadoError from error
    if usuario is None:
        raise UsuarioNoEncontradoError(user_id)
    return usuario


def cambiar_estado_usuario_service(user_id, activo):
    usuario = cambiar_estado_usuario(user_id, activo)
    if usuario is None:
        raise UsuarioNoEncontradoError(user_id)
    accion = "reactivado" if activo else "inactivado"
    estado = "activa" if activo else "inactiva"
    return {
        "id": usuario["id"],
        "activo": usuario["activo"],
        "cambio": usuario["cambio"],
        "mensaje": (
            f"Usuario {accion}."
            if usuario["cambio"]
            else f"El usuario ya estaba {estado}."
        ),
    }


def inactivar_usuario_service(user_id):
    return cambiar_estado_usuario_service(user_id, False)


def reactivar_usuario_service(user_id):
    return cambiar_estado_usuario_service(user_id, True)
