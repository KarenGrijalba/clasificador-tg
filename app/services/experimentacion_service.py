"""
Experimentos de clasificación temática y comparación de modelos.
"""

import csv
import json
import random
import re
import time
import unicodedata
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression, SGDClassifier
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.feature_selection import SelectKBest, chi2
from sklearn.svm import LinearSVC
from sklearn.feature_extraction.text import TfidfVectorizer
from imblearn.over_sampling import RandomOverSampler, SMOTE
from imblearn.under_sampling import RandomUnderSampler

from app.database.repositories.representacion_repository import (
    obtener_representacion_activa,
)
from app.database.repositories.texto_repository import (
    obtener_campos_experimentales,
    obtener_textos_limpios,
)
from app.services.extraccion_service import limpiar_texto
from app.services.normalizacion_service import normalizar_texto_latex


RAIZ_PROYECTO = Path(__file__).resolve().parents[2]
RUTA_ETIQUETAS_POR_DEFECTO = (
    RAIZ_PROYECTO / "salidas_etl" / "documentos_enriquecidos.csv"
)
RUTA_ETIQUETAS_SEIS_CATEGORIAS = (
    RAIZ_PROYECTO / "documentos_clasificados_categorias.csv"
)
RUTA_HISTORIAL_POR_DEFECTO = (
    RAIZ_PROYECTO / "salidas_etl" / "historial_experimentos.json"
)


def _cargar_etiquetas(
    ruta_etiquetas,
    columna_etiqueta="subcategoria_principal_real",
):
    ruta = Path(ruta_etiquetas)
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el archivo de etiquetas: {ruta}")

    with ruta.open("r", encoding="utf-8-sig", newline="") as archivo:
        lector = csv.DictReader(archivo)
        columnas_requeridas = {
            "codigo_documento",
            columna_etiqueta,
        }
        faltantes = columnas_requeridas - set(lector.fieldnames or [])
        if faltantes:
            raise ValueError(
                "Faltan columnas requeridas en el archivo de etiquetas: "
                + ", ".join(sorted(faltantes))
            )

        etiquetas = {}
        for fila in lector:
            codigo = fila["codigo_documento"].strip()
            etiqueta = fila[columna_etiqueta].strip()
            if not codigo or not etiqueta:
                raise ValueError("El archivo de etiquetas contiene filas incompletas")
            if codigo in etiquetas and etiquetas[codigo] != etiqueta:
                raise ValueError(f"El documento {codigo} tiene etiquetas diferentes")
            etiquetas[codigo] = etiqueta
    return etiquetas


def _obtener_datos_representacion(
    tecnica,
    etiquetas_por_codigo,
    n_splits,
    minimo_ejemplos,
):
    representacion = obtener_representacion_activa(tecnica)
    codigos = representacion["document_codes"]
    faltantes = [codigo for codigo in codigos if codigo not in etiquetas_por_codigo]
    if faltantes:
        raise ValueError(
            f"Faltan etiquetas para {len(faltantes)} documentos de {tecnica}"
        )

    conteo = Counter(etiquetas_por_codigo[codigo] for codigo in codigos)
    umbral = max(n_splits, minimo_ejemplos)
    clases_excluidas = sorted(
        clase for clase, cantidad in conteo.items() if cantidad < umbral
    )
    codigos_validos = [
        codigo for codigo in codigos
        if conteo[etiquetas_por_codigo[codigo]] >= umbral
    ]
    filas_validas = [codigos.index(codigo) for codigo in codigos_validos]
    etiquetas = [etiquetas_por_codigo[codigo] for codigo in codigos_validos]
    return {
        "matrix": representacion["matrix"][filas_validas],
        "etiquetas": etiquetas,
        "clases": sorted(set(etiquetas)),
        "clases_excluidas": clases_excluidas,
    }


def _modelos_supervisados():
    return {
        "dummy_frecuencia": DummyClassifier(
            strategy="most_frequent", random_state=42
        ),
        "multinomial_nb": MultinomialNB(),
        "complement_nb": ComplementNB(),
        "regresion_logistica": LogisticRegression(
            class_weight="balanced", max_iter=3000, random_state=42
        ),
        "svm_lineal": LinearSVC(class_weight="balanced", random_state=42),
        "sgd_hinge": SGDClassifier(
            loss="hinge", class_weight="balanced", max_iter=2000,
            random_state=42, tol=1e-3
        ),
        "sgd_log_loss": SGDClassifier(
            loss="log_loss", class_weight="balanced", max_iter=2000,
            random_state=42, tol=1e-3
        ),
    }


def _evaluar_modelo(modelo, matriz, etiquetas, particion, nombres_clase):
    predicciones = cross_val_predict(
        modelo,
        matriz,
        etiquetas,
        cv=particion,
        method="predict",
        n_jobs=None,
    )
    reporte = classification_report(
        etiquetas,
        predicciones,
        labels=nombres_clase,
        output_dict=True,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(etiquetas, predicciones)),
        "balanced_accuracy": float(
            balanced_accuracy_score(etiquetas, predicciones)
        ),
        "macro_f1": float(
            f1_score(
                etiquetas,
                predicciones,
                labels=nombres_clase,
                average="macro",
                zero_division=0,
            )
        ),
        "weighted_f1": float(
            f1_score(
                etiquetas,
                predicciones,
                labels=nombres_clase,
                average="weighted",
                zero_division=0,
            )
        ),
        "metricas_por_clase": {
            clase: {
                "precision": float(valores["precision"]),
                "recall": float(valores["recall"]),
                "f1": float(valores["f1-score"]),
                "soporte": int(valores["support"]),
            }
            for clase, valores in reporte.items()
            if clase in nombres_clase
        },
    }


def comparar_modelos(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    n_splits=2,
    random_state=42,
):
    """Compara clasificadores sobre las representaciones persistidas."""
    if n_splits < 2:
        raise ValueError("n_splits debe ser mayor o igual a 2")

    etiquetas_por_codigo = _cargar_etiquetas(ruta_etiquetas)
    resultados = []

    for tecnica in ("bow", "tfidf"):
        datos = _obtener_datos_representacion(
            tecnica, etiquetas_por_codigo, n_splits, minimo_ejemplos=1
        )
        matriz = datos["matrix"]
        etiquetas = datos["etiquetas"]
        nombres_clase = datos["clases"]
        clases_excluidas = datos["clases_excluidas"]
        particion = StratifiedKFold(
            n_splits=n_splits, shuffle=True, random_state=random_state
        )

        for nombre, modelo in _modelos_supervisados().items():
            metricas = _evaluar_modelo(
                modelo, matriz, etiquetas, particion, nombres_clase
            )
            resultados.append({
                "representacion": tecnica,
                "modelo": nombre,
                "documentos_evaluados": len(etiquetas),
                "clases_evaluadas": len(nombres_clase),
                "clases_excluidas_por_baja_representacion": clases_excluidas,
                "metricas": metricas,
            })

    resultados.sort(
        key=lambda resultado: (
            resultado["metricas"]["macro_f1"],
            resultado["metricas"]["balanced_accuracy"],
        ),
        reverse=True,
    )
    return {
        "configuracion": {
            "n_splits": n_splits,
            "random_state": random_state,
            "etiquetas": str(Path(ruta_etiquetas)),
            "representaciones": ["bow", "tfidf"],
            "criterio_principal": "macro_f1",
        },
        "resultados": resultados,
    }


def _promediar_metricas(resultados):
    metricas_numericas = (
        "accuracy",
        "balanced_accuracy",
        "macro_f1",
        "weighted_f1",
    )
    promedio = {
        metrica: sum(item[metrica] for item in resultados) / len(resultados)
        for metrica in metricas_numericas
    }
    promedio["desviacion_macro_f1"] = (
        sum(
            (item["macro_f1"] - promedio["macro_f1"]) ** 2
            for item in resultados
        ) / len(resultados)
    ) ** 0.5
    return promedio


def _evaluar_repetido(
    modelo,
    matriz,
    etiquetas,
    nombres_clase,
    n_splits,
    semillas,
):
    metricas_por_semilla = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits, shuffle=True, random_state=semilla
        )
        metricas = _evaluar_modelo(
            modelo, matriz, etiquetas, particion, nombres_clase
        ) 
        metricas_por_semilla.append({
            metrica: metricas[metrica]
            for metrica in (
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "weighted_f1",
            )
        })
    return {
        "promedio": _promediar_metricas(metricas_por_semilla),
        "por_semilla": [
            {"semilla": semilla, "metricas": metricas}
            for semilla, metricas in zip(semillas, metricas_por_semilla)
        ],
    }


def _evaluar_repetido_pipeline(
    pipeline,
    textos,
    etiquetas,
    nombres_clase,
    n_splits,
    semillas,
):
    metricas_por_semilla = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits, shuffle=True, random_state=semilla
        )
        predicciones = cross_val_predict(
            pipeline,
            textos,
            etiquetas,
            cv=particion,
            method="predict",
        )
        reporte = classification_report(
            etiquetas,
            predicciones,
            labels=nombres_clase,
            output_dict=True,
            zero_division=0,
        )
        metricas_por_semilla.append({
            "accuracy": float(accuracy_score(etiquetas, predicciones)),
            "balanced_accuracy": float(
                balanced_accuracy_score(etiquetas, predicciones)
            ),
            "macro_f1": float(
                f1_score(
                    etiquetas,
                    predicciones,
                    labels=nombres_clase,
                    average="macro",
                    zero_division=0,
                )
            ),
            "weighted_f1": float(
                f1_score(
                    etiquetas,
                    predicciones,
                    labels=nombres_clase,
                    average="weighted",
                    zero_division=0,
                )
            ),
            "metricas_por_clase": {
                clase: {
                    "precision": float(valores["precision"]),
                    "recall": float(valores["recall"]),
                    "f1": float(valores["f1-score"]),
                    "soporte": int(valores["support"]),
                }
                for clase, valores in reporte.items()
                if clase in nombres_clase
            },
        })
    resumen = _promediar_metricas(metricas_por_semilla)
    return {
        "promedio": resumen,
        "por_semilla": [
            {"semilla": semilla, "metricas": metricas}
            for semilla, metricas in zip(semillas, metricas_por_semilla)
        ],
    }


def ejecutar_fase_representaciones(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Compara TF-IDF de palabras, bigramas y caracteres sin fuga de datos."""
    etiquetas_por_codigo = _cargar_etiquetas(ruta_etiquetas)
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = list(textos_por_codigo)
    faltantes = [codigo for codigo in codigos if codigo not in etiquetas_por_codigo]
    if faltantes:
        raise ValueError(
            f"Faltan etiquetas para {len(faltantes)} documentos con texto limpio"
        )

    conteo = Counter(etiquetas_por_codigo[codigo] for codigo in codigos)
    minimo_ejemplos = 5
    n_splits = 5
    clases_excluidas = sorted(
        clase for clase, cantidad in conteo.items() if cantidad < minimo_ejemplos
    )
    codigos_validos = [
        codigo for codigo in codigos
        if conteo[etiquetas_por_codigo[codigo]] >= minimo_ejemplos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos_validos]
    etiquetas = [etiquetas_por_codigo[codigo] for codigo in codigos_validos]
    clases = sorted(set(etiquetas))
    configuraciones = {
        "tfidf_palabras_unigramas": {
            "analyzer": "word",
            "ngram_range": (1, 1),
            "sublinear_tf": True,
        },
        "tfidf_palabras_bigramas": {
            "analyzer": "word",
            "ngram_range": (1, 2),
            "sublinear_tf": True,
        },
        "tfidf_caracteres": {
            "analyzer": "char_wb",
            "ngram_range": (3, 5),
            "sublinear_tf": True,
        },
    }
    resultados = []
    for nombre, parametros in configuraciones.items():
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(**parametros)),
            ("clasificador", LinearSVC(
                C=2.0, class_weight="balanced", random_state=42
            )),
        ])
        metricas = _evaluar_repetido_pipeline(
            pipeline, textos, etiquetas, clases, n_splits, semillas
        )
        resultados.append({
            "representacion": nombre,
            "modelo": "svm_lineal_c_2.0",
            "documentos_evaluados": len(etiquetas),
            "clases_evaluadas": len(clases),
            "clases_excluidas_por_baja_representacion": clases_excluidas,
            "metricas": metricas,
        })
    resultados.sort(
        key=lambda item: item["metricas"]["promedio"]["macro_f1"],
        reverse=True,
    )
    return {
        "configuracion": {
            "columna_etiqueta": "subcategoria_principal_real",
            "minimo_ejemplos": minimo_ejemplos,
            "n_splits": n_splits,
            "semillas": list(semillas),
            "clasificador": "LinearSVC",
            "C": 2.0,
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "criterio_principal": "macro_f1_promedio",
        },
        "resultados": resultados,
    }


def ejecutar_fase_analisis_errores(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Analiza errores out-of-fold del mejor esquema de representación."""
    etiquetas_por_codigo = _cargar_etiquetas(ruta_etiquetas)
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    conteo = Counter(
        etiquetas_por_codigo[codigo]
        for codigo in textos_por_codigo
        if codigo in etiquetas_por_codigo
    )
    minimo_ejemplos = 5
    n_splits = 5
    codigos_validos = [
        codigo for codigo in textos_por_codigo
        if codigo in etiquetas_por_codigo
        and conteo[etiquetas_por_codigo[codigo]] >= minimo_ejemplos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos_validos]
    etiquetas = [etiquetas_por_codigo[codigo] for codigo in codigos_validos]
    clases = sorted(set(etiquetas))
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            analyzer="word", ngram_range=(1, 1), sublinear_tf=True
        )),
        ("clasificador", LinearSVC(
            C=2.0, class_weight="balanced", random_state=42
        )),
    ])

    matriz_confusion = [
        [0 for _ in clases]
        for _ in clases
    ]
    metricas_por_semilla = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits, shuffle=True, random_state=semilla
        )
        predicciones = cross_val_predict(
            pipeline, textos, etiquetas, cv=particion, method="predict"
        )
        matriz = confusion_matrix(
            etiquetas, predicciones, labels=clases
        )
        for fila in range(len(clases)):
            for columna in range(len(clases)):
                matriz_confusion[fila][columna] += int(matriz[fila, columna])
        reporte = classification_report(
            etiquetas, predicciones, labels=clases,
            output_dict=True, zero_division=0
        )
        metricas_por_semilla.append({
            "semilla": semilla,
            "macro_f1": float(
                f1_score(
                    etiquetas, predicciones, labels=clases,
                    average="macro", zero_division=0
                )
            ),
            "metricas_por_clase": {
                clase: {
                    "precision": float(valores["precision"]),
                    "recall": float(valores["recall"]),
                    "f1": float(valores["f1-score"]),
                    "soporte": int(valores["support"]),
                }
                for clase, valores in reporte.items()
                if clase in clases
            },
        })

    confusiones = []
    for fila, clase_real in enumerate(clases):
        for columna, clase_predicha in enumerate(clases):
            if fila != columna and matriz_confusion[fila][columna] > 0:
                confusiones.append({
                    "clase_real": clase_real,
                    "clase_predicha": clase_predicha,
                    "cantidad": matriz_confusion[fila][columna],
                })
    confusiones.sort(key=lambda item: item["cantidad"], reverse=True)

    clase_mayoritaria = "Desarrollo de aplicaciones"
    errores_mayoritaria = [
        item for item in confusiones
        if item["clase_real"] == clase_mayoritaria
        or item["clase_predicha"] == clase_mayoritaria
    ]
    return {
        "configuracion": {
            "columna_etiqueta": "subcategoria_principal_real",
            "representacion": "tfidf_palabras_unigramas",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "minimo_ejemplos": minimo_ejemplos,
            "n_splits": n_splits,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
        },
        "documentos_evaluados": len(etiquetas),
        "clases_evaluadas": len(clases),
        "clases_excluidas_por_baja_representacion": sorted(
            clase for clase, cantidad in conteo.items()
            if cantidad < minimo_ejemplos
        ),
        "clases": clases,
        "matriz_confusion_acumulada": matriz_confusion,
        "confusiones_principales": confusiones[:20],
        "confusiones_relacionadas_con_desarrollo_de_aplicaciones": (
            errores_mayoritaria
        ),
        "metricas_por_semilla": metricas_por_semilla,
    }


