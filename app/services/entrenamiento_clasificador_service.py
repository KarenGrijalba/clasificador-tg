"""Entrenamiento reproducible y análisis OOF del clasificador de producción."""

import hashlib
import json
import os
import random
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from app.database.repositories.document_classification_repository import (
    obtener_documentos_para_entrenamiento,
)


RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_MANIFIESTO_PARTICION = RAIZ_PROYECTO / "classification_partition.json"
RUTA_ANALISIS_UMBRAL = (
    RAIZ_PROYECTO / "models" / "threshold_analysis.json"
)
RUTA_ARTEFACTO_MODELO = (
    RAIZ_PROYECTO / "models" / "linear_svc_calibrated.joblib"
)
NOMBRE_MODELO = "linear_svc_tfidf_sigmoid"
NUMERO_DOCUMENTOS_ANALISIS = 156
NUMERO_DOCUMENTOS_ENTRENAMIENTO = 149
FOLDS_OOF = 5
FOLDS_CALIBRACION = 3
CATEGORIAS_SEIS = {
    "Software e ingeniería de software",
    "Computación aplicada",
    "Inteligencia artificial",
    "Interacción humano-computador (HCI) y tecnologías IoT",
    "Sistemas, redes y ciberseguridad",
    "Procesamiento y administración de datos",
}
UMBRAL_CATEGORIAS_RESERVADAS = {
    "Software e ingeniería de software": 3,
    "Computación aplicada": 2,
    "Inteligencia artificial": 2,
}
CODIGOS_EXCLUIDOS_RESERVA = {"TG-3743-0075"}
UMBRALES_CANDIDATOS = (0.50, 0.60, 0.70, 0.80, 0.90)


def _crear_modelo_calibrado(semilla):
    pipeline = Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
            ),
        ),
        (
            "linear_svc",
            LinearSVC(
                C=2.0,
                class_weight="balanced",
                random_state=semilla,
            ),
        ),
    ])
    return CalibratedClassifierCV(
        estimator=pipeline,
        method="sigmoid",
        cv=FOLDS_CALIBRACION,
        ensemble=False,
    )


def _validar_documentos(documentos):
    por_codigo = {}
    for documento in documentos:
        codigo = documento["codigo_documento"]
        if codigo in por_codigo:
            raise ValueError(f"Código documental duplicado: {codigo}")
        if not documento["texto_limpio"] or not documento["texto_limpio"].strip():
            raise ValueError(f"El documento {codigo} no tiene texto limpio")
        por_codigo[codigo] = documento

    categorias = {documento["categoria"] for documento in documentos}
    if categorias != CATEGORIAS_SEIS:
        raise ValueError(
            "El conjunto debe usar la taxonomía cerrada de seis categorías; "
            f"se encontraron: {', '.join(sorted(categorias))}"
        )
    return por_codigo


def crear_manifiesto_particion(documentos, semilla=42):
    por_codigo = _validar_documentos(documentos)
    if len(por_codigo) != NUMERO_DOCUMENTOS_ANALISIS:
        raise ValueError(
            "Se esperaban 156 documentos etiquetados con texto; "
            f"se encontraron {len(por_codigo)}"
        )

    generador = random.Random(semilla)
    codigos_analisis = sorted(por_codigo)
    codigos_excluidos_reserva = sorted(
        CODIGOS_EXCLUIDOS_RESERVA & set(codigos_analisis)
    )
    reservados = []
    for categoria, cantidad in UMBRAL_CATEGORIAS_RESERVADAS.items():
        codigos_categoria = sorted(
            codigo
            for codigo, documento in por_codigo.items()
            if documento["categoria"] == categoria
            and codigo not in CODIGOS_EXCLUIDOS_RESERVA
        )
        if len(codigos_categoria) < cantidad:
            raise ValueError(
                f"No hay suficientes documentos de la categoría {categoria}"
            )
        reservados.extend(
            {
                "codigo_documento": codigo,
                "categoria": categoria,
            }
            for codigo in generador.sample(codigos_categoria, cantidad)
        )

    codigos_reservados = {
        documento["codigo_documento"] for documento in reservados
    }
    codigos_entrenamiento = [
        codigo for codigo in codigos_analisis
        if codigo not in codigos_reservados
    ]
    return {
        "version": 1,
        "semilla": semilla,
        "documentos_analisis": codigos_analisis,
        "codigos_excluidos_reserva": codigos_excluidos_reserva,
        "documentos_reservados": sorted(
            reservados, key=lambda documento: documento["codigo_documento"]
        ),
        "documentos_entrenamiento": codigos_entrenamiento,
        "conteo_analisis": len(codigos_analisis),
        "conteo_reservados": len(codigos_reservados),
        "conteo_entrenamiento": len(codigos_entrenamiento),
    }


