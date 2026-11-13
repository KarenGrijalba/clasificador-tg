"""Experimentos de modelos y optimización anidada de hiperparámetros."""

import time
from collections import Counter

import numpy as np
import optuna
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, label_binarize
from sklearn.svm import SVC
from optuna.samplers import TPESampler

from app.database.repositories.texto_repository import obtener_textos_limpios
from app.services.experimentacion_service import (
    MAPA_TAXONOMIA_SEIS_CATEGORIAS,
    RUTA_ETIQUETAS_SEIS_CATEGORIAS,
    _cargar_etiquetas,
    _mapear_categoria_seis_categorias,
)


_MODELOS = (
    "regresion_logistica",
    "knn",
    "svm",
    "random_forest",
    "gradient_boosting",
    "mlp_classifier",
)


def _densificar(matriz):
    return matriz.toarray() if hasattr(matriz, "toarray") else matriz


def _crear_clasificador(
    nombre,
    trial,
    semilla,
    max_batch_size=None,
):
    if nombre == "regresion_logistica":
        return LogisticRegression(
            C=trial.suggest_float("C", 1e-3, 100.0, log=True),
            class_weight=trial.suggest_categorical(
                "class_weight", [None, "balanced"]
            ),
            max_iter=3000,
            random_state=semilla,
        )
    if nombre == "knn":
        return KNeighborsClassifier(
            n_neighbors=trial.suggest_int("n_neighbors", 3, 15),
            weights=trial.suggest_categorical(
                "weights", ["uniform", "distance"]
            ),
            metric=trial.suggest_categorical(
                "metric", ["cosine", "euclidean", "manhattan"]
            ),
            n_jobs=1,
        )
    if nombre == "svm":
        kernel = trial.suggest_categorical("kernel", ["linear", "rbf"])
        parametros = {
            "C": trial.suggest_float("C", 1e-3, 100.0, log=True),
            "kernel": kernel,
            "class_weight": trial.suggest_categorical(
                "class_weight", [None, "balanced"]
            ),
            "decision_function_shape": "ovr",
            "random_state": semilla,
        }
        if kernel == "rbf":
            parametros["gamma"] = trial.suggest_float(
                "gamma", 1e-4, 10.0, log=True
            )
        return SVC(**parametros)
    if nombre == "random_forest":
        profundidad = trial.suggest_categorical(
            "max_depth", [None, 5, 10, 20]
        )
        return RandomForestClassifier(
            n_estimators=trial.suggest_int("n_estimators", 100, 300, step=100),
            max_depth=profundidad,
            min_samples_split=trial.suggest_int("min_samples_split", 2, 10),
            min_samples_leaf=trial.suggest_int("min_samples_leaf", 1, 5),
            max_features=trial.suggest_categorical(
                "max_features", ["sqrt", "log2", None]
            ),
            class_weight=trial.suggest_categorical(
                "class_weight", [None, "balanced"]
            ),
            n_jobs=1,
            random_state=semilla,
        )
    if nombre == "gradient_boosting":
        return GradientBoostingClassifier(
            n_estimators=trial.suggest_int("n_estimators", 50, 200, step=50),
            learning_rate=trial.suggest_float(
                "learning_rate", 0.01, 0.3, log=True
            ),
            max_depth=trial.suggest_int("max_depth", 1, 4),
            min_samples_leaf=trial.suggest_int("min_samples_leaf", 1, 5),
            subsample=trial.suggest_float("subsample", 0.6, 1.0),
            random_state=semilla,
        )
    if nombre == "mlp_classifier":
        arquitectura = trial.suggest_categorical(
            "hidden_layer_sizes", ["32", "64", "64_32"]
        )
        hidden_layer_sizes = {
            "32": (32,),
            "64": (64,),
            "64_32": (64, 32),
        }[arquitectura]
        batch_size = trial.suggest_categorical(
            "batch_size", [16, 32, 64]
        )
        if max_batch_size is not None:
            batch_size = min(batch_size, max_batch_size)
        return MLPClassifier(
            hidden_layer_sizes=hidden_layer_sizes,
            activation=trial.suggest_categorical(
                "activation", ["relu", "tanh"]
            ),
            alpha=trial.suggest_float("alpha", 1e-5, 1e-1, log=True),
            learning_rate_init=trial.suggest_float(
                "learning_rate_init", 1e-4, 1e-1, log=True
            ),
            batch_size=batch_size,
            max_iter=400,
            early_stopping=False,
            random_state=semilla,
        )
    raise ValueError(f"Modelo desconocido: {nombre}")


def _crear_pipeline(nombre, clasificador, max_features):
    pasos = [
        (
            "tfidf",
            TfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 1),
                sublinear_tf=True,
                max_features=max_features,
            ),
        )
    ]
    if nombre == "gradient_boosting":
        pasos.append(
            ("densificar", FunctionTransformer(_densificar, validate=False))
        )
    pasos.append(("clasificador", clasificador))
    return Pipeline(pasos)