def _metricas_predicciones(etiquetas, predicciones, clases):
    reporte = classification_report(
        etiquetas,
        predicciones,
        labels=clases,
        output_dict=True,
        zero_division=0,
    )
    return {
        "accuracy": float(accuracy_score(etiquetas, predicciones)),
        "balanced_accuracy": float(
            balanced_accuracy_score(etiquetas, predicciones)
        ),
        "macro_f1": float(
            f1_score(
                etiquetas,
                predicciones,
                labels=clases,
                average="macro",
                zero_division=0,
            )
        ),
        "weighted_f1": float(
            f1_score(
                etiquetas,
                predicciones,
                labels=clases,
                average="weighted",
                zero_division=0,
            )
        ),
        "metricas_por_clase": {
            clase: {
                "precision": float(valores["precision"]),
                "recall": float(valores["recall"]),
                "f1": float(valores["f1-score"]),
                "soporte": int(valores["support"]),
            }
            for clase, valores in reporte.items()
            if clase in clases
        },
    }


def ejecutar_fase_jerarquica(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Compara clasificación plana contra clasificación categoría-subcategoría."""
    etiquetas_por_codigo = _cargar_etiquetas(ruta_etiquetas)
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in etiquetas_por_codigo
    ]
    # Las etiquetas se cargan por columna separada para preservar la relación.
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    subcategorias = _cargar_etiquetas(
        ruta_etiquetas, "subcategoria_principal_real"
    )
    conteo_subcategorias = Counter(subcategorias[codigo] for codigo in codigos)
    minimo_ejemplos = 5
    codigos = [
        codigo for codigo in codigos
        if conteo_subcategorias[subcategorias[codigo]] >= minimo_ejemplos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas_categoria = [categorias[codigo] for codigo in codigos]
    etiquetas_subcategoria = [subcategorias[codigo] for codigo in codigos]
    clases_categoria = sorted(set(etiquetas_categoria))
    clases_subcategoria = sorted(set(etiquetas_subcategoria))
    n_splits = 5
    resultados = []

    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits, shuffle=True, random_state=semilla
        )
        pred_categoria = [None] * len(textos)
        pred_subcategoria = [None] * len(textos)
        pred_plana = [None] * len(textos)
        for indices_entrenamiento, indices_prueba in particion.split(
            textos, etiquetas_subcategoria
        ):
            textos_entrenamiento = [
                textos[indice] for indice in indices_entrenamiento
            ]
            textos_prueba = [textos[indice] for indice in indices_prueba]
            modelo_categoria = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word", ngram_range=(1, 1), sublinear_tf=True
                )),
                ("clasificador", LinearSVC(
                    C=2.0, class_weight="balanced", random_state=42
                )),
            ])
            modelo_categoria.fit(
                textos_entrenamiento,
                [etiquetas_categoria[indice] for indice in indices_entrenamiento],
            )
            categorias_predichas = modelo_categoria.predict(textos_prueba)
            for posicion, indice in enumerate(indices_prueba):
                pred_categoria[indice] = categorias_predichas[posicion]

            modelo_plano = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word", ngram_range=(1, 1), sublinear_tf=True
                )),
                ("clasificador", LinearSVC(
                    C=2.0, class_weight="balanced", random_state=42
                )),
            ])
            modelo_plano.fit(
                textos_entrenamiento,
                [etiquetas_subcategoria[indice] for indice in indices_entrenamiento],
            )
            subcategorias_planas = modelo_plano.predict(textos_prueba)
            for posicion, indice in enumerate(indices_prueba):
                pred_plana[indice] = subcategorias_planas[posicion]

            modelos_por_categoria = {}
            for categoria in set(
                etiquetas_categoria[indice] for indice in indices_entrenamiento
            ):
                indices_categoria = [
                    indice for indice in indices_entrenamiento
                    if etiquetas_categoria[indice] == categoria
                ]
                clases_categoria_sub = sorted({
                    etiquetas_subcategoria[indice]
                    for indice in indices_categoria
                })
                if len(clases_categoria_sub) < 2:
                    continue
                modelo_subcategoria = Pipeline([
                    ("tfidf", TfidfVectorizer(
                        analyzer="word", ngram_range=(1, 1), sublinear_tf=True
                    )),
                    ("clasificador", LinearSVC(
                        C=2.0, class_weight="balanced", random_state=42
                    )),
                ])
                modelo_subcategoria.fit(
                    [textos[indice] for indice in indices_categoria],
                    [etiquetas_subcategoria[indice] for indice in indices_categoria],
                )
                modelos_por_categoria[categoria] = modelo_subcategoria

            for posicion, indice in enumerate(indices_prueba):
                modelo_subcategoria = modelos_por_categoria.get(
                    categorias_predichas[posicion]
                )
                if modelo_subcategoria is None:
                    pred_subcategoria[indice] = subcategorias_planas[posicion]
                else:
                    pred_subcategoria[indice] = modelo_subcategoria.predict(
                        [textos[indice]]
                    )[0]

        resultados.append({
            "semilla": semilla,
            "categoria": _metricas_predicciones(
                etiquetas_categoria, pred_categoria, clases_categoria
            ),
            "subcategoria_plana": _metricas_predicciones(
                etiquetas_subcategoria, pred_plana, clases_subcategoria
            ),
            "subcategoria_jerarquica": _metricas_predicciones(
                etiquetas_subcategoria, pred_subcategoria, clases_subcategoria
            ),
        })

    return {
        "configuracion": {
            "estructura": "categoria_tematica -> subcategoria_principal_real",
            "representacion": "tfidf_palabras_unigramas",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "minimo_ejemplos_subcategoria": minimo_ejemplos,
            "n_splits": n_splits,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
        },
        "documentos_evaluados": len(codigos),
        "categorias_evaluadas": len(clases_categoria),
        "subcategorias_evaluadas": len(clases_subcategoria),
        "subcategorias_excluidas_por_baja_representacion": sorted(
            clase for clase, cantidad in conteo_subcategorias.items()
            if cantidad < minimo_ejemplos
        ),
        "resultados_por_semilla": resultados,
    }


def ejecutar_fase_auditoria_taxonomia(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa vistas alternativas de la taxonomía sin modificar sus etiquetas."""
    etiquetas_subcategoria = _cargar_etiquetas(
        ruta_etiquetas, "subcategoria_principal_real"
    )
    etiquetas_categoria = _cargar_etiquetas(
        ruta_etiquetas, "categoria_tematica"
    )
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in etiquetas_subcategoria and codigo in etiquetas_categoria
    ]
    conteo = Counter(etiquetas_subcategoria[codigo] for codigo in codigos)
    minimo_ejemplos = 5
    codigos_validos = [
        codigo for codigo in codigos
        if conteo[etiquetas_subcategoria[codigo]] >= minimo_ejemplos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos_validos]
    etiquetas = [etiquetas_subcategoria[codigo] for codigo in codigos_validos]
    clases = sorted(set(etiquetas))
    dominante = "Desarrollo de aplicaciones"
    sin_dominante = [
        indice for indice, etiqueta in enumerate(etiquetas)
        if etiqueta != dominante
    ]

    grupos_candidatos = {
        "software_e_ingenieria": {
            "Desarrollo de aplicaciones",
            "Arquitectura de software",
            "Pruebas y calidad de software",
        },
        "inteligencia_artificial": {
            "Aprendizaje automático (Machine Learning)",
            "Aprendizaje profundo (Deep Learning)",
            "Procesamiento de lenguaje natural",
        },
        "informatica_aplicada": {
            "Informática aplicada a la agricultura",
            "Informática aplicada a la industria y otros sectores",
            "Informática en salud",
            "Tecnologías educativas",
        },
    }
    resultados = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=5, shuffle=True, random_state=semilla
        )
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word", ngram_range=(1, 1), sublinear_tf=True
            )),
            ("clasificador", LinearSVC(
                C=2.0, class_weight="balanced", random_state=42
            )),
        ])
        predicciones = cross_val_predict(
            pipeline, textos, etiquetas, cv=particion, method="predict"
        )
        metricas_sin_dominante = _metricas_predicciones(
            [etiquetas[i] for i in sin_dominante],
            [predicciones[i] for i in sin_dominante],
            sorted(set(etiquetas[i] for i in sin_dominante)),
        )
        metricas_grupos = {}
        for nombre_grupo, clases_grupo in grupos_candidatos.items():
            if not any(etiqueta in clases_grupo for etiqueta in etiquetas):
                continue
            reales = [
                nombre_grupo if etiqueta in clases_grupo
                else etiquetas[indice]
                for indice, etiqueta in enumerate(etiquetas)
            ]
            predichas = [
                nombre_grupo if prediccion in clases_grupo
                else predicciones[indice]
                for indice, prediccion in enumerate(predicciones)
            ]
            clases_grupo_eval = sorted(set(reales) | set(predichas))
            metricas_grupos[nombre_grupo] = _metricas_predicciones(
                reales, predichas, clases_grupo_eval
            )
        resultados.append({
            "semilla": semilla,
            "todas_las_subcategorias": _metricas_predicciones(
                etiquetas, predicciones, clases
            ),
            "sin_desarrollo_de_aplicaciones": metricas_sin_dominante,
            "grupos_candidatos": metricas_grupos,
        })

    return {
        "configuracion": {
            "representacion": "tfidf_palabras_unigramas",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "minimo_ejemplos": minimo_ejemplos,
            "n_splits": 5,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "desarrollo_de_aplicaciones_se_conserva": True,
        },
        "documentos_evaluados": len(etiquetas),
        "distribucion_clases_evaluadas": dict(
            sorted(Counter(etiquetas).items())
        ),
        "clases_excluidas_por_baja_representacion": sorted(
            clase for clase, cantidad in conteo.items()
            if cantidad < minimo_ejemplos
        ),
        "grupos_candidatos_no_aplicados": {
            nombre: sorted(clases)
            for nombre, clases in grupos_candidatos.items()
        },
        "resultados_por_semilla": resultados,
    }


MAPA_SUBCATEGORIA_SIMPLIFICADA = {
    "Desarrollo de aplicaciones": "Desarrollo de software",
    "Arquitectura de software": "Desarrollo de software",
    "Pruebas y calidad de software": "Desarrollo de software",
    "Aprendizaje automático (Machine Learning)": "Inteligencia artificial y PLN",
    "Aprendizaje profundo (Deep Learning)": "Inteligencia artificial y PLN",
    "Procesamiento de lenguaje natural": "Inteligencia artificial y PLN",
    "Informática aplicada a la agricultura": "Informática aplicada",
    "Informática aplicada a la industria y otros sectores": "Informática aplicada",
    "Informática en salud": "Informática aplicada",
    "Tecnologías educativas": "Informática aplicada",
    "Bases de datos y analítica": "Datos y analítica",
    "Ciencia de datos": "Datos y analítica",
    "Minería de datos": "Datos y analítica",
    "Diseño y análisis de algoritmos": "Algoritmos y optimización",
    "Optimización": "Algoritmos y optimización",
    "Ciberseguridad": "Seguridad y privacidad",
    "Protección de datos": "Seguridad y privacidad",
    "Accesibilidad digital": "Interacción humano-computador",
    "Experiencia de usuario (UX)": "Interacción humano-computador",
    "Computación en la nube": "Sistemas, redes e IoT",
    "Internet de las cosas (IoT)": "Sistemas, redes e IoT",
    "Sensores y adquisición de datos": "Sistemas, redes e IoT",
    "Gestión de proyectos de TI": "Gestión de TI",
}