def _validar_particion(documentos, manifiesto):
    por_codigo = _validar_documentos(documentos)
    codigos_analisis = manifiesto["documentos_analisis"]
    reservados = manifiesto["documentos_reservados"]
    codigos_reservados = {
        documento["codigo_documento"] for documento in reservados
    }
    codigos_excluidos_reserva = set(
        manifiesto.get("codigos_excluidos_reserva", [])
    )
    codigos_que_deben_excluirse = (
        CODIGOS_EXCLUIDOS_RESERVA & set(codigos_analisis)
    )
    codigos_entrenamiento = manifiesto["documentos_entrenamiento"]

    if len(codigos_analisis) != NUMERO_DOCUMENTOS_ANALISIS:
        raise ValueError("El análisis debe contener exactamente 156 documentos")
    if set(codigos_analisis) != set(por_codigo):
        raise ValueError(
            "El manifiesto no coincide con los documentos etiquetados actuales"
        )
    if len(codigos_reservados) != 7:
        raise ValueError("El manifiesto debe reservar exactamente 7 documentos")
    if not codigos_excluidos_reserva <= set(codigos_analisis):
        raise ValueError(
            "El manifiesto excluye de la reserva códigos fuera del análisis"
        )
    if not codigos_que_deben_excluirse <= codigos_excluidos_reserva:
        raise ValueError(
            "El manifiesto no registra todos los códigos excluidos de la reserva"
        )
    if codigos_reservados & codigos_excluidos_reserva:
        raise ValueError(
            "Un código excluido de la reserva aparece entre los reservados"
        )
    if codigos_reservados & set(codigos_entrenamiento):
        raise ValueError("Un documento reservado aparece en el entrenamiento")
    if set(codigos_reservados) | set(codigos_entrenamiento) != set(codigos_analisis):
        raise ValueError("La partición no cubre exactamente los 156 documentos")
    if len(codigos_entrenamiento) != NUMERO_DOCUMENTOS_ENTRENAMIENTO:
        raise ValueError("El entrenamiento debe contener exactamente 149 documentos")

    conteo_reservados = Counter(
        documento["categoria"] for documento in reservados
    )
    if conteo_reservados != Counter(UMBRAL_CATEGORIAS_RESERVADAS):
        raise ValueError(
            "La reserva debe incluir 3 documentos de Software, 2 de "
            "Computación aplicada y 2 de Inteligencia artificial"
        )
    for documento in reservados:
        codigo = documento["codigo_documento"]
        if por_codigo[codigo]["categoria"] != documento["categoria"]:
            raise ValueError(
                f"La etiqueta del documento reservado {codigo} cambió"
            )
    return por_codigo


def _calcular_metricas_umbral(documentos_predichos, umbral, categorias):
    alta_confianza = [
        documento
        for documento in documentos_predichos
        if documento["confianza"] >= umbral
    ]
    revision = [
        documento
        for documento in documentos_predichos
        if documento["confianza"] < umbral
    ]
    resumen_categoria = {}
    for categoria in categorias:
        documentos_categoria = [
            documento
            for documento in documentos_predichos
            if documento["categoria_real"] == categoria
        ]
        alta_categoria = [
            documento
            for documento in documentos_categoria
            if documento["confianza"] >= umbral
        ]
        resumen_categoria[categoria] = {
            "soporte": len(documentos_categoria),
            "alta_confianza": len(alta_categoria),
            "proporcion_alta_confianza": (
                len(alta_categoria) / len(documentos_categoria)
                if documentos_categoria else 0.0
            ),
            "precision_alta_confianza": (
                sum(
                    documento["prediccion"] == categoria
                    for documento in alta_categoria
                ) / len(alta_categoria)
                if alta_categoria else None
            ),
            "sugeridos_revision": sum(
                documento["confianza"] < umbral
                for documento in documentos_categoria
            ),
        }
    return {
        "umbral": umbral,
        "documentos_total": len(documentos_predichos),
        "documentos_alta_confianza": len(alta_confianza),
        "proporcion_alta_confianza": (
            len(alta_confianza) / len(documentos_predichos)
            if documentos_predichos else 0.0
        ),
        "precision_alta_confianza": (
            sum(
                documento["prediccion"] == documento["categoria_real"]
                for documento in alta_confianza
            ) / len(alta_confianza)
            if alta_confianza else None
        ),
        "documentos_sugeridos_revision": len(revision),
        "proporcion_sugerida_revision": (
            len(revision) / len(documentos_predichos)
            if documentos_predichos else 0.0
        ),
        "por_categoria": resumen_categoria,
    }


