"""Contratos de la API relacionados con experimentos de clasificación."""

from typing import Any

from pydantic import BaseModel, Field


class ExperimentRequest(BaseModel):
    contexto: str = (
        "Línea base supervisada: comparación de siete clasificadores "
        "sobre las representaciones BoW y TF-IDF persistidas; validación "
        "estratificada con dos particiones y exclusión explícita de clases "
        "con baja representación."
    )


class OptunaExperimentRequest(BaseModel):
    n_trials: int = Field(default=10, ge=1)


class ExperimentRecord(BaseModel):
    id: str
    fecha_utc: str
    nombre: str
    contexto: str
    resultado: dict[str, Any]


class ExperimentHistory(BaseModel):
    version: int
    experimentos: list[ExperimentRecord]


class ExperimentPlanResponse(BaseModel):
    experimentos_guardados: list[ExperimentRecord]