def ejecutar_fase_taxonomia_simplificada(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa la taxonomía reducida con salida temática y subcategoría."""
    subcategorias = _cargar_etiquetas(
        ruta_etiquetas, "subcategoria_principal_real"
    )
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in subcategorias and codigo in categorias
    ]
    etiquetas_simplificadas = {}
    no_mapeadas = []
    for codigo in codigos:
        subcategoria = subcategorias[codigo]
        grupo = MAPA_SUBCATEGORIA_SIMPLIFICADA.get(subcategoria)
        if grupo is None:
            no_mapeadas.append(subcategoria)
        else:
            etiquetas_simplificadas[codigo] = grupo
    if no_mapeadas:
        raise ValueError(
            "Subcategorías sin mapeo simplificado: "
            + ", ".join(sorted(set(no_mapeadas)))
        )

    conteo_categorias = Counter(categorias[codigo] for codigo in codigos)
    codigos_categoria = [
        codigo for codigo in codigos
        if conteo_categorias[categorias[codigo]] >= 5
    ]
    textos_categoria = [
        textos_por_codigo[codigo] for codigo in codigos_categoria
    ]
    etiquetas_categoria = [categorias[codigo] for codigo in codigos_categoria]
    etiquetas_simplificadas_lista = [
        etiquetas_simplificadas[codigo] for codigo in codigos
    ]
    conteo_simplificadas = Counter(etiquetas_simplificadas_lista)
    codigos_simplificada = [
        codigo for codigo in codigos
        if conteo_simplificadas[etiquetas_simplificadas[codigo]] >= 5
    ]
    textos_simplificada = [
        textos_por_codigo[codigo] for codigo in codigos_simplificada
    ]
    etiquetas_simplificadas_lista = [
        etiquetas_simplificadas[codigo] for codigo in codigos_simplificada
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    clases_categoria = sorted(set(etiquetas_categoria))
    clases_simplificadas = sorted(set(etiquetas_simplificadas_lista))
    resultados = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=5, shuffle=True, random_state=semilla
        )
        modelo_categoria = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word", ngram_range=(1, 1), sublinear_tf=True
            )),
            ("clasificador", LinearSVC(
                C=2.0, class_weight="balanced", random_state=42
            )),
        ])
        modelo_subcategoria = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word", ngram_range=(1, 1), sublinear_tf=True
            )),
            ("clasificador", LinearSVC(
                C=2.0, class_weight="balanced", random_state=42
            )),
        ])
        pred_categoria = cross_val_predict(
            modelo_categoria,
            textos_categoria,
            etiquetas_categoria,
            cv=particion,
            method="predict",
        )
        pred_subcategoria = cross_val_predict(
            modelo_subcategoria,
            textos_simplificada,
            etiquetas_simplificadas_lista,
            cv=particion,
            method="predict",
        )
        resultados.append({
            "semilla": semilla,
            "categoria_tematica_principal": _metricas_predicciones(
                etiquetas_categoria, pred_categoria, clases_categoria
            ),
            "subcategoria_simplificada": _metricas_predicciones(
                etiquetas_simplificadas_lista,
                pred_subcategoria,
                clases_simplificadas,
            ),
        })

    return {
        "configuracion": {
            "salidas": [
                "categoria_tematica_principal",
                "subcategoria_simplificada",
            ],
            "representacion": "tfidf_palabras_unigramas",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "n_splits": 5,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "subcategorias_originales": 23,
            "subcategorias_simplificadas": len(clases_simplificadas),
            "desarrollo_de_aplicaciones_se_conserva": True,
        },
        "documentos_evaluados": len(codigos),
        "documentos_evaluados_categoria": len(codigos_categoria),
        "documentos_evaluados_subcategoria_simplificada": len(
            codigos_simplificada
        ),
        "distribucion_subcategorias_simplificadas": dict(
            sorted(Counter(etiquetas_simplificadas_lista).items())
        ),
        "categorias_excluidas_por_baja_representacion": sorted(
            clase for clase, cantidad in conteo_categorias.items()
            if cantidad < 5
        ),
        "subcategorias_simplificadas_excluidas_por_baja_representacion": (
            sorted(
                clase for clase, cantidad in conteo_simplificadas.items()
                if cantidad < 5
            )
        ),
        "mapeo_subcategorias": MAPA_SUBCATEGORIA_SIMPLIFICADA,
        "resultados_por_semilla": resultados,
    }


def ejecutar_fase_categoria_principal(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa únicamente la categoría temática con TF-IDF y LinearSVC."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in categorias
    ]
    conteo = Counter(categorias[codigo] for codigo in codigos)
    minimo_ejemplos = 5
    codigos_validos = [
        codigo for codigo in codigos
        if conteo[categorias[codigo]] >= minimo_ejemplos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos_validos]
    etiquetas = [categorias[codigo] for codigo in codigos_validos]
    clases = sorted(set(etiquetas))
    resultados = []

    for semilla in semillas:
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )),
            ("clasificador", LinearSVC(
                C=2.0,
                class_weight="balanced",
                random_state=42,
            )),
        ])
        particion = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = cross_val_predict(
            pipeline,
            textos,
            etiquetas,
            cv=particion,
            method="predict",
        )
        resultados.append({
            "semilla": semilla,
            "metricas": _metricas_predicciones(
                etiquetas,
                predicciones,
                clases,
            ),
        })

    metricas_promedio = _promediar_metricas([
        resultado["metricas"]
        for resultado in resultados
    ])
    return {
        "configuracion": {
            "salida": "categoria_tematica",
            "representacion": "tfidf",
            "vectorizador": {
                "analyzer": "word",
                "ngram_range": [1, 1],
                "sublinear_tf": True,
            },
            "modelo": "svm_lineal_c_2.0",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "minimo_ejemplos_por_categoria": minimo_ejemplos,
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "categorias_excluidas_por_baja_representacion": sorted(
            clase for clase, cantidad in conteo.items()
            if cantidad < minimo_ejemplos
        ),
        "distribucion_categorias_evaluadas": dict(
            sorted(Counter(etiquetas).items())
        ),
        "metricas_promedio": metricas_promedio,
        "resultados_por_semilla": resultados,
    }


MAPA_CATEGORIA_OPERATIVA = {
    "Computación aplicada": "Computación aplicada",
    "Inteligencia artificial": "Inteligencia artificial",
    "Software e ingeniería de software": "Software e ingeniería de software",
}


def _mapear_categoria_operativa(categoria):
    if categoria in MAPA_CATEGORIA_OPERATIVA:
        return MAPA_CATEGORIA_OPERATIVA[categoria]
    categoria_sin_acentos = (
        categoria.replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
        .replace("�", "")
        .lower()
    )
    if "computacin aplicada" in categoria_sin_acentos:
        return "Computación aplicada"
    if "inteligencia artificial" in categoria_sin_acentos:
        return "Inteligencia artificial"
    if "software e ingeniera de software" in categoria_sin_acentos:
        return "Software e ingeniería de software"
    return "Otras áreas de computación"


def ejecutar_fase_taxonomia_cuatro_categorias(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa una taxonomía operativa de cuatro categorías con cobertura total."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in categorias
    ]
    etiquetas_operativas = {
        codigo: _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    }
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas = [etiquetas_operativas[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    resultados = []

    for semilla in semillas:
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )),
            ("clasificador", LinearSVC(
                C=2.0,
                class_weight="balanced",
                random_state=42,
            )),
        ])
        particion = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = cross_val_predict(
            pipeline,
            textos,
            etiquetas,
            cv=particion,
            method="predict",
        )
        resultados.append({
            "semilla": semilla,
            "metricas": _metricas_predicciones(
                etiquetas,
                predicciones,
                clases,
            ),
        })

    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf",
            "vectorizador": {
                "analyzer": "word",
                "ngram_range": [1, 1],
                "sublinear_tf": True,
            },
            "modelo": "svm_lineal_c_2.0",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "cobertura_documentos": "total",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias_operativas": dict(
            sorted(Counter(etiquetas).items())
        ),
        "mapeo_categorias": {
            **MAPA_CATEGORIA_OPERATIVA,
            "categorias_no_mapeadas": "Otras áreas de computación",
        },
        "categorias_originales_en_otras_areas": sorted(
            set(categorias.values()) - set(MAPA_CATEGORIA_OPERATIVA)
        ),
        "metricas_promedio": _promediar_metricas([
            resultado["metricas"] for resultado in resultados
        ]),
        "resultados_por_semilla": resultados,
    }


def ejecutar_fase_errores_cuatro_categorias(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Analiza errores del modelo operativo de cuatro categorías."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in categorias
    ]
    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    matriz_acumulada = [[0 for _ in clases] for _ in clases]
    resultados_por_semilla = []

    for semilla in semillas:
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )),
            ("clasificador", LinearSVC(
                C=2.0,
                class_weight="balanced",
                random_state=42,
            )),
        ])
        particion = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = cross_val_predict(
            pipeline,
            textos,
            etiquetas,
            cv=particion,
            method="predict",
        )
        matriz = confusion_matrix(etiquetas, predicciones, labels=clases)
        for fila in range(len(clases)):
            for columna in range(len(clases)):
                matriz_acumulada[fila][columna] += int(matriz[fila, columna])
        resultados_por_semilla.append({
            "semilla": semilla,
            "metricas": _metricas_predicciones(
                etiquetas,
                predicciones,
                clases,
            ),
        })

    confusiones = []
    for fila, clase_real in enumerate(clases):
        for columna, clase_predicha in enumerate(clases):
            if fila != columna and matriz_acumulada[fila][columna] > 0:
                confusiones.append({
                    "clase_real": clase_real,
                    "clase_predicha": clase_predicha,
                    "cantidad": matriz_acumulada[fila][columna],
                })
    confusiones.sort(key=lambda item: item["cantidad"], reverse=True)

    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf",
            "vectorizador": {
                "analyzer": "word",
                "ngram_range": [1, 1],
                "sublinear_tf": True,
            },
            "modelo": "svm_lineal_c_2.0",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
        },
        "documentos_evaluados": len(etiquetas),
        "clases": clases,
        "distribucion_categorias_operativas": dict(
            sorted(Counter(etiquetas).items())
        ),
        "matriz_confusion_acumulada": matriz_acumulada,
        "confusiones_principales": confusiones,
        "resultados_por_semilla": resultados_por_semilla,
    }


def ejecutar_experimento_analisis_otras_areas(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Analiza documentos y confusiones de Otras áreas de computación."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [codigo for codigo in textos_por_codigo if codigo in categorias]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas_originales = [categorias[codigo] for codigo in codigos]
    etiquetas = [
        _mapear_categoria_operativa(categoria)
        for categoria in etiquetas_originales
    ]
    clases = sorted(set(etiquetas))
    clase_objetivo = "Otras áreas de computación"
    predicciones_por_documento = {
        codigo: Counter() for codigo in codigos
    }
    resultados_por_semilla = []

    for semilla in semillas:
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )),
            ("clasificador", LinearSVC(
                C=2.0,
                class_weight="balanced",
                random_state=42,
            )),
        ])
        particion = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = cross_val_predict(
            pipeline,
            textos,
            etiquetas,
            cv=particion,
            method="predict",
        )
        for codigo, prediccion in zip(codigos, predicciones):
            predicciones_por_documento[codigo][prediccion] += 1
        metricas = _metricas_predicciones(etiquetas, predicciones, clases)
        resultados_por_semilla.append({
            "semilla": semilla,
            "metricas": metricas,
            "confusiones_otras_areas": {
                prediccion: sum(
                    1
                    for real, predicha in zip(etiquetas, predicciones)
                    if real == clase_objetivo and predicha == prediccion
                )
                for prediccion in clases
            },
        })

    documentos_otras = []
    for codigo, categoria_original, etiqueta in zip(
        codigos, etiquetas_originales, etiquetas
    ):
        if etiqueta != clase_objetivo:
            continue
        conteo_predicciones = predicciones_por_documento[codigo]
        aciertos = conteo_predicciones.get(clase_objetivo, 0)
        documentos_otras.append({
            "codigo_documento": codigo,
            "categoria_original": categoria_original,
            "predicciones_por_clase": dict(sorted(conteo_predicciones.items())),
            "aciertos_sobre_semillas": aciertos,
            "tasa_acierto": aciertos / len(semillas),
            "prediccion_dominante": conteo_predicciones.most_common(1)[0][0],
        })
    documentos_otras.sort(
        key=lambda documento: (
            documento["tasa_acierto"],
            documento["codigo_documento"],
        )
    )

    confusiones = Counter()
    for resultado in resultados_por_semilla:
        for prediccion, cantidad in resultado["confusiones_otras_areas"].items():
            if prediccion != clase_objetivo:
                confusiones[prediccion] += cantidad

    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf_palabras_unigramas",
            "modelo": "svm_lineal_c_2.0",
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "objetivo": clase_objetivo,
            "unidad_de_analisis": "documento_y_categoria_original",
        },
        "documentos_evaluados": len(etiquetas),
        "documentos_en_otras_areas": len(documentos_otras),
        "distribucion_categorias_originales_en_otras": dict(
            sorted(Counter(
                documento["categoria_original"]
                for documento in documentos_otras
            ).items())
        ),
        "confusiones_otras_areas_acumuladas": dict(
            sorted(confusiones.items(), key=lambda item: item[1], reverse=True)
        ),
        "documentos_otras_areas": documentos_otras,
        "resultados_por_semilla": resultados_por_semilla,
    }


MAPA_GRUPO_SECUNDARIO_OTRAS = {
    "Computación teórica y algoritmos": "Algoritmos y datos",
    "Datos y bases de datos": "Algoritmos y datos",
    "Sistemas y redes": "Sistemas y seguridad",
    "Hardware e Internet de las cosas (IoT)": "Sistemas y seguridad",
    "Seguridad y privacidad": "Sistemas y seguridad",
    "Interacción humano-computador (HCI)": "Interacción y gestión",
    "Gestión y aspectos sociales de la computación": "Interacción y gestión",
}


def _normalizar_etiqueta(categoria):
    texto = unicodedata.normalize("NFKD", categoria)
    return "".join(
        caracter for caracter in texto
        if not unicodedata.combining(caracter)
    ).lower().replace("�", "").replace("?", "")


MAPA_TAXONOMIA_SEIS_CATEGORIAS = {
    "Software e ingeniería de software":
        "Software e ingeniería de software",
    "Computación aplicada": "Computación aplicada",
    "Inteligencia artificial": "Inteligencia artificial",
    "Interacción humano-computador (HCI)":
        "Interacción humano-computador (HCI) y tecnologías IoT",
    "Hardware e Internet de las cosas (IoT)":
        "Interacción humano-computador (HCI) y tecnologías IoT",
    "Sistemas y redes": "Sistemas, redes y ciberseguridad",
    "Seguridad y privacidad": "Sistemas, redes y ciberseguridad",
    "Computación teórica y algoritmos":
        "Procesamiento y administración de datos",
    "Datos y bases de datos": "Procesamiento y administración de datos",
}


def _mapear_categoria_seis_categorias(categoria):
    etiqueta_normalizada = _normalizar_etiqueta(categoria)
    for categoria_origen, categoria_destino in (
        MAPA_TAXONOMIA_SEIS_CATEGORIAS.items()
    ):
        if _normalizar_etiqueta(categoria_origen) == etiqueta_normalizada:
            return categoria_destino
    raise ValueError(
        "La categoría original no tiene correspondencia en la taxonomía "
        f"de seis categorías: {categoria}"
    )


def _mapear_grupo_secundario_otra_area(categoria):
    if categoria in MAPA_GRUPO_SECUNDARIO_OTRAS:
        return MAPA_GRUPO_SECUNDARIO_OTRAS[categoria]
    categoria_normalizada = _normalizar_etiqueta(categoria)
    for categoria_mapeada, grupo in MAPA_GRUPO_SECUNDARIO_OTRAS.items():
        if _normalizar_etiqueta(categoria_mapeada) == categoria_normalizada:
            return grupo
    raise ValueError(
        "La categoría original no tiene grupo secundario: "
        + categoria
    )


def ejecutar_experimento_clasificacion_secundaria_otras(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa una etiqueta secundaria solo para documentos de Otras áreas."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos_otras = [
        codigo for codigo in textos_por_codigo
        if codigo in categorias
        and _mapear_categoria_operativa(categorias[codigo])
        == "Otras áreas de computación"
    ]
    textos_otras = [textos_por_codigo[codigo] for codigo in codigos_otras]
    categorias_originales = [
        categorias[codigo] for codigo in codigos_otras
    ]
    etiquetas_secundarias = [
        _mapear_grupo_secundario_otra_area(categoria)
        for categoria in categorias_originales
    ]
    clases_secundarias = sorted(set(etiquetas_secundarias))
    cantidad_minima = min(Counter(etiquetas_secundarias).values())
    n_splits = min(3, cantidad_minima)
    if n_splits < 2:
        raise ValueError(
            "La clasificación secundaria necesita al menos dos documentos "
            "por grupo"
        )

    resultados_por_semilla = []
    predicciones_por_documento = {
        codigo: Counter() for codigo in codigos_otras
    }
    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            analyzer="word",
            ngram_range=(1, 1),
            sublinear_tf=True,
        )),
        ("clasificador", LinearSVC(
            C=2.0,
            class_weight="balanced",
            random_state=42,
        )),
    ])
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = cross_val_predict(
            pipeline,
            textos_otras,
            etiquetas_secundarias,
            cv=particion,
            method="predict",
        )
        for codigo, prediccion in zip(codigos_otras, predicciones):
            predicciones_por_documento[codigo][prediccion] += 1
        resultados_por_semilla.append({
            "semilla": semilla,
            "metricas": _metricas_predicciones(
                etiquetas_secundarias,
                predicciones,
                clases_secundarias,
            ),
        })

    documentos = []
    for codigo, categoria_original, etiqueta_real in zip(
        codigos_otras,
        categorias_originales,
        etiquetas_secundarias,
    ):
        conteo_predicciones = predicciones_por_documento[codigo]
        documentos.append({
            "codigo_documento": codigo,
            "categoria_original": categoria_original,
            "grupo_secundario_real": etiqueta_real,
            "predicciones_por_grupo": dict(
                sorted(conteo_predicciones.items())
            ),
            "tasa_acierto": (
                conteo_predicciones.get(etiqueta_real, 0)
                / len(semillas)
            ),
            "prediccion_dominante": (
                conteo_predicciones.most_common(1)[0][0]
            ),
        })
    documentos.sort(
        key=lambda documento: (
            documento["tasa_acierto"],
            documento["codigo_documento"],
        )
    )

    return {
        "configuracion": {
            "salida_principal": "categoria_operativa",
            "salida_secundaria": "grupo_semantico_para_otras_areas",
            "representacion": "tfidf_palabras_unigramas",
            "modelo": "svm_lineal_c_2.0",
            "class_weight": "balanced",
            "n_splits": n_splits,
            "semillas": list(semillas),
            "entrenamiento_secundario": "solo_documentos_de_otras_areas",
            "criterio_principal": "macro_f1_secundario",
        },
        "documentos_evaluados_principal": len(textos_por_codigo),
        "documentos_evaluados_secundario": len(codigos_otras),
        "mapeo_grupos_secundarios": MAPA_GRUPO_SECUNDARIO_OTRAS,
        "distribucion_grupos_secundarios": dict(
            sorted(Counter(etiquetas_secundarias).items())
        ),
        "metricas_secundarias_promedio": _promediar_metricas([
            resultado["metricas"]
            for resultado in resultados_por_semilla
        ]),
        "resultados_por_semilla": resultados_por_semilla,
        "documentos": documentos,
    }


def ejecutar_experimento_cascada_categorias_principales(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Compara el modelo plano con una cascada para la salida principal."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [codigo for codigo in textos_por_codigo if codigo in categorias]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    clases = sorted(set(etiquetas))
    clase_otros = "Otras áreas de computación"
    clases_principales = [
        clase for clase in clases if clase != clase_otros
    ]
    resultados = []

    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=semilla,
        )
        predicciones_planas = [None] * len(textos)
        predicciones_cascada = [None] * len(textos)

        for indices_entrenamiento, indices_prueba in particion.split(
            textos, etiquetas
        ):
            textos_entrenamiento = [
                textos[indice] for indice in indices_entrenamiento
            ]
            etiquetas_entrenamiento = [
                etiquetas[indice] for indice in indices_entrenamiento
            ]
            textos_prueba = [textos[indice] for indice in indices_prueba]

            modelo_plano = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("clasificador", LinearSVC(
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                )),
            ])
            modelo_plano.fit(textos_entrenamiento, etiquetas_entrenamiento)
            predicciones = modelo_plano.predict(textos_prueba)
            for indice, prediccion in zip(indices_prueba, predicciones):
                predicciones_planas[indice] = prediccion

            etiquetas_binarias = [
                "otras" if etiqueta == clase_otros else "principales"
                for etiqueta in etiquetas_entrenamiento
            ]
            modelo_primera_etapa = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("clasificador", LinearSVC(
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                )),
            ])
            modelo_primera_etapa.fit(
                textos_entrenamiento,
                etiquetas_binarias,
            )

            indices_principales = [
                posicion for posicion, etiqueta in enumerate(
                    etiquetas_entrenamiento
                )
                if etiqueta != clase_otros
            ]
            modelo_segunda_etapa = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("clasificador", LinearSVC(
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                )),
            ])
            modelo_segunda_etapa.fit(
                [textos_entrenamiento[indice] for indice in indices_principales],
                [
                    etiquetas_entrenamiento[indice]
                    for indice in indices_principales
                ],
            )
            predicciones_primera = modelo_primera_etapa.predict(textos_prueba)
            indices_prueba_principales = [
                indice for indice, prediccion in zip(
                    indices_prueba, predicciones_primera
                )
                if prediccion == "principales"
            ]
            textos_prueba_principales = [
                textos[indice] for indice in indices_prueba_principales
            ]
            predicciones_segunda = modelo_segunda_etapa.predict(
                textos_prueba_principales
            )
            prediccion_por_indice = dict(zip(
                indices_prueba_principales,
                predicciones_segunda,
            ))
            for indice, prediccion in zip(indices_prueba, predicciones_primera):
                predicciones_cascada[indice] = (
                    clase_otros
                    if prediccion == "otras"
                    else prediccion_por_indice[indice]
                )

        resultados.append({
            "semilla": semilla,
            "modelo_plano": _metricas_predicciones(
                etiquetas, predicciones_planas, clases
            ),
            "modelo_cascada": _metricas_predicciones(
                etiquetas, predicciones_cascada, clases
            ),
        })

    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf_palabras_unigramas",
            "modelo_plano": "svm_lineal_c_2.0",
            "modelo_cascada": {
                "primera_etapa": "otras_vs_categorias_principales",
                "segunda_etapa": "tres_categorias_principales",
                "clasificador": "svm_lineal_c_2.0",
            },
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(Counter(etiquetas).items())),
        "metricas_promedio": {
            "modelo_plano": _promediar_metricas([
                resultado["modelo_plano"]
                for resultado in resultados
            ]),
            "modelo_cascada": _promediar_metricas([
                resultado["modelo_cascada"]
                for resultado in resultados
            ]),
        },
        "resultados_por_semilla": resultados,
    }


def ejecutar_experimento_confianza_calibrada(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa confianza calibrada y corrección de predicciones."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [codigo for codigo in textos_por_codigo if codigo in categorias]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    clases = sorted(set(etiquetas))
    umbrales = (0.50, 0.60, 0.70, 0.80)
    resultados_por_semilla = []
    documentos_por_semilla = []

    for semilla in semillas:
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )),
            ("clasificador", CalibratedClassifierCV(
                estimator=LinearSVC(
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                ),
                method="sigmoid",
                cv=3,
            )),
        ])
        particion = StratifiedKFold(
            n_splits=5,
            shuffle=True,
            random_state=semilla,
        )
        probabilidades = cross_val_predict(
            pipeline,
            textos,
            etiquetas,
            cv=particion,
            method="predict_proba",
        )
        predicciones = [
            clases[indice]
            for indice in probabilidades.argmax(axis=1)
        ]
        documentos = []
        for posicion, (codigo, real, prediccion) in enumerate(
            zip(codigos, etiquetas, predicciones)
        ):
            orden = probabilidades[posicion].argsort()[::-1]
            segunda_opcion = (
                clases[orden[1]] if len(orden) > 1 else None
            )
            confianza = float(probabilidades[posicion][orden[0]])
            documentos.append({
                "codigo_documento": codigo,
                "categoria_real": real,
                "prediccion": prediccion,
                "confianza": confianza,
                "segunda_opcion": segunda_opcion,
                "acierto": prediccion == real,
            })

        escenarios = []
        for umbral in umbrales:
            altas = [
                documento for documento in documentos
                if documento["confianza"] >= umbral
            ]
            bajas = [
                documento for documento in documentos
                if documento["confianza"] < umbral
            ]
            escenarios.append({
                "umbral_alta_confianza": umbral,
                "documentos_alta_confianza": len(altas),
                "documentos_baja_confianza": len(bajas),
                "cobertura_alta_confianza": len(altas) / len(documentos),
                "precision_alta_confianza": (
                    sum(documento["acierto"] for documento in altas)
                    / len(altas)
                    if altas else 0.0
                ),
                "tasa_error_baja_confianza": (
                    sum(not documento["acierto"] for documento in bajas)
                    / len(bajas)
                    if bajas else 0.0
                ),
                "aciertos_alta_confianza": sum(
                    documento["acierto"] for documento in altas
                ),
                "errores_baja_confianza": sum(
                    not documento["acierto"] for documento in bajas
                ),
            })
        metricas = _metricas_predicciones(etiquetas, predicciones, clases)
        resultados_por_semilla.append({
            "semilla": semilla,
            "metricas": metricas,
            "escenarios": escenarios,
        })
        documentos_por_semilla.append({
            "semilla": semilla,
            "documentos": documentos,
        })

    escenarios_promedio = []
    for indice, umbral in enumerate(umbrales):
        valores = [
            resultado["escenarios"][indice]
            for resultado in resultados_por_semilla
        ]
        escenarios_promedio.append({
            "umbral_alta_confianza": umbral,
            "documentos_alta_confianza_promedio": sum(
                valor["documentos_alta_confianza"] for valor in valores
            ) / len(valores),
            "documentos_baja_confianza_promedio": sum(
                valor["documentos_baja_confianza"] for valor in valores
            ) / len(valores),
            "cobertura_alta_confianza": sum(
                valor["cobertura_alta_confianza"] for valor in valores
            ) / len(valores),
            "precision_alta_confianza": sum(
                valor["precision_alta_confianza"] for valor in valores
            ) / len(valores),
            "tasa_error_baja_confianza": sum(
                valor["tasa_error_baja_confianza"] for valor in valores
            ) / len(valores),
        })

    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf_palabras_unigramas",
            "modelo": "svm_lineal_c_2.0_calibrado",
            "calibracion": "sigmoide",
            "folds_calibracion_interna": 3,
            "n_splits_externos": 5,
            "semillas": list(semillas),
            "vectorizador_y_calibracion_dentro_de_cada_fold": True,
            "criterio_principal": "precision_alta_confianza",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(Counter(etiquetas).items())),
        "metricas_base_promedio": _promediar_metricas([
            resultado["metricas"]
            for resultado in resultados_por_semilla
        ]),
        "escenarios_promedio": escenarios_promedio,
        "resultados_por_semilla": resultados_por_semilla,
        "predicciones_por_documento": documentos_por_semilla,
    }


def ejecutar_experimento_pesos_cuatro_categorias(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Compara pesos de clase en la taxonomía operativa de cuatro clases."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in textos_por_codigo
        if codigo in categorias
    ]
    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    configuraciones_pesos = {
        "sin_balanceo": None,
        "balanceado": "balanced",
        "personalizado": {
            "Computación aplicada": 1.0,
            "Inteligencia artificial": 1.0,
            "Software e ingeniería de software": 0.8,
            "Otras áreas de computación": 1.5,
        },
    }
    resultados = []

    for nombre_pesos, pesos in configuraciones_pesos.items():
        resultados_semillas = []
        for semilla in semillas:
            pipeline = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("clasificador", LinearSVC(
                    C=2.0,
                    class_weight=pesos,
                    random_state=42,
                )),
            ])
            particion = StratifiedKFold(
                n_splits=5,
                shuffle=True,
                random_state=semilla,
            )
            predicciones = cross_val_predict(
                pipeline,
                textos,
                etiquetas,
                cv=particion,
                method="predict",
            )
            resultados_semillas.append({
                "semilla": semilla,
                "metricas": _metricas_predicciones(
                    etiquetas,
                    predicciones,
                    clases,
                ),
            })
        resultados.append({
            "configuracion_pesos": nombre_pesos,
            "class_weight": pesos,
            "metricas_promedio": _promediar_metricas([
                resultado["metricas"]
                for resultado in resultados_semillas
            ]),
            "resultados_por_semilla": resultados_semillas,
        })

    resultados.sort(
        key=lambda item: item["metricas_promedio"]["macro_f1"],
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf",
            "vectorizador": {
                "analyzer": "word",
                "ngram_range": [1, 1],
                "sublinear_tf": True,
            },
            "modelo": "svm_lineal_c_2.0",
            "clasificador": "LinearSVC",
            "C": 2.0,
            "n_splits": 5,
            "semillas": list(semillas),
            "vectorizador_ajustado_dentro_de_cada_fold": True,
            "cobertura_documentos": "total",
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias_operativas": dict(
            sorted(Counter(etiquetas).items())
        ),
        "resultados": resultados,
    }


def ejecutar_experimento_submuestreo_software(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa submuestreo solo en entrenamiento y conserva toda la prueba."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [codigo for codigo in textos_por_codigo if codigo in categorias]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas = [_mapear_categoria_operativa(categorias[codigo]) for codigo in codigos]
    clases = sorted(set(etiquetas))
    clase_reducida = "Software e ingeniería de software"
    escenarios = {
        "sin_submuestreo": None,
        "software_max_45": 45,
        "software_max_36": 36,
    }
    resultados = []

    for nombre_escenario, limite in escenarios.items():
        resultados_semillas = []
        for semilla in semillas:
            particion = StratifiedKFold(
                n_splits=5, shuffle=True, random_state=semilla
            )
            predicciones = [None] * len(textos)
            for fold, (indices_entrenamiento, indices_prueba) in enumerate(
                particion.split(textos, etiquetas)
            ):
                indices_entrenamiento = list(indices_entrenamiento)
                if limite is not None:
                    indices_software = [
                        indice for indice in indices_entrenamiento
                        if etiquetas[indice] == clase_reducida
                    ]
                    indices_otros = [
                        indice for indice in indices_entrenamiento
                        if etiquetas[indice] != clase_reducida
                    ]
                    if len(indices_software) > limite:
                        import random
                        generador = random.Random(
                            semilla * 100 + fold
                        )
                        indices_software = generador.sample(
                            indices_software, limite
                        )
                    indices_entrenamiento = indices_otros + indices_software

                pipeline = Pipeline([
                    ("tfidf", TfidfVectorizer(
                        analyzer="word",
                        ngram_range=(1, 1),
                        sublinear_tf=True,
                    )),
                    ("clasificador", LinearSVC(
                        C=2.0,
                        class_weight="balanced",
                        random_state=42,
                    )),
                ])
                pipeline.fit(
                    [textos[indice] for indice in indices_entrenamiento],
                    [etiquetas[indice] for indice in indices_entrenamiento],
                )
                predicciones_fold = pipeline.predict(
                    [textos[indice] for indice in indices_prueba]
                )
                for indice, prediccion in zip(indices_prueba, predicciones_fold):
                    predicciones[indice] = prediccion

            resultados_semillas.append({
                "semilla": semilla,
                "metricas": _metricas_predicciones(
                    etiquetas, predicciones, clases
                ),
            })
        resultados.append({
            "escenario": nombre_escenario,
            "limite_software_entrenamiento": limite,
            "metricas_promedio": _promediar_metricas([
                resultado["metricas"]
                for resultado in resultados_semillas
            ]),
            "resultados_por_semilla": resultados_semillas,
        })

    resultados.sort(
        key=lambda item: item["metricas_promedio"]["macro_f1"],
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf",
            "modelo": "svm_lineal_c_2.0",
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "cobertura_prueba": "total",
            "submuestreo_aplicado": "solo_entrenamiento",
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(Counter(etiquetas).items())),
        "resultados": resultados,
    }


def ejecutar_experimento_seleccion_caracteristicas(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Evalúa la selección de términos TF-IDF sin fuga entre folds."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [codigo for codigo in textos_por_codigo if codigo in categorias]
    textos = [textos_por_codigo[codigo] for codigo in codigos]
    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    clases = sorted(set(etiquetas))
    escenarios = {
        "sin_seleccion": "all",
        "top_500": 500,
        "top_1000": 1000,
        "top_2000": 2000,
    }
    resultados = []

    for nombre_escenario, cantidad in escenarios.items():
        resultados_semillas = []
        for semilla in semillas:
            particion = StratifiedKFold(
                n_splits=5, shuffle=True, random_state=semilla
            )
            pipeline = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("seleccion", SelectKBest(chi2, k=cantidad)),
                ("clasificador", LinearSVC(
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                )),
            ])
            predicciones = cross_val_predict(
                pipeline, textos, etiquetas, cv=particion, method="predict"
            )
            resultados_semillas.append({
                "semilla": semilla,
                "metricas": _metricas_predicciones(
                    etiquetas, predicciones, clases
                ),
            })
        resultados.append({
            "escenario": nombre_escenario,
            "caracteristicas_seleccionadas": cantidad,
            "metricas_promedio": _promediar_metricas([
                resultado["metricas"]
                for resultado in resultados_semillas
            ]),
            "resultados_por_semilla": resultados_semillas,
        })

    resultados.sort(
        key=lambda item: item["metricas_promedio"]["macro_f1"],
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf",
            "modelo": "svm_lineal_c_2.0",
            "class_weight": "balanced",
            "selector": "SelectKBest_chi2",
            "n_splits": 5,
            "semillas": list(semillas),
            "ajuste_dentro_de_cada_fold": True,
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(Counter(etiquetas).items())),
        "resultados": resultados,
    }


def _extraer_secciones_experimentales(texto):
    """Extrae secciones académicas y descarta entradas de tabla de contenido."""
    lineas_originales = [linea.strip() for linea in texto.splitlines()]
    lineas = []
    indice = 0
    while indice < len(lineas_originales):
        linea = lineas_originales[indice]
        siguiente = (
            lineas_originales[indice + 1]
            if indice + 1 < len(lineas_originales)
            else ""
        )
        linea_normalizada = re.sub(
            r"[^a-z]",
            "",
            unicodedata.normalize("NFKD", linea)
            .lower()
            .replace("�", "i")
            .replace("ı", "i"),
        )
        siguiente_normalizado = re.sub(
            r"[^a-z]",
            "",
            unicodedata.normalize("NFKD", siguiente)
            .lower()
            .replace("�", "i")
            .replace("ı", "i"),
        )
        es_numero_seccion = bool(
            re.fullmatch(r"(?:\d+\.|\d+(?:\.\d+)+\.?)", linea)
        )
        es_fragmento_especifico = (
            linea_normalizada.startswith("objetivosespec")
            and siguiente_normalizado in {"cos", "ficos"}
        )
        es_numero_objetivo = bool(
            re.fullmatch(r"\d+(?:\.\d+)+", linea)
            and re.match(r"^objetivo(?:s)?\b", siguiente, re.IGNORECASE)
        )
        if (
            es_numero_seccion
            and siguiente
            and len(siguiente) <= 80
            and not re.search(r"(?:\.\s*){3,}", siguiente)
        ):
            lineas.append(f"{linea} {siguiente}")
            indice += 2
        elif es_numero_objetivo:
            lineas.append(f"{linea} {siguiente}")
            indice += 2
        elif es_fragmento_especifico:
            lineas.append(f"{linea}{siguiente}")
            indice += 2
        else:
            lineas.append(linea)
            indice += 1
    secciones = {
        "resumen": "",
        "objetivo_general": "",
        "objetivos_especificos": "",
    }

    def normalizar_encabezado(linea):
        normalizado = unicodedata.normalize("NFKD", linea)
        normalizado = "".join(
            caracter for caracter in normalizado
            if not unicodedata.combining(caracter)
        )
        return re.sub(
            r"\s+",
            " ",
            normalizado.lower()
            .replace("�", "i")
            .replace("ı", "i")
            .replace("?", "i")
            .replace("´", ""),
        ).strip()

    def es_entrada_indice(linea):
        return bool(
            re.search(r"(?:\.\s*){3,}", linea)
            or re.search(r"\s+\d+\s*$", linea)
        )

    def encabezado_numerado(linea):
        coincidencia = re.match(
            r"^\s*(\d+(?:\.\d+)*)(?:[.)])?\s+(.+?)\s*$",
            linea,
        )
        if coincidencia is None or es_entrada_indice(linea):
            return None
        return coincidencia.group(1), coincidencia.group(2).strip()

    def profundidad_seccion(linea):
        encabezado = encabezado_numerado(linea)
        return len(encabezado[0].split(".")) if encabezado else None

    objetivos = []
    for indice, linea in enumerate(lineas):
        if not linea or es_entrada_indice(linea):
            continue
        encabezado = encabezado_numerado(linea)
        if encabezado is None:
            continue
        normalizado = normalizar_encabezado(linea)
        sin_numeracion = re.sub(
            r"^\s*\d+(?:\.\d+)*[\s.)-]+",
            "",
            normalizado,
        ).strip(" .:-")
        compacto = re.sub(r"[^a-z]", "", sin_numeracion)
        if (
            (
                compacto.startswith(
                    ("objetivogeneral", "objetivosgenerales")
                )
                or "objetivosobjetivogeneral" in compacto
            )
            and len(compacto) <= 40
        ):
            objetivos.append((indice, "objetivo_general"))
        elif compacto.startswith(
            ("objetivosespec",)
        ) and (
            len(compacto) <= 25
            or "resultadosesperados" in compacto
        ) and not (
            compacto == "objetivosespecifico"
        ):
            objetivos.append((indice, "objetivos_especificos"))
        elif compacto == "general":
            objetivos.append((indice, "objetivo_general"))
        elif compacto in {"especifico", "especificos"}:
            objetivos.append((indice, "objetivos_especificos"))

    resumenes = [
        indice for indice, linea in enumerate(lineas)
        if linea and not es_entrada_indice(linea)
        and re.match(
            r"^\s*(?:\d+(?:\.\d+)*[\s.)-]+)?resumen\b",
            normalizar_encabezado(linea),
        )
    ]

    def contenido_desde(indice, tipo):
        linea = lineas[indice]
        normalizado = normalizar_encabezado(linea)
        normalizado = re.sub(
            r"^\s*\d+(?:\.\d+)*[\s.)-]+",
            "",
            normalizado,
        ).strip()
        if tipo == "resumen":
            coincidencia = re.match(r"^resumen\s*:?\s*(.*)$", normalizado)
        elif tipo == "objetivo_general":
            coincidencia = re.match(
                r"^objetivos?\s+generales?\s*:?\s*(.*)$",
                normalizado,
            )
        else:
            coincidencia = re.match(
                r"^objetivos?\s+especificos\s*:?\s*(.*)$",
                normalizado,
            )
        partes = []
        if coincidencia and coincidencia.group(1).strip():
            contenido_inicial = coincidencia.group(1).strip()
            if tipo == "objetivos_especificos":
                contenido_inicial = re.sub(
                    r"^y\s+resultados\s+esperados\b\s*:?\s*",
                    "",
                    contenido_inicial,
                ).strip()
            if contenido_inicial:
                partes.append(contenido_inicial)

        fin = len(lineas)
        profundidad_inicial = profundidad_seccion(linea)
        for siguiente in range(indice + 1, len(lineas)):
            candidato = normalizar_encabezado(lineas[siguiente])
            es_encabezado_siguiente = (
                encabezado_numerado(lineas[siguiente]) is not None
            )
            es_inicio_tabla = bool(
                re.match(r"^(?:tabla|cuadro)\b", candidato)
            )
            es_relacion_objetivos = bool(
                re.match(
                    r"^(?:\d+(?:\.\d+)*[\s.)-]+)?"
                    r"relacion entre (?:los )?objetivos\b",
                    candidato,
                )
            )
            if siguiente in resumenes or any(
                siguiente == objetivo[0] for objetivo in objetivos
            ):
                if not (
                    tipo == "objetivos_especificos"
                    and profundidad_seccion(lineas[siguiente])
                    and profundidad_inicial
                    and profundidad_seccion(lineas[siguiente])
                    > profundidad_inicial
                ):
                    fin = siguiente
                    break
            if es_encabezado_siguiente and re.match(
                r"^(?:\d+(?:\.\d+)*[\s.)-]+)?"
                r"(?:justificacion|alcance|metodologia|"
                r"marco teorico|marco conceptual|marco referencial|"
                r"resultados|relacion entre (?:los )?objetivos|"
                r"conclusiones|introduccion|antecedentes)\b",
                candidato,
            ):
                fin = siguiente
                break
            if tipo == "objetivos_especificos" and (
                es_inicio_tabla or es_relacion_objetivos
            ):
                fin = siguiente
                break
            profundidad_siguiente = profundidad_seccion(lineas[siguiente])
            if (
                profundidad_siguiente is not None
                and profundidad_inicial is not None
                and profundidad_siguiente <= profundidad_inicial
                and tipo != "objetivos_especificos"
            ):
                fin = siguiente
                break
            if (
                re.fullmatch(r"\d{1,3}", candidato)
                and siguiente + 1 < len(lineas)
                and re.match(
                    r"^\d+\.\d+(?:\.\d+)*\s*$",
                    lineas[siguiente + 1],
                )
            ):
                fin = siguiente
                break
            partes.append(lineas[siguiente])
        return " ".join(partes).strip()

    for indice, tipo in objetivos:
        if not secciones[tipo]:
            secciones[tipo] = contenido_desde(indice, tipo)
    if not secciones["objetivos_especificos"]:
        candidatos_especificos = [
            indice for indice, linea in enumerate(lineas)
            if encabezado_numerado(linea)
            and "objetiv" in normalizar_encabezado(linea)
            and "espec" in normalizar_encabezado(linea)
        ]
        if candidatos_especificos:
            secciones["objetivos_especificos"] = contenido_desde(
                candidatos_especificos[0],
                "objetivos_especificos",
            )
    if not secciones["objetivo_general"] or not secciones["objetivos_especificos"]:
        encabezados_genericos = [
            indice for indice, linea in enumerate(lineas)
            if encabezado_numerado(linea)
            and (
                normalizar_encabezado(
                    encabezado_numerado(linea)[1]
                ).strip(" .:-") == "objetivos"
                or normalizar_encabezado(
                    encabezado_numerado(linea)[1]
                ).strip(" .:-").endswith("objetivos")
            )
        ]
        if encabezados_genericos:
            candidatos_con_especificos = [
                indice for indice in encabezados_genericos
                if any(
                    tipo == "objetivos_especificos"
                    and indice < objetivo_indice <= indice + 30
                    for objetivo_indice, tipo in objetivos
                )
            ]
            indice_generico = (
                candidatos_con_especificos[-1]
                if candidatos_con_especificos
                else encabezados_genericos[-1]
            )
            siguiente_objetivo = [
                indice for indice, _ in objetivos
                if indice > indice_generico
            ]
            fin_general = (
                min(siguiente_objetivo)
                if siguiente_objetivo
                else len(lineas)
            )
            if fin_general == len(lineas):
                for siguiente in range(indice_generico + 1, len(lineas)):
                    candidato = normalizar_encabezado(lineas[siguiente])
                    if profundidad_seccion(lineas[siguiente]) is not None or re.match(
                        r"^(?:\d+[\s.)-]+)?(?:justificacion|alcance|"
                        r"metodologia|resultados|conclusiones)\b",
                        candidato,
                    ):
                        fin_general = siguiente
                        break
            contenido_generico = " ".join(
                linea for linea in lineas[indice_generico + 1:fin_general]
                if linea
            ).strip()
            if not secciones["objetivo_general"] and contenido_generico:
                secciones["objetivo_general"] = contenido_generico
    if resumenes:
        secciones["resumen"] = contenido_desde(resumenes[-1], "resumen")
    for tipo in ("objetivo_general", "objetivos_especificos"):
        secciones[tipo] = _limpiar_extraccion_objetivo(
            secciones[tipo]
        )
    return secciones


def _limpiar_extraccion_objetivo(texto):
    """Descarta índice y capítulos posteriores capturados por el parser."""
    texto = texto.strip()
    if not texto:
        return ""
    inicio = texto[:160]
    cantidad_puntos = inicio.count(".")
    cantidad_letras = sum(caracter.isalpha() for caracter in inicio)
    if cantidad_puntos >= 6 and cantidad_puntos > cantidad_letras / 4:
        return ""
    texto = re.sub(
        r"\s+(?:\d{1,3}\s+)?(?:marco\s+referencial|marco\s+te[oó]rico|"
        r"marco\s+conceptual|glosario|antecedentes|"
        r"relaci[oó]n\s+entre\s+objetivos)\b.*$",
        "",
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r"\s+objetivos?\s+espec\w*"
        r"(?:\s+y(?:\s+resultados\s+esperados)?)?\s*$",
        "",
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r"\s+y\s+resultados\s+esperados\s*$",
        "",
        texto,
        flags=re.IGNORECASE,
    )
    return texto.strip()


def _normalizar_campo_academico(texto):
    """Normaliza el contenido extraído sin eliminar su información léxica."""
    return limpiar_texto(normalizar_texto_latex(texto)).lower()


def _quitar_numeracion_objetivos(texto):
    """Elimina numeración estructural y etiquetas de listas de objetivos."""
    texto = re.sub(
        r"(?<!\w)\d+(?:\.\d+)+\.?\s*",
        " ",
        texto,
    )
    texto = re.sub(
        r"\bobjetivo\s+\d+\b\s*:?\s*",
        " ",
        texto,
        flags=re.IGNORECASE,
    )
    texto = re.sub(
        r"(?<!\w)\d+[.)]\s*",
        " ",
        texto,
    )
    texto = re.sub(r"\s+\d{1,3}\s*$", "", texto)
    return texto.strip()


def _normalizar_objetivo_academico(texto):
    """Normaliza un objetivo después de retirar su numeración estructural."""
    return _normalizar_campo_academico(_quitar_numeracion_objetivos(texto))


def ejecutar_experimento_campos_academicos(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Compara combinaciones de campos académicos sin usar el texto completo."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    documentos = {
        documento["id_documento"]: documento
        for documento in obtener_campos_experimentales()
    }
    codigos = [codigo for codigo in documentos if codigo in categorias]
    campos = {}
    disponibilidad = Counter()
    for codigo in codigos:
        documento = documentos[codigo]
        secciones = _extraer_secciones_experimentales(
            documento["texto_crudo"] or documento["texto_limpio"]
        )
        campos[codigo] = {
            "titulo": _normalizar_campo_academico(documento["titulo"]),
            "resumen": _normalizar_campo_academico(secciones["resumen"]),
            "palabras_clave": _normalizar_campo_academico(
                " ".join(documento["palabras_clave"])
            ),
            "objetivo_general": _normalizar_objetivo_academico(
                secciones["objetivo_general"]
            ),
            "objetivos_especificos": _normalizar_objetivo_academico(
                secciones["objetivos_especificos"]
            ),
        }
        for nombre, valor in campos[codigo].items():
            if valor.strip():
                disponibilidad[nombre] += 1

    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    clases = sorted(set(etiquetas))
    escenarios = {
        "objetivo_general": ("objetivo_general",),
        "objetivos_general_y_especificos": (
            "objetivo_general", "objetivos_especificos",
        ),
        "titulo": ("titulo",),
        "titulo_resumen": ("titulo", "resumen"),
        "titulo_palabras_clave": ("titulo", "palabras_clave"),
        "titulo_resumen_palabras_clave": (
            "titulo", "resumen", "palabras_clave"
        ),
        "titulo_resumen_palabras_clave_objetivo_general": (
            "titulo", "resumen", "palabras_clave", "objetivo_general"
        ),
        "titulo_resumen_palabras_clave_objetivos": (
            "titulo", "resumen", "palabras_clave",
            "objetivo_general", "objetivos_especificos",
        ),
    }
    resultados = []

    for nombre_escenario, nombres_campos in escenarios.items():
        textos = [
            " ".join(
                campos[codigo][nombre]
                for nombre in nombres_campos
                if campos[codigo][nombre].strip()
            )
            for codigo in codigos
        ]
        resultados_semillas = []
        for semilla in semillas:
            particion = StratifiedKFold(
                n_splits=5, shuffle=True, random_state=semilla
            )
            pipeline = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("clasificador", LinearSVC(
                    C=2.0,
                    class_weight="balanced",
                    random_state=42,
                )),
            ])
            predicciones = cross_val_predict(
                pipeline, textos, etiquetas, cv=particion, method="predict"
            )
            resultados_semillas.append({
                "semilla": semilla,
                "metricas": _metricas_predicciones(
                    etiquetas, predicciones, clases
                ),
            })
        resultados.append({
            "escenario": nombre_escenario,
            "campos_utilizados": list(nombres_campos),
            "metricas_promedio": _promediar_metricas([
                resultado["metricas"]
                for resultado in resultados_semillas
            ]),
            "resultados_por_semilla": resultados_semillas,
        })

    resultados.sort(
        key=lambda item: item["metricas_promedio"]["macro_f1"],
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "representacion": "tfidf",
            "modelo": "svm_lineal_c_2.0",
            "class_weight": "balanced",
            "n_splits": 5,
            "semillas": list(semillas),
            "texto_completo_excluido": True,
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(Counter(etiquetas).items())),
        "disponibilidad_campos": dict(sorted(disponibilidad.items())),
        "resultados": resultados,
    }


def _modelos_supervisados_ajustados():
    """Modelos iniciales con los ajustes seleccionados en fases previas."""
    return {
        "dummy_frecuencia": DummyClassifier(
            strategy="most_frequent", random_state=42
        ),
        "multinomial_nb": MultinomialNB(),
        "complement_nb": ComplementNB(),
        "regresion_logistica_c_2.0": LogisticRegression(
            C=2.0, class_weight="balanced", max_iter=3000, random_state=42
        ),
        "svm_lineal_c_2.0": LinearSVC(
            C=2.0, class_weight="balanced", random_state=42
        ),
        "sgd_hinge": SGDClassifier(
            loss="hinge", class_weight="balanced", max_iter=2000,
            random_state=42, tol=1e-3
        ),
        "sgd_log_loss": SGDClassifier(
            loss="log_loss", class_weight="balanced", max_iter=2000,
            random_state=42, tol=1e-3
        ),
    }


def ejecutar_experimento_comparacion_modelos(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Compara modelos ajustados sobre texto completo y campos académicos."""
    categorias = _cargar_etiquetas(ruta_etiquetas, "categoria_tematica")
    documentos = {
        documento["id_documento"]: documento
        for documento in obtener_campos_experimentales()
    }
    textos_completos = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [codigo for codigo in documentos if codigo in categorias]
    etiquetas = [
        _mapear_categoria_operativa(categorias[codigo])
        for codigo in codigos
    ]
    clases = sorted(set(etiquetas))
    textos_academicos = []
    for codigo in codigos:
        documento = documentos[codigo]
        secciones = _extraer_secciones_experimentales(
            documento["texto_crudo"] or documento["texto_limpio"]
        )
        textos_academicos.append(" ".join((
            _normalizar_campo_academico(documento["titulo"]),
            _normalizar_campo_academico(
                " ".join(documento["palabras_clave"])
            ),
            _normalizar_campo_academico(secciones["resumen"]),
            _normalizar_objetivo_academico(secciones["objetivo_general"]),
            _normalizar_objetivo_academico(
                secciones["objetivos_especificos"]
            ),
        )))

    entradas = {
        "modelo_principal_texto_completo": [
            textos_completos[codigo] for codigo in codigos
        ],
        "modelo_alternativo_campos_academicos": textos_academicos,
    }
    resultados = []
    for nombre_entrada, textos in entradas.items():
        for nombre_modelo, modelo in _modelos_supervisados_ajustados().items():
            pipeline = Pipeline([
                ("tfidf", TfidfVectorizer(
                    analyzer="word",
                    ngram_range=(1, 1),
                    sublinear_tf=True,
                )),
                ("clasificador", modelo),
            ])
            metricas = _evaluar_repetido_pipeline(
                pipeline, textos, etiquetas, clases, 5, semillas
            )
            resultados.append({
                "entrada": nombre_entrada,
                "modelo": nombre_modelo,
                "documentos_evaluados": len(etiquetas),
                "clases_evaluadas": len(clases),
                "metricas": metricas,
            })

    resultados.sort(
        key=lambda resultado: (
            resultado["metricas"]["promedio"]["macro_f1"],
            resultado["metricas"]["promedio"]["balanced_accuracy"],
        ),
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "categoria_operativa",
            "entradas": [
                "texto_completo",
                "titulo_resumen_palabras_clave_objetivos",
            ],
            "representacion": "tfidf_palabras_unigramas",
            "n_splits": 5,
            "semillas": list(semillas),
            "class_weight": "balanced_en_modelos_compatibles",
            "ajustes": {
                "regresion_logistica": "C=2.0",
                "svm_lineal": "C=2.0",
            },
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(Counter(etiquetas).items())),
        "resultados": resultados,
    }