def _obtener_matriz_scores(pipeline, textos, clases):
    clasificador = pipeline.named_steps["clasificador"]
    if hasattr(pipeline, "predict_proba"):
        scores = pipeline.predict_proba(textos)
    else:
        scores = pipeline.decision_function(textos)
    if scores.ndim == 1:
        scores = np.column_stack((-scores, scores))

    scores_alineados = np.zeros((len(textos), len(clases)), dtype=float)
    indices_clase = {
        clase: indice for indice, clase in enumerate(clases)
    }
    for indice_modelo, clase in enumerate(clasificador.classes_):
        scores_alineados[:, indices_clase[clase]] = scores[:, indice_modelo]
    return scores_alineados


def _calcular_metricas(etiquetas, predicciones, scores, clases):
    etiquetas_binarias = label_binarize(etiquetas, classes=clases)
    if len(clases) == 2:
        etiquetas_binarias = np.column_stack(
            (1 - etiquetas_binarias[:, 0], etiquetas_binarias[:, 0])
        )
    return {
        "accuracy": float(accuracy_score(etiquetas, predicciones)),
        "precision_macro": float(
            precision_score(
                etiquetas, predicciones, labels=clases,
                average="macro", zero_division=0,
            )
        ),
        "recall_macro": float(
            recall_score(
                etiquetas, predicciones, labels=clases,
                average="macro", zero_division=0,
            )
        ),
        "macro_f1": float(
            f1_score(
                etiquetas, predicciones, labels=clases,
                average="macro", zero_division=0,
            )
        ),
        "pr_auc_macro_ovr": float(
            average_precision_score(
                etiquetas_binarias, scores, average="macro"
            )
        ),
    }


def _resumir_metricas(metricas_por_semilla):
    nombres = (
        "accuracy",
        "precision_macro",
        "recall_macro",
        "macro_f1",
        "pr_auc_macro_ovr",
    )
    resumen = {}
    for nombre in nombres:
        valores = [item[nombre] for item in metricas_por_semilla]
        resumen[nombre] = float(np.mean(valores))
        resumen[f"desviacion_{nombre}"] = float(np.std(valores, ddof=0))
    return resumen


