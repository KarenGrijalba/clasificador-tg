"""Contratos de la API relacionados con usuarios."""

from datetime import datetime
from typing import Literal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


RolUsuario = Literal["consultor", "administrador"]


class DatosUsuarioRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    nombre: str = Field(min_length=1, max_length=120)
    correo: EmailStr

    @field_validator("nombre", "correo", mode="before")
    @classmethod
    def quitar_espacios_exteriores(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("correo")
    @classmethod
    def validar_correo_institucional(cls, value: EmailStr) -> EmailStr:
        if not str(value).lower().endswith("@correounivalle.edu.co"):
            raise ValueError("El correo debe pertenecer a correounivalle.edu.co.")
        return value


class RegistroUsuarioRequest(DatosUsuarioRequest):
    contrasena: str = Field(alias="contraseña", min_length=8, max_length=128)


class CrearUsuarioAdminRequest(RegistroUsuarioRequest):
    rol: RolUsuario


class ActualizarUsuarioRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    correo: EmailStr | None = None
    contrasena: str | None = Field(
        default=None,
        alias="contraseña",
        min_length=8,
        max_length=128,
    )
    rol: RolUsuario | None = None

    @field_validator("nombre", "correo", mode="before")
    @classmethod
    def quitar_espacios_exteriores(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("correo")
    @classmethod
    def validar_correo_institucional(
        cls,
        value: EmailStr | None,
    ) -> EmailStr | None:
        if value is not None and not str(value).lower().endswith(
            "@correounivalle.edu.co"
        ):
            raise ValueError("El correo debe pertenecer a correounivalle.edu.co.")
        return value


class ActualizarUsuarioPropioRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
    )

    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    correo: EmailStr | None = None
    contrasena: str | None = Field(
        default=None,
        alias="contraseña",
        min_length=8,
        max_length=128,
    )

    @field_validator("nombre", "correo", mode="before")
    @classmethod
    def quitar_espacios_exteriores(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("correo")
    @classmethod
    def validar_correo_institucional(
        cls,
        value: EmailStr | None,
    ) -> EmailStr | None:
        if value is not None and not str(value).lower().endswith(
            "@correounivalle.edu.co"
        ):
            raise ValueError("El correo debe pertenecer a correounivalle.edu.co.")
        return value


class LoginUsuarioRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correo: EmailStr
    contrasena: str = Field(alias="contraseña", min_length=1, max_length=128)

    @field_validator("correo", mode="before")
    @classmethod
    def quitar_espacios_correo(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("correo")
    @classmethod
    def validar_correo_institucional(cls, value: EmailStr) -> EmailStr:
        if not str(value).lower().endswith("@correounivalle.edu.co"):
            raise ValueError("El correo debe pertenecer a correounivalle.edu.co.")
        return value


class UsuarioResponse(BaseModel):
    id: int
    nombre: str
    correo: EmailStr
    rol: RolUsuario
    activo: bool
    fecha_creacion: datetime
    fecha_actualizacion: datetime


class UsuariosResponse(BaseModel):
    total: int
    pagina: int
    por_pagina: int
    usuarios: list[UsuarioResponse]


class UsuarioEstadoResponse(BaseModel):
    id: int
    activo: bool
    cambio: bool
    mensaje: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class CierreSesionResponse(BaseModel):
    mensaje: str