def ejecutar_experimento_seis_categorias_texto_vs_campos(
    ruta_etiquetas=RUTA_ETIQUETAS_SEIS_CATEGORIAS,
    semillas=(42, 123, 2024),
):
    """Compara texto limpio y campos académicos con seis categorías."""
    categorias_originales = _cargar_etiquetas(
        ruta_etiquetas,
        "categoria_principal_real",
    )
    categorias = {
        codigo: _mapear_categoria_seis_categorias(categoria)
        for codigo, categoria in categorias_originales.items()
    }
    documentos = {
        documento["id_documento"]: documento
        for documento in obtener_campos_experimentales()
    }
    textos_completos = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in categorias
        if codigo in documentos and codigo in textos_completos
    ]
    faltantes = sorted(set(categorias) - set(codigos))
    if faltantes:
        raise ValueError(
            "Faltan textos o campos experimentales para "
            f"{len(faltantes)} documentos: {', '.join(faltantes[:10])}"
        )

    etiquetas = [categorias[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    conteo_clases = Counter(etiquetas)
    if len(clases) < 2:
        raise ValueError(
            "La taxonomía agrupada necesita al menos dos categorías"
        )
    if min(conteo_clases.values()) < 5:
        raise ValueError(
            "Cada categoría necesita al menos cinco documentos para "
            "la validación cruzada estratificada de cinco folds"
        )

    textos_academicos = []
    disponibilidad_campos = Counter()
    for codigo in codigos:
        documento = documentos[codigo]
        secciones = _extraer_secciones_experimentales(
            documento["texto_crudo"] or documento["texto_limpio"]
        )
        campos = {
            "titulo": _normalizar_campo_academico(documento["titulo"]),
            "resumen": _normalizar_campo_academico(secciones["resumen"]),
            "palabras_clave": _normalizar_campo_academico(
                " ".join(documento["palabras_clave"])
            ),
            "objetivo_general": _normalizar_objetivo_academico(
                secciones["objetivo_general"]
            ),
            "objetivos_especificos": _normalizar_objetivo_academico(
                secciones["objetivos_especificos"]
            ),
        }
        disponibilidad_campos.update(
            nombre for nombre, valor in campos.items() if valor.strip()
        )
        textos_academicos.append(" ".join(campos.values()))

    entradas = {
        "texto_completo_limpio": [
            textos_completos[codigo] for codigo in codigos
        ],
        "cinco_campos_academicos": textos_academicos,
    }
    resultados = []
    for nombre_entrada, textos in entradas.items():
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )),
            ("clasificador", LinearSVC(
                C=2.0,
                class_weight="balanced",
                random_state=42,
            )),
        ])
        resultados.append({
            "entrada": nombre_entrada,
            "campos_utilizados": (
                ["texto_limpio"]
                if nombre_entrada == "texto_completo_limpio"
                else [
                    "titulo",
                    "resumen",
                    "palabras_clave",
                    "objetivo_general",
                    "objetivos_especificos",
                ]
            ),
            "documentos_evaluados": len(etiquetas),
            "metricas": _evaluar_repetido_pipeline(
                pipeline,
                textos,
                etiquetas,
                clases,
                5,
                semillas,
            ),
        })

    return {
        "configuracion": {
            "salida": "taxonomia_personalizada_seis_categorias",
            "mapeo_categorias": dict(
                sorted(MAPA_TAXONOMIA_SEIS_CATEGORIAS.items())
            ),
            "representacion": "tfidf_palabras_unigramas",
            "modelo": "LinearSVC(C=2.0, class_weight=balanced)",
            "n_splits": 5,
            "semillas": list(semillas),
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(conteo_clases.items())),
        "disponibilidad_campos_academicos": dict(
            sorted(disponibilidad_campos.items())
        ),
        "resultados": resultados,
    }