def analizar_umbral_oof(
    documentos,
    manifiesto,
    semillas=(42, 123, 2024),
    umbrales=UMBRALES_CANDIDATOS,
):
    por_codigo = _validar_particion(documentos, manifiesto)
    codigos = manifiesto["documentos_analisis"]
    datos = [por_codigo[codigo] for codigo in codigos]
    textos = [documento["texto_limpio"] for documento in datos]
    etiquetas = [documento["categoria"] for documento in datos]
    categorias = sorted(set(etiquetas))
    conteo_categorias = Counter(etiquetas)
    if min(conteo_categorias.values()) < FOLDS_OOF:
        raise ValueError(
            "Cada categoría debe tener al menos cinco documentos para el OOF"
        )
    if not semillas:
        raise ValueError("Debe proporcionarse al menos una semilla")

    resultados_semilla = []
    for semilla in semillas:
        predicciones = [None] * len(datos)
        particion = StratifiedKFold(
            n_splits=FOLDS_OOF,
            shuffle=True,
            random_state=semilla,
        )
        for numero_fold, (indices_train, indices_test) in enumerate(
            particion.split(textos, etiquetas),
            start=1,
        ):
            etiquetas_train = [etiquetas[indice] for indice in indices_train]
            if min(Counter(etiquetas_train).values()) < FOLDS_CALIBRACION:
                raise ValueError(
                    "Un fold de entrenamiento no tiene suficientes ejemplos "
                    "para calibrar las seis categorías"
                )
            modelo = _crear_modelo_calibrado(
                semilla * 100 + numero_fold
            )
            modelo.fit(
                [textos[indice] for indice in indices_train],
                etiquetas_train,
            )
            probabilidades = modelo.predict_proba(
                [textos[indice] for indice in indices_test]
            )
            for posicion_local, indice in enumerate(indices_test):
                puntajes = {
                    categoria: float(probabilidades[
                        posicion_local,
                        list(modelo.classes_).index(categoria),
                    ])
                    for categoria in categorias
                }
                prediccion = max(puntajes, key=puntajes.get)
                predicciones[indice] = {
                    "codigo_documento": codigos[indice],
                    "categoria_real": etiquetas[indice],
                    "prediccion": prediccion,
                    "confianza": puntajes[prediccion],
                    "probabilidades": puntajes,
                }

        if any(prediccion is None for prediccion in predicciones):
            raise RuntimeError(
                f"El OOF con semilla {semilla} no predijo los 156 documentos"
            )
        metricas_por_umbral = [
            _calcular_metricas_umbral(
                predicciones, umbral, categorias
            )
            for umbral in umbrales
        ]
        resultados_semilla.append({
            "semilla": semilla,
            "codigos_oof": codigos,
            "documentos_oof": predicciones,
            "metricas_por_umbral": metricas_por_umbral,
        })

    metricas_promedio = []
    for indice, umbral in enumerate(umbrales):
        metricas_semillas = [
            resultado["metricas_por_umbral"][indice]
            for resultado in resultados_semilla
        ]
        claves_promediables = (
            "documentos_alta_confianza",
            "proporcion_alta_confianza",
            "precision_alta_confianza",
            "documentos_sugeridos_revision",
            "proporcion_sugerida_revision",
        )
        promedio = {"umbral": umbral, "semillas": len(semillas)}
        for clave in claves_promediables:
            valores = [
                metrica[clave]
                for metrica in metricas_semillas
                if metrica[clave] is not None
            ]
            promedio[f"promedio_{clave}"] = (
                sum(valores) / len(valores) if valores else None
            )
        promedio["por_categoria"] = {}
        for categoria in categorias:
            resumen_categoria = [
                metrica["por_categoria"][categoria]
                for metrica in metricas_semillas
            ]
            promedio["por_categoria"][categoria] = {
                clave: (
                    sum(item[clave] for item in resumen_categoria) / len(
                        resumen_categoria
                    )
                    if all(item[clave] is not None for item in resumen_categoria)
                    else None
                )
                for clave in (
                    "soporte",
                    "alta_confianza",
                    "proporcion_alta_confianza",
                    "precision_alta_confianza",
                    "sugeridos_revision",
                )
            }
        metricas_promedio.append(promedio)

    return {
        "configuracion": {
            "taxonomia": "seis_categorias",
            "documentos": len(datos),
            "representacion": "TfidfVectorizer(analyzer='word', ngram_range=(1, 1))",
            "clasificador": "LinearSVC(C=2.0, class_weight='balanced')",
            "calibracion": "sigmoid",
            "folds_oof": FOLDS_OOF,
            "folds_calibracion": FOLDS_CALIBRACION,
            "semillas": list(semillas),
            "vectorizador_dentro_del_pipeline_calibrado": True,
            "codigos_reservados_incluidos_en_oof": sorted(
                documento["codigo_documento"]
                for documento in manifiesto["documentos_reservados"]
            ),
            "codigos_excluidos_reserva": manifiesto.get(
                "codigos_excluidos_reserva", []
            ),
        },
        "documentos_evaluados": len(datos),
        "categorias": categorias,
        "distribucion_categorias": dict(sorted(conteo_categorias.items())),
        "metricas_promedio_por_umbral": metricas_promedio,
        "resultados_por_semilla": resultados_semilla,
    }


