"""Contratos de la API relacionados con categorías."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DatosCategoriaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str = Field(min_length=1, max_length=150)
    descripcion: str = Field(min_length=1, max_length=1000)

    @field_validator("nombre", "descripcion", mode="before")
    @classmethod
    def quitar_espacios_exteriores(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class ActualizarCategoriaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=1, max_length=150)
    descripcion: str | None = Field(default=None, min_length=1, max_length=1000)

    @field_validator("nombre", "descripcion", mode="before")
    @classmethod
    def quitar_espacios_exteriores(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class CategoriaResponse(BaseModel):
    id: int
    nombre: str
    descripcion: str
    activo: bool
    fecha_creacion: datetime
    fecha_actualizacion: datetime
    cantidad_documentos: int


class CategoriasResponse(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    categorias: list[CategoriaResponse]


class CategoriaClasificacionResponse(BaseModel):
    id: int
    nombre: str
    descripcion: str
    cantidad_documentos: int


class CategoriaEstadoResponse(BaseModel):
    id: int
    activo: bool
    cambio: bool
    mensaje: str


class EliminarCategoriaResponse(BaseModel):
    id: int
    mensaje: str