def _remuestrear_indices_entrenamiento(etiquetas, estrategia, semilla):
    """Remuestrea índices solo del fold de entrenamiento."""
    indices_por_clase = {}
    for indice, etiqueta in enumerate(etiquetas):
        indices_por_clase.setdefault(etiqueta, []).append(indice)
    if estrategia == "sin_remuestreo":
        return list(range(len(etiquetas)))
    if estrategia == "oversampling_aleatorio":
        objetivo = max(map(len, indices_por_clase.values()))
    elif estrategia == "subsampling_aleatorio":
        objetivo = min(map(len, indices_por_clase.values()))
    else:
        raise ValueError(f"Estrategia de remuestreo desconocida: {estrategia}")

    generador = random.Random(semilla)
    indices_remuestreados = []
    for indices in indices_por_clase.values():
        if len(indices) > objetivo:
            indices_remuestreados.extend(
                generador.sample(indices, objetivo)
            )
        else:
            indices_remuestreados.extend(indices)
            indices_remuestreados.extend(
                generador.choices(
                    indices,
                    k=objetivo - len(indices),
                )
            )
    generador.shuffle(indices_remuestreados)
    return indices_remuestreados


def _promediar_metricas_por_categoria(resultados_semilla):
    """Promedia precision, recall y F1 por categoría entre semillas."""
    metricas_por_categoria = {}
    clases = resultados_semilla[0]["metricas"]["metricas_por_clase"]
    for categoria in clases:
        metricas_categoria = {}
        for metrica in ("precision", "recall", "f1"):
            valores = [
                resultado["metricas"]["metricas_por_clase"][categoria][
                    metrica
                ]
                for resultado in resultados_semilla
            ]
            metricas_categoria[metrica] = sum(valores) / len(valores)
        metricas_categoria["soporte"] = clases[categoria]["soporte"]
        metricas_por_categoria[categoria] = metricas_categoria
    return metricas_por_categoria


