"""Reglas de negocio para administrar y consultar categorías."""

import psycopg

from app.database.repositories.categoria_repository import (
    actualizar_categoria,
    cambiar_estado_categoria,
    crear_categoria,
    eliminar_categoria,
    listar_categorias,
    listar_categorias_activas,
    obtener_categoria,
)
from app.services.errores_categoria import (
    CategoriaAsignadaError,
    CategoriaDuplicadaError,
    CategoriaInactivaError,
    CategoriaNoEncontradaError,
)

def crear_categoria_service(nombre, descripcion):
    try:
        return crear_categoria(nombre.strip(), descripcion.strip())
    except psycopg.errors.UniqueViolation as error:
        raise CategoriaDuplicadaError from error


def listar_categorias_service(
    query,
    incluir_inactivas,
    pagina,
    por_pagina,
    activo=None,
):
    total, categorias = listar_categorias(
        query,
        incluir_inactivas,
        por_pagina,
        (pagina - 1) * por_pagina,
        activo,
    )
    return {
        "total": total,
        "pagina": pagina,
        "por_pagina": por_pagina,
        "categorias": categorias,
    }


def obtener_categoria_service(category_id, incluir_inactiva=True):
    categoria = obtener_categoria(category_id, incluir_inactiva)
    if categoria is None:
        raise CategoriaNoEncontradaError(category_id)
    return categoria


def obtener_categoria_activa_service(category_id):
    categoria = obtener_categoria(category_id, incluir_inactiva=False)
    if categoria is not None:
        return categoria
    existente = obtener_categoria(category_id)
    if existente is not None:
        raise CategoriaInactivaError(category_id)
    raise CategoriaNoEncontradaError(category_id)


def listar_categorias_activas_service():
    return listar_categorias_activas()


def obtener_categorias_activas_para_clasificacion():
    return [
        {"id": categoria["id"], "nombre": categoria["nombre"]}
        for categoria in listar_categorias_activas()
    ]



def actualizar_categoria_service(category_id, cambios):
    cambios_normalizados = dict(cambios)
    for campo in ("nombre", "descripcion"):
        if campo in cambios_normalizados:
            cambios_normalizados[campo] = cambios_normalizados[campo].strip()
    try:
        categoria = actualizar_categoria(category_id, cambios_normalizados)
    except psycopg.errors.UniqueViolation as error:
        raise CategoriaDuplicadaError from error
    if categoria is None:
        raise CategoriaNoEncontradaError(category_id)
    return categoria


def inactivar_categoria_service(category_id):
    categoria = cambiar_estado_categoria(category_id, False)
    if categoria is None:
        raise CategoriaNoEncontradaError(category_id)
    if categoria.get("bloqueada_por_documentos"):
        raise CategoriaAsignadaError(
            category_id,
            categoria["cantidad_documentos"],
        )
    return {
        "id": categoria["id"],
        "activo": categoria["activo"],
        "cambio": categoria["cambio"],
        "mensaje": (
            "Categoría inactivada."
            if categoria["cambio"]
            else "La categoría ya estaba inactiva."
        ),
    }


def reactivar_categoria_service(category_id):
    categoria = cambiar_estado_categoria(category_id, True)
    if categoria is None:
        raise CategoriaNoEncontradaError(category_id)
    return {
        "id": categoria["id"],
        "activo": categoria["activo"],
        "cambio": categoria["cambio"],
        "mensaje": (
            "Categoría reactivada."
            if categoria["cambio"]
            else "La categoría ya estaba activa."
        ),
    }


def eliminar_categoria_service(category_id):
    categoria, asignada = eliminar_categoria(category_id)
    if categoria is None:
        raise CategoriaNoEncontradaError(category_id)
    if asignada:
        raise CategoriaAsignadaError(category_id)
    return {
        "id": categoria["id"],
        "mensaje": f"Categoría {categoria['nombre']} eliminada.",
    }
