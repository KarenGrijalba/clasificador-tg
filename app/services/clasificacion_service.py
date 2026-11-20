"""Inferencia de documentos usando el artefacto de producción."""

import hashlib
import json
import os
from pathlib import Path

import joblib

from app.database.repositories.document_classification_repository import (
    guardar_prediccion_documento,
)
from app.services.entrenamiento_clasificador_service import (
    NOMBRE_MODELO,
    RUTA_ARTEFACTO_MODELO,
)


def _ruta_artefacto_configurada():
    ruta_configurada = os.getenv("CLASSIFIER_ARTIFACT_PATH")
    return Path(ruta_configurada) if ruta_configurada else RUTA_ARTEFACTO_MODELO


def cargar_artefacto_produccion(ruta=None):
    ruta_artefacto = Path(ruta or _ruta_artefacto_configurada())
    ruta_metadata = ruta_artefacto.with_suffix(
        ruta_artefacto.suffix + ".metadata.json"
    )
    if not ruta_artefacto.is_file():
        raise FileNotFoundError(
            f"No existe el artefacto de clasificación: {ruta_artefacto}"
        )
    if not ruta_metadata.is_file():
        raise FileNotFoundError(
            f"No existe la metadata del artefacto: {ruta_metadata}"
        )

    metadata = json.loads(ruta_metadata.read_text(encoding="utf-8"))
    digest = hashlib.sha256(ruta_artefacto.read_bytes()).hexdigest()
    if metadata.get("artifact_sha256") != digest:
        raise ValueError(
            "El hash del artefacto no coincide con su metadata"
        )
    modelo = joblib.load(ruta_artefacto)
    if metadata.get("model_name") != NOMBRE_MODELO:
        raise ValueError("El artefacto tiene un nombre de modelo no compatible")
    category_mapping = metadata.get("category_mapping", {})
    if len(category_mapping) != 6 or set(modelo.classes_) != set(category_mapping):
        raise ValueError(
            "Las categorías del modelo no coinciden con su metadata"
        )
    if not 0.0 <= metadata["review_threshold"] <= 1.0:
        raise ValueError("La metadata contiene un umbral de revisión inválido")
    return modelo, metadata


def clasificar_y_guardar_documento(codigo, texto_limpio):
    if not texto_limpio or not texto_limpio.strip():
        raise ValueError("No se puede clasificar un documento sin texto limpio")

    modelo, metadata = cargar_artefacto_produccion()
    probabilidades = modelo.predict_proba([texto_limpio])[0]
    categorias = list(modelo.classes_)
    puntajes = {
        categoria: float(probabilidades[indice])
        for indice, categoria in enumerate(categorias)
    }
    categoria_predicha = max(puntajes, key=puntajes.get)
    categoria_predicha_id = metadata["category_mapping"].get(
        categoria_predicha
    )
    if categoria_predicha_id is None:
        raise ValueError(
            "La categoría predicha no existe en el mapeo del artefacto: "
            f"{categoria_predicha}"
        )
    confianza = puntajes[categoria_predicha]
    umbral = float(metadata["review_threshold"])
    guardar_prediccion_documento(
        codigo=codigo,
        categoria_predicha_id=categoria_predicha_id,
        model_name=metadata["model_name"],
        model_parameters=metadata["configuration"],
        scores_by_category=puntajes,
        confidence=confianza,
        review_threshold=umbral,
        artifact_sha256=metadata["artifact_sha256"],
    )
    return {
        "categoria_predicha": categoria_predicha,
        "confianza": confianza,
        "sugerencia_revision": confianza < umbral,
        "umbral_revision": umbral,
        "probabilidades": puntajes,
    }