def _evaluar_remuestreo_textos(
    textos,
    etiquetas,
    clases,
    estrategia,
    semillas,
    n_splits=5,
):
    """Evalúa resampling dentro de cada fold, antes de ajustar el SVM."""
    resultados_semilla = []
    conteos_entrenamiento = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = [None] * len(etiquetas)
        for numero_fold, (indices_train, indices_test) in enumerate(
            particion.split(textos, etiquetas)
        ):
            textos_train = [textos[indice] for indice in indices_train]
            etiquetas_train = [
                etiquetas[indice] for indice in indices_train
            ]
            vectorizador = TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )
            matriz_train = vectorizador.fit_transform(textos_train)
            matriz_test = vectorizador.transform(
                [textos[indice] for indice in indices_test]
            )
            indices_remuestreados = _remuestrear_indices_entrenamiento(
                etiquetas_train,
                estrategia,
                semilla * 100 + numero_fold,
            )
            matriz_ajuste = matriz_train[indices_remuestreados]
            etiquetas_ajuste = [
                etiquetas_train[indice]
                for indice in indices_remuestreados
            ]
            clasificador = LinearSVC(
                C=2.0,
                class_weight=(
                    "balanced"
                    if estrategia == "sin_remuestreo"
                    else None
                ),
                random_state=42,
            )
            clasificador.fit(matriz_ajuste, etiquetas_ajuste)
            predicciones_fold = clasificador.predict(matriz_test)
            for indice, prediccion in zip(indices_test, predicciones_fold):
                predicciones[indice] = prediccion
            conteos_entrenamiento.append({
                "semilla": semilla,
                "fold": numero_fold + 1,
                "documentos_originales": len(indices_train),
                "documentos_tras_remuestreo": len(indices_remuestreados),
                "distribucion_tras_remuestreo": dict(
                    sorted(Counter(etiquetas_ajuste).items())
                ),
            })
        if any(prediccion is None for prediccion in predicciones):
            raise RuntimeError(
                "La validación cruzada no generó predicciones para todos "
                "los documentos"
            )
        resultados_semilla.append({
            "semilla": semilla,
            "metricas": _metricas_predicciones(
                etiquetas,
                predicciones,
                clases,
            ),
        })
    return {
        "promedio": _promediar_metricas([
            {
                metrica: resultado["metricas"][metrica]
                for metrica in (
                    "accuracy",
                    "balanced_accuracy",
                    "macro_f1",
                    "weighted_f1",
                )
            }
            for resultado in resultados_semilla
        ]),
        "promedio_metricas_por_categoria":
            _promediar_metricas_por_categoria(resultados_semilla),
        "por_semilla": resultados_semilla,
        "distribuciones_entrenamiento": conteos_entrenamiento,
    }