def _guardar_json(ruta, contenido):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(
        json.dumps(contenido, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def guardar_manifiesto_particion(documentos, semilla=42, ruta=None):
    manifiesto = crear_manifiesto_particion(documentos, semilla)
    _guardar_json(ruta or RUTA_MANIFIESTO_PARTICION, manifiesto)
    return manifiesto


def _hash_archivo(ruta):
    digest = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(1024 * 1024), b""):
            digest.update(bloque)
    return digest.hexdigest()


def entrenar_artefacto_final(
    documentos,
    manifiesto,
    umbral_revision,
    ruta_artefacto=None,
):
    if not 0.0 <= umbral_revision <= 1.0:
        raise ValueError("El umbral de revisión debe estar entre 0 y 1")
    por_codigo = _validar_particion(documentos, manifiesto)
    codigos_entrenamiento = manifiesto["documentos_entrenamiento"]
    codigos_reservados = {
        item["codigo_documento"]
        for item in manifiesto["documentos_reservados"]
    }
    if codigos_reservados & set(codigos_entrenamiento):
        raise ValueError("Los documentos reservados no pueden entrenar el modelo")

    datos_entrenamiento = [
        por_codigo[codigo] for codigo in codigos_entrenamiento
    ]
    etiquetas = [
        documento["categoria"] for documento in datos_entrenamiento
    ]
    modelo = _crear_modelo_calibrado(manifiesto["semilla"])
    modelo.fit(
        [documento["texto_limpio"] for documento in datos_entrenamiento],
        etiquetas,
    )

    categorias_por_nombre = {}
    for documento in datos_entrenamiento:
        categorias_por_nombre[documento["categoria"]] = documento["categoria_id"]
    categorias = [
        {"nombre": nombre, "id": categorias_por_nombre[nombre]}
        for nombre in sorted(categorias_por_nombre)
    ]
    if len(categorias) != 6:
        raise ValueError("El modelo final no contiene las seis categorías")

    ruta = Path(ruta_artefacto or RUTA_ARTEFACTO_MODELO)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta_temporal = ruta.with_name(
        f"{ruta.name}.{uuid.uuid4().hex}.tmp"
    )
    joblib.dump(modelo, ruta_temporal)
    os.replace(ruta_temporal, ruta)
    sha256 = _hash_archivo(ruta)
    metadata = {
        "model_name": NOMBRE_MODELO,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "scikit_learn_version": sklearn.__version__,
        "configuration": {
            "vectorizer": {
                "type": "TfidfVectorizer",
                "analyzer": "word",
                "ngram_range": [1, 1],
            },
            "classifier": {
                "type": "LinearSVC",
                "C": 2.0,
                "class_weight": "balanced",
            },
            "calibration": {
                "method": "sigmoid",
                "folds": FOLDS_CALIBRACION,
            },
        },
        "categories": categorias,
        "category_mapping": {
            item["nombre"]: item["id"] for item in categorias
        },
        "review_threshold": float(umbral_revision),
        "partition_seed": manifiesto["semilla"],
        "reserved_codes": sorted(codigos_reservados),
        "reserved_excluded_codes": manifiesto.get(
            "codigos_excluidos_reserva", []
        ),
        "analysis_codes": manifiesto["documentos_analisis"],
        "training_codes": codigos_entrenamiento,
        "training_count": len(codigos_entrenamiento),
        "training_distribution": dict(sorted(Counter(etiquetas).items())),
        "artifact_sha256": sha256,
    }
    metadata_path = ruta.with_suffix(ruta.suffix + ".metadata.json")
    _guardar_json(metadata_path, metadata)

    modelo_recargado = joblib.load(ruta)
    muestra = datos_entrenamiento[:3]
    textos_muestra = [
        documento["texto_limpio"] for documento in muestra
    ]
    probabilidades_originales = modelo.predict_proba(textos_muestra)
    probabilidades_recargadas = modelo_recargado.predict_proba(textos_muestra)
    if not np.allclose(
        probabilidades_originales,
        probabilidades_recargadas,
        rtol=0.0,
        atol=1e-12,
    ):
        raise RuntimeError(
            "El artefacto recargado no reprodujo las probabilidades de muestra"
        )
    return {
        "ruta_artefacto": str(ruta),
        "ruta_metadata": str(metadata_path),
        "metadata": metadata,
        "muestra_verificada": [item["codigo_documento"] for item in muestra],
    }


def obtener_documentos_entrenamiento():
    return obtener_documentos_para_entrenamiento()
