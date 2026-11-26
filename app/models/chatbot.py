"""Contratos de consulta y respuesta del chatbot."""

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


PalabraClave = Annotated[str, Field(min_length=1, max_length=100)]


class ChatbotConsultaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consulta: str = Field(max_length=1000)
    categoria: str | None = Field(default=None, min_length=1, max_length=150)
    anio: int | None = Field(default=None, ge=0, le=32767)
    palabras_clave: list[PalabraClave] = Field(
        default_factory=list,
        max_length=10,
    )
    limite: int = Field(default=10, ge=1, le=10)
    pagina: int = Field(default=0, ge=0, le=2)

    @field_validator("consulta", "categoria", mode="before")
    @classmethod
    def quitar_espacios_exteriores(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("palabras_clave", mode="before")
    @classmethod
    def limpiar_palabras_clave(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [
                palabra.strip() if isinstance(palabra, str) else palabra
                for palabra in value
            ]
        return value

    @model_validator(mode="after")
    def validar_consulta_o_filtros(self) -> "ChatbotConsultaRequest":
        tiene_filtro = (
            self.categoria is not None
            or self.anio is not None
            or bool(self.palabras_clave)
        )
        if not self.consulta and not tiene_filtro:
            raise ValueError(
                "La consulta no puede estar vacía si no se proporciona un filtro."
            )
        return self


class ChatbotTrabajoResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_documento: int = Field(ge=1)
    codigo: str = Field(min_length=1, max_length=30)
    titulo: str = Field(min_length=1)
    categoria: str = Field(min_length=1, max_length=150)
    anio: int | None = Field(default=None, ge=0, le=32767)


class ChatbotConsultaResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resultados: list[ChatbotTrabajoResponse] = Field(max_length=10)
    total_resultados: int | None = Field(default=None, ge=0)
    pagina: int = Field(ge=0, le=2)
    hay_mas: bool
    puede_mostrar_mas: bool