def ejecutar_experimento_remuestreo_seis_categorias(
    ruta_etiquetas=RUTA_ETIQUETAS_SEIS_CATEGORIAS,
    semillas=(42, 123, 2024),
):
    """Compara texto y campos con baseline, oversampling y subsampling."""
    categorias_originales = _cargar_etiquetas(
        ruta_etiquetas,
        "categoria_principal_real",
    )
    categorias = {
        codigo: _mapear_categoria_seis_categorias(categoria)
        for codigo, categoria in categorias_originales.items()
    }
    documentos = {
        documento["id_documento"]: documento
        for documento in obtener_campos_experimentales()
    }
    textos_completos = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in categorias
        if codigo in documentos and codigo in textos_completos
    ]
    faltantes = sorted(set(categorias) - set(codigos))
    if faltantes:
        raise ValueError(
            "Faltan textos o campos experimentales para "
            f"{len(faltantes)} documentos: {', '.join(faltantes[:10])}"
        )

    etiquetas = [categorias[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    conteo_clases = Counter(etiquetas)
    if min(conteo_clases.values()) < 5:
        raise ValueError(
            "Cada categoría necesita al menos cinco documentos para "
            "la validación cruzada estratificada de cinco folds"
        )

    textos_academicos = []
    disponibilidad_campos = Counter()
    for codigo in codigos:
        documento = documentos[codigo]
        secciones = _extraer_secciones_experimentales(
            documento["texto_crudo"] or documento["texto_limpio"]
        )
        campos = {
            "titulo": _normalizar_campo_academico(documento["titulo"]),
            "resumen": _normalizar_campo_academico(secciones["resumen"]),
            "palabras_clave": _normalizar_campo_academico(
                " ".join(documento["palabras_clave"])
            ),
            "objetivo_general": _normalizar_objetivo_academico(
                secciones["objetivo_general"]
            ),
            "objetivos_especificos": _normalizar_objetivo_academico(
                secciones["objetivos_especificos"]
            ),
        }
        disponibilidad_campos.update(
            nombre for nombre, valor in campos.items() if valor.strip()
        )
        textos_academicos.append(" ".join(campos.values()))

    entradas = {
        "texto_completo_limpio": [
            textos_completos[codigo] for codigo in codigos
        ],
        "cinco_campos_academicos": textos_academicos,
    }
    estrategias = (
        "sin_remuestreo",
        "oversampling_aleatorio",
        "subsampling_aleatorio",
    )
    resultados = []
    for nombre_entrada, textos in entradas.items():
        for estrategia in estrategias:
            inicio_evaluacion = time.perf_counter()
            metricas = _evaluar_remuestreo_textos(
                textos,
                etiquetas,
                clases,
                estrategia,
                semillas,
            )
            tiempo_ejecucion = time.perf_counter() - inicio_evaluacion
            resultados.append({
                "entrada": nombre_entrada,
                "estrategia": estrategia,
                "modelo": "LinearSVC(C=2.0)",
                "class_weight": (
                    "balanced" if estrategia == "sin_remuestreo" else None
                ),
                "documentos_evaluados": len(etiquetas),
                "tiempo_ejecucion_segundos": tiempo_ejecucion,
                "metricas": metricas,
            })
    resultados.sort(
        key=lambda item: (
            item["metricas"]["promedio"]["macro_f1"],
            item["metricas"]["promedio"]["balanced_accuracy"],
        ),
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "taxonomia_personalizada_seis_categorias",
            "mapeo_categorias": dict(
                sorted(MAPA_TAXONOMIA_SEIS_CATEGORIAS.items())
            ),
            "representacion": "tfidf_palabras_unigramas",
            "validacion": "remuestreo solo en train dentro de cada fold",
            "n_splits": 5,
            "semillas": list(semillas),
            "estrategias": list(estrategias),
            "oversampling": "duplicación aleatoria hasta la clase mayoritaria",
            "subsampling": "reducción aleatoria hasta la clase minoritaria",
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(conteo_clases.items())),
        "disponibilidad_campos_academicos": dict(
            sorted(disponibilidad_campos.items())
        ),
        "resultados": resultados,
    }


def _crear_sampler_imblearn(estrategia, etiquetas, semilla):
    if estrategia == "random_over_sampler":
        return RandomOverSampler(random_state=semilla), {}
    if estrategia == "random_under_sampler":
        return RandomUnderSampler(random_state=semilla), {}
    if estrategia == "smote":
        conteo_minimo = min(Counter(etiquetas).values())
        if conteo_minimo < 2:
            raise ValueError(
                "SMOTE necesita al menos dos ejemplos de cada categoría "
                "en el fold de entrenamiento"
            )
        k_neighbors = min(5, conteo_minimo - 1)
        return (
            SMOTE(
                random_state=semilla,
                k_neighbors=k_neighbors,
            ),
            {"k_neighbors": k_neighbors},
        )
    raise ValueError(f"Estrategia imblearn desconocida: {estrategia}")


def _evaluar_sampler_imblearn_textos(
    textos,
    etiquetas,
    clases,
    estrategia,
    semillas,
    n_splits=5,
):
    """Evalúa un sampler imblearn dentro de cada fold de entrenamiento."""
    resultados_semilla = []
    conteos_entrenamiento = []
    for semilla in semillas:
        particion = StratifiedKFold(
            n_splits=n_splits,
            shuffle=True,
            random_state=semilla,
        )
        predicciones = [None] * len(etiquetas)
        for numero_fold, (indices_train, indices_test) in enumerate(
            particion.split(textos, etiquetas)
        ):
            textos_train = [textos[indice] for indice in indices_train]
            etiquetas_train = [
                etiquetas[indice] for indice in indices_train
            ]
            vectorizador = TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
            )
            matriz_train = vectorizador.fit_transform(textos_train)
            matriz_test = vectorizador.transform(
                [textos[indice] for indice in indices_test]
            )
            semilla_fold = semilla * 100 + numero_fold
            if estrategia == "referencia_balanced":
                matriz_ajuste = matriz_train
                etiquetas_ajuste = etiquetas_train
                parametros_sampler = {}
            else:
                sampler, parametros_sampler = _crear_sampler_imblearn(
                    estrategia,
                    etiquetas_train,
                    semilla_fold,
                )
                matriz_ajuste, etiquetas_ajuste = sampler.fit_resample(
                    matriz_train,
                    etiquetas_train,
                )
            clasificador = LinearSVC(
                C=2.0,
                class_weight=(
                    "balanced"
                    if estrategia == "referencia_balanced"
                    else None
                ),
                random_state=42,
            )
            clasificador.fit(matriz_ajuste, etiquetas_ajuste)
            predicciones_fold = clasificador.predict(matriz_test)
            for indice, prediccion in zip(indices_test, predicciones_fold):
                predicciones[indice] = prediccion
            registro_fold = {
                "semilla": semilla,
                "fold": numero_fold + 1,
                "documentos_originales": len(indices_train),
                "documentos_tras_remuestreo": len(etiquetas_ajuste),
                "distribucion_tras_remuestreo": dict(
                    sorted(Counter(etiquetas_ajuste).items())
                ),
            }
            if parametros_sampler:
                registro_fold["parametros_sampler"] = parametros_sampler
            conteos_entrenamiento.append(registro_fold)
        if any(prediccion is None for prediccion in predicciones):
            raise RuntimeError(
                "La validación cruzada no generó predicciones para todos "
                "los documentos"
            )
        resultados_semilla.append({
            "semilla": semilla,
            "metricas": _metricas_predicciones(
                etiquetas,
                predicciones,
                clases,
            ),
        })
    return {
        "promedio": _promediar_metricas([
            {
                metrica: resultado["metricas"][metrica]
                for metrica in (
                    "accuracy",
                    "balanced_accuracy",
                    "macro_f1",
                    "weighted_f1",
                )
            }
            for resultado in resultados_semilla
        ]),
        "promedio_metricas_por_categoria":
            _promediar_metricas_por_categoria(resultados_semilla),
        "por_semilla": resultados_semilla,
        "distribuciones_entrenamiento": conteos_entrenamiento,
    }