def ejecutar_experimentacion_modelos_optuna(
    ruta_etiquetas=RUTA_ETIQUETAS_SEIS_CATEGORIAS,
    semillas=(42, 123, 2024),
    n_splits_externos=5,
    n_splits_internos=3,
    n_trials=10,
    max_features=3000,
):
    """Compara seis modelos con búsqueda Optuna dentro de CV anidada."""
    if n_trials < 1:
        raise ValueError("n_trials debe ser al menos 1")
    if n_splits_externos < 2 or n_splits_internos < 2:
        raise ValueError("Cada validación cruzada necesita al menos dos folds")
    if max_features < 1:
        raise ValueError("max_features debe ser al menos 1")
    if not semillas:
        raise ValueError("Debe proporcionarse al menos una semilla")

    etiquetas_originales = _cargar_etiquetas(
        ruta_etiquetas,
        "categoria_principal_real",
    )
    etiquetas_por_codigo = {
        codigo: _mapear_categoria_seis_categorias(etiqueta)
        for codigo, etiqueta in etiquetas_originales.items()
    }
    textos_por_codigo = {
        documento["id_documento"]: documento["texto_limpio"]
        for documento in obtener_textos_limpios()
    }
    codigos = [
        codigo for codigo in etiquetas_por_codigo
        if codigo in textos_por_codigo
    ]
    faltantes = sorted(set(etiquetas_por_codigo) - set(codigos))
    if faltantes:
        raise ValueError(
            "Faltan textos limpios para "
            f"{len(faltantes)} documentos: {', '.join(faltantes[:10])}"
        )

    textos = [textos_por_codigo[codigo] or "" for codigo in codigos]
    etiquetas = [etiquetas_por_codigo[codigo] for codigo in codigos]
    clases = sorted(set(etiquetas))
    conteo_clases = Counter(etiquetas)
    if len(clases) < 2:
        raise ValueError("Se necesitan al menos dos categorías")
    if min(conteo_clases.values()) < n_splits_externos:
        raise ValueError(
            "Cada categoría debe tener al menos tantos documentos como "
            "folds externos"
        )

    resultados_modelo = []
    for indice_modelo, nombre_modelo in enumerate(_MODELOS):
        inicio_modelo = time.perf_counter()
        metricas_semillas = []
        busquedas = []
        for semilla in semillas:
            particion_externa = StratifiedKFold(
                n_splits=n_splits_externos,
                shuffle=True,
                random_state=semilla,
            )
            predicciones = [None] * len(etiquetas)
            scores = np.zeros((len(etiquetas), len(clases)), dtype=float)
            for fold, (indices_train, indices_test) in enumerate(
                particion_externa.split(textos, etiquetas),
                start=1,
            ):
                textos_train = [textos[indice] for indice in indices_train]
                etiquetas_train = [
                    etiquetas[indice] for indice in indices_train
                ]
                conteo_train = Counter(etiquetas_train)
                if min(conteo_train.values()) < n_splits_internos:
                    raise ValueError(
                        "Un fold externo no tiene suficientes ejemplos por "
                        "categoría para la validación interna"
                    )

                particion_interna = StratifiedKFold(
                    n_splits=n_splits_internos,
                    shuffle=True,
                    random_state=semilla * 100 + fold,
                )

                def objetivo(trial):
                    clasificador = _crear_clasificador(
                        nombre_modelo,
                        trial,
                        semilla * 100 + fold,
                        max_batch_size=max(
                            1,
                            len(etiquetas_train)
                            * (n_splits_internos - 1)
                            // n_splits_internos,
                        ),
                    )
                    pipeline = _crear_pipeline(
                        nombre_modelo, clasificador, max_features
                    )
                    puntuaciones = cross_val_score(
                        pipeline,
                        textos_train,
                        etiquetas_train,
                        cv=particion_interna,
                        scoring="f1_macro",
                        n_jobs=1,
                        error_score="raise",
                    )
                    return float(np.mean(puntuaciones))

                estudio = optuna.create_study(
                    direction="maximize",
                    sampler=TPESampler(
                        seed=semilla * 10000
                        + fold * 100
                        + indice_modelo
                    ),
                )
                estudio.optimize(
                    objetivo,
                    n_trials=n_trials,
                    n_jobs=1,
                    show_progress_bar=False,
                )
                clasificador_final = _crear_clasificador(
                    nombre_modelo,
                    optuna.trial.FixedTrial(estudio.best_params),
                    semilla * 100 + fold,
                    max_batch_size=len(etiquetas_train),
                )
                pipeline_final = _crear_pipeline(
                    nombre_modelo, clasificador_final, max_features
                )
                pipeline_final.fit(textos_train, etiquetas_train)
                textos_test = [textos[indice] for indice in indices_test]
                predicciones_fold = pipeline_final.predict(textos_test)
                scores_fold = _obtener_matriz_scores(
                    pipeline_final, textos_test, clases
                )
                for posicion, indice in enumerate(indices_test):
                    predicciones[indice] = predicciones_fold[posicion]
                    scores[indice] = scores_fold[posicion]
                busquedas.append({
                    "semilla": semilla,
                    "fold": fold,
                    "macro_f1_validacion_interna": float(
                        estudio.best_value
                    ),
                    "mejores_parametros": estudio.best_params,
                    "trials": n_trials,
                })

            if any(prediccion is None for prediccion in predicciones):
                raise RuntimeError(
                    "La validación externa no generó predicciones para todos "
                    "los documentos"
                )
            metricas_semillas.append({
                "semilla": semilla,
                "metricas": _calcular_metricas(
                    etiquetas, predicciones, scores, clases
                ),
            })

        promedio = _resumir_metricas([
            resultado["metricas"] for resultado in metricas_semillas
        ])
        resultados_modelo.append({
            "modelo": nombre_modelo,
            "metricas": {
                "promedio": promedio,
                "por_semilla": metricas_semillas,
            },
            "busquedas_optuna": busquedas,
            "tiempo_ejecucion_segundos": (
                time.perf_counter() - inicio_modelo
            ),
        })

    resultados_modelo.sort(
        key=lambda resultado: (
            resultado["metricas"]["promedio"]["macro_f1"],
            resultado["metricas"]["promedio"]["pr_auc_macro_ovr"],
            resultado["metricas"]["promedio"]["accuracy"],
        ),
        reverse=True,
    )
    ranking = [
        {
            "posicion": posicion,
            "modelo": resultado["modelo"],
            **resultado["metricas"]["promedio"],
        }
        for posicion, resultado in enumerate(resultados_modelo, start=1)
    ]
    return {
        "configuracion": {
            "taxonomia": "seis_categorias",
            "entrada": "texto_limpio",
            "representacion": (
                "TfidfVectorizer(unigramas, sublinear_tf=True, "
                f"max_features={max_features})"
            ),
            "validacion": "validacion cruzada anidada estratificada",
            "folds_externos": n_splits_externos,
            "folds_internos": n_splits_internos,
            "semillas": list(semillas),
            "trials_optuna_por_modelo_y_fold": n_trials,
            "optimizador": "Optuna TPESampler",
            "objetivo_optuna": "macro_f1",
            "criterio_ranking": [
                "macro_f1",
                "pr_auc_macro_ovr",
                "accuracy",
            ],
            "pr_auc": "average precision macro one-vs-rest",
            "modelos": list(_MODELOS),
            "mlp_mlpc": "una sola implementación: sklearn MLPClassifier",
            "mapeo_categorias": dict(
                sorted(MAPA_TAXONOMIA_SEIS_CATEGORIAS.items())
            ),
        },
        "documentos_evaluados": len(etiquetas),
        "categorias_evaluadas": len(clases),
        "distribucion_categorias": dict(sorted(conteo_clases.items())),
        "ranking": ranking,
        "mejor_modelo": ranking[0] if ranking else None,
        "resultados": resultados_modelo,
    }