def ejecutar_experimento_samplers_imblearn_seis_categorias(
    ruta_etiquetas=RUTA_ETIQUETAS_SEIS_CATEGORIAS,
    semillas=(42, 123, 2024),
):
    """Compara samplers de imbalanced-learn con seis categorías agrupadas."""
    categorias_originales = _cargar_etiquetas(
        ruta_etiquetas,
        "categoria_principal_real",
    )
    categorias = {
        codigo: _mapear_categoria_seis_categorias(categoria)
        for codigo, categoria in categorias_originales.items()
    }
    documentos = {
        documento["id_documento"]: documento
        for documento in obtener_campos_experimentales()
    }
    textos_completos = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in categorias
        if codigo in documentos and codigo in textos_completos
    ]
    faltantes = sorted(set(categorias) - set(codigos))
    if faltantes:
        raise ValueError(
            "Faltan textos o campos experimentales para "
            f"{len(faltantes)} documentos: {', '.join(faltantes[:10])}"
        )

    etiquetas = [categorias[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    conteo_clases = Counter(etiquetas)
    if min(conteo_clases.values()) < 5:
        raise ValueError(
            "Cada categoría necesita al menos cinco documentos para "
            "la validación cruzada estratificada de cinco folds"
        )

    textos_academicos = []
    disponibilidad_campos = Counter()
    for codigo in codigos:
        documento = documentos[codigo]
        secciones = _extraer_secciones_experimentales(
            documento["texto_crudo"] or documento["texto_limpio"]
        )
        campos = {
            "titulo": _normalizar_campo_academico(documento["titulo"]),
            "resumen": _normalizar_campo_academico(secciones["resumen"]),
            "palabras_clave": _normalizar_campo_academico(
                " ".join(documento["palabras_clave"])
            ),
            "objetivo_general": _normalizar_objetivo_academico(
                secciones["objetivo_general"]
            ),
            "objetivos_especificos": _normalizar_objetivo_academico(
                secciones["objetivos_especificos"]
            ),
        }
        disponibilidad_campos.update(
            nombre for nombre, valor in campos.items() if valor.strip()
        )
        textos_academicos.append(" ".join(campos.values()))

    entradas = {
        "texto_completo_limpio": [
            textos_completos[codigo] for codigo in codigos
        ],
        "cinco_campos_academicos": textos_academicos,
    }
    estrategias = (
        "referencia_balanced",
        "random_over_sampler",
        "random_under_sampler",
        "smote",
    )
    resultados = []
    for nombre_entrada, textos in entradas.items():
        for estrategia in estrategias:
            inicio_evaluacion = time.perf_counter()
            metricas = _evaluar_sampler_imblearn_textos(
                textos,
                etiquetas,
                clases,
                estrategia,
                semillas,
            )
            resultados.append({
                "entrada": nombre_entrada,
                "estrategia": estrategia,
                "modelo": "LinearSVC(C=2.0)",
                "class_weight": (
                    "balanced"
                    if estrategia == "referencia_balanced"
                    else None
                ),
                "documentos_evaluados": len(etiquetas),
                "tiempo_ejecucion_segundos": (
                    time.perf_counter() - inicio_evaluacion
                ),
                "metricas": metricas,
            })
    resultados.sort(
        key=lambda item: (
            item["metricas"]["promedio"]["macro_f1"],
            item["metricas"]["promedio"]["balanced_accuracy"],
        ),
        reverse=True,
    )
    return {
        "configuracion": {
            "salida": "taxonomia_personalizada_seis_categorias",
            "mapeo_categorias": dict(
                sorted(MAPA_TAXONOMIA_SEIS_CATEGORIAS.items())
            ),
            "representacion": "tfidf_palabras_unigramas",
            "validacion": "sampler aplicado solo a train dentro de cada fold",
            "n_splits": 5,
            "semillas": list(semillas),
            "estrategias": list(estrategias),
            "samplers": {
                "random_over_sampler": (
                    "duplicación aleatoria de ejemplos existentes"
                ),
                "random_under_sampler": (
                    "selección aleatoria sin reemplazo de la clase mayoritaria"
                ),
                "smote": (
                    "interpolación en el espacio disperso TF-IDF; "
                    "k_neighbors=min(5, mínimo_fold_train-1)"
                ),
            },
            "criterio_principal": "macro_f1",
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(conteo_clases.items())),
        "disponibilidad_campos_academicos": dict(
            sorted(disponibilidad_campos.items())
        ),
        "resultados": resultados,
    }


def ejecutar_plan_experimental(
    ruta_etiquetas=RUTA_ETIQUETAS_POR_DEFECTO,
    semillas=(42, 123, 2024),
):
    """Ejecuta y devuelve las fases iniciales del plan experimental."""
    fases = []

    fases.append(_ejecutar_fase(
        nombre="fase_1_categorias_tematicas",
        contexto=(
            "Evaluación de categorías temáticas con validación repetida. "
            "Se excluyen categorías con menos de tres documentos para que "
            "cada fold tenga representación mínima."
        ),
        ruta_etiquetas=ruta_etiquetas,
        columna_etiqueta="categoria_tematica",
        minimo_ejemplos=3,
        n_splits=3,
        semillas=semillas,
        modelos={
            "svm_lineal": LinearSVC(class_weight="balanced", random_state=42),
            "regresion_logistica": LogisticRegression(
                class_weight="balanced", max_iter=3000, random_state=42
            ),
        },
    ))
    fases.append(_ejecutar_fase(
        nombre="fase_2_subcategorias_representadas",
        contexto=(
            "Evaluación de subcategorías con al menos cinco documentos. "
            "El objetivo es medir el rendimiento en clases con suficiente "
            "representación y no confundir falta de datos con fallo del modelo."
        ),
        ruta_etiquetas=ruta_etiquetas,
        columna_etiqueta="subcategoria_principal_real",
        minimo_ejemplos=5,
        n_splits=5,
        semillas=semillas,
        modelos={
            "svm_lineal": LinearSVC(class_weight="balanced", random_state=42),
            "regresion_logistica": LogisticRegression(
                class_weight="balanced", max_iter=3000, random_state=42
            ),
        },
    ))
    fases.append(_ejecutar_fase(
        nombre="fase_3_ajuste_svm_c",
        contexto=(
            "Ajuste experimental del hiperparámetro C de LinearSVC sobre "
            "TF-IDF para subcategorías con al menos cinco documentos. "
            "La selección prioriza el Macro-F1 promedio."
        ),
        ruta_etiquetas=ruta_etiquetas,
        columna_etiqueta="subcategoria_principal_real",
        minimo_ejemplos=5,
        n_splits=5,
        semillas=semillas,
        modelos={
            f"svm_lineal_c_{valor}": LinearSVC(
                C=valor, class_weight="balanced", random_state=42
            )
            for valor in (0.1, 0.5, 1.0, 2.0, 5.0)
        },
        tecnicas=("tfidf",),
    ))
    return fases


def _ejecutar_fase(
    nombre,
    contexto,
    ruta_etiquetas,
    columna_etiqueta,
    minimo_ejemplos,
    n_splits,
    semillas,
    modelos,
    tecnicas=("bow", "tfidf"),
):
    etiquetas = _cargar_etiquetas(ruta_etiquetas, columna_etiqueta)
    resultados = []
    for tecnica in tecnicas:
        datos = _obtener_datos_representacion(
            tecnica, etiquetas, n_splits, minimo_ejemplos
        )
        for nombre_modelo, modelo in modelos.items():
            evaluacion = _evaluar_repetido(
                modelo,
                datos["matrix"],
                datos["etiquetas"],
                datos["clases"],
                n_splits,
                semillas,
            )
            resultados.append({
                "representacion": tecnica,
                "modelo": nombre_modelo,
                "documentos_evaluados": len(datos["etiquetas"]),
                "clases_evaluadas": len(datos["clases"]),
                "clases_excluidas_por_baja_representacion": (
                    datos["clases_excluidas"]
                ),
                "metricas": evaluacion,
            })
    resultados.sort(
        key=lambda item: item["metricas"]["promedio"]["macro_f1"],
        reverse=True,
    )
    return {
        "nombre": nombre,
        "contexto": contexto,
        "resultado": {
            "configuracion": {
                "columna_etiqueta": columna_etiqueta,
                "minimo_ejemplos": minimo_ejemplos,
                "n_splits": n_splits,
                "semillas": list(semillas),
                "representaciones": list(tecnicas),
                "criterio_principal": "macro_f1_promedio",
            },
            "resultados": resultados,
        },
    }


def guardar_experimento(
    resultado,
    contexto,
    ruta_historial=RUTA_HISTORIAL_POR_DEFECTO,
    nombre=None,
):
    """Agrega un experimento al historial sin reemplazar ejecuciones previas."""
    if not contexto or not contexto.strip():
        raise ValueError("El contexto del experimento no puede estar vacío")

    ruta = Path(ruta_historial)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    historial = {"version": 1, "experimentos": []}
    if ruta.exists():
        with ruta.open("r", encoding="utf-8") as archivo:
            historial = json.load(archivo)
        if not isinstance(historial, dict) or not isinstance(
            historial.get("experimentos"), list
        ):
            raise ValueError(f"El historial no tiene un formato válido: {ruta}")

    experimento = {
        "id": (
            datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            + "-"
            + uuid.uuid4().hex[:8]
        ),
        "fecha_utc": datetime.now(timezone.utc).isoformat(),
        "nombre": nombre or "comparacion_supervisada",
        "contexto": contexto.strip(),
        "resultado": resultado,
    }
    historial["experimentos"].append(experimento)
    ruta_temporal = ruta.with_suffix(ruta.suffix + ".tmp")
    with ruta_temporal.open("w", encoding="utf-8") as archivo:
        json.dump(historial, archivo, ensure_ascii=False, indent=2)
        archivo.write("\n")
    ruta_temporal.replace(ruta)
    return experimento


def obtener_historial_experimentos(ruta_historial=RUTA_HISTORIAL_POR_DEFECTO):
    """Devuelve el historial completo y falla explícitamente si está corrupto."""
    ruta = Path(ruta_historial)
    if not ruta.exists():
        return {"version": 1, "experimentos": []}
    with ruta.open("r", encoding="utf-8") as archivo:
        historial = json.load(archivo)
    if not isinstance(historial, dict) or not isinstance(
        historial.get("experimentos"), list
    ):
        raise ValueError(f"El historial no tiene un formato válido: {ruta}")
    return historial
