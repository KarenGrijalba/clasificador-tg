"""Endpoints HTTP para experimentos de clasificaci?n."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import administrador_requerido
from app.models.experimentos import (
    ExperimentHistory,
    ExperimentPlanResponse,
    ExperimentRecord,
    ExperimentRequest,
    OptunaExperimentRequest,
)
from app.services.experimentacion_service import (
    comparar_modelos,
    ejecutar_fase_representaciones,
    ejecutar_fase_analisis_errores,
    ejecutar_fase_jerarquica,
    ejecutar_fase_auditoria_taxonomia,
    ejecutar_fase_taxonomia_simplificada,
    ejecutar_fase_categoria_principal,
    ejecutar_fase_taxonomia_cuatro_categorias,
    ejecutar_fase_errores_cuatro_categorias,
    ejecutar_experimento_analisis_otras_areas,
    ejecutar_experimento_clasificacion_secundaria_otras,
    ejecutar_experimento_cascada_categorias_principales,
    ejecutar_experimento_confianza_calibrada,
    ejecutar_experimento_pesos_cuatro_categorias,
    ejecutar_experimento_submuestreo_software,
    ejecutar_experimento_seleccion_caracteristicas,
    ejecutar_experimento_campos_academicos,
    ejecutar_experimento_comparacion_modelos,
    ejecutar_experimento_seis_categorias_texto_vs_campos,
    ejecutar_experimento_remuestreo_seis_categorias,
    ejecutar_experimento_samplers_imblearn_seis_categorias,
    ejecutar_plan_experimental,
    guardar_experimento,
    obtener_historial_experimentos,
)
from app.services.model_experimentation_service import (
    ejecutar_experimentacion_modelos_optuna,
)

router = APIRouter(dependencies=[Depends(administrador_requerido)])


@router.post(
    "/clasificacion/experimentos",
    response_model=ExperimentRecord,
)
def ejecutar_experimentos_clasificacion(
    request: Annotated[ExperimentRequest, Depends()],
):
    try:
        resultado = comparar_modelos()
        experimento = guardar_experimento(
            resultado,
            contexto=request.contexto,
            nombre="linea_base_bow_tfidf",
        )
        return experimento
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get(
    "/clasificacion/experimentos",
    response_model=ExperimentHistory,
)
def consultar_historial_experimentos():
    try:
        return obtener_historial_experimentos()
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=500, detail=str(error)) from error


@router.post(
    "/clasificacion/plan-experimental",
    response_model=ExperimentPlanResponse,
)
def ejecutar_plan_clasificacion():
    try:
        fases = ejecutar_plan_experimental()
        return {
            "experimentos_guardados": [
                guardar_experimento(
                    fase["resultado"],
                    contexto=fase["contexto"],
                    nombre=fase["nombre"],
                )
                for fase in fases
            ]
        }
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-representaciones", response_model=ExperimentRecord)
def ejecutar_fase_representaciones_endpoint():
    try:
        resultado = ejecutar_fase_representaciones()
        return guardar_experimento(
            resultado,
            contexto=(
                "Comparación de TF-IDF de unigramas, TF-IDF de palabras con "
                "unigramas y bigramas, y TF-IDF de caracteres. Se utilizó "
                "LinearSVC con C=2.0, clases con mínimo de cinco documentos "
                "y el vectorizador se ajustó dentro de cada fold para evitar "
                "fuga de información."
            ),
            nombre="fase_4_representaciones_tfidf",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-analisis-errores", response_model=ExperimentRecord)
def ejecutar_fase_analisis_errores_endpoint():
    try:
        resultado = ejecutar_fase_analisis_errores()
        return guardar_experimento(
            resultado,
            contexto=(
                "Análisis de errores out-of-fold del mejor esquema de la fase "
                "de representación: TF-IDF de unigramas con LinearSVC(C=2.0). "
                "Se acumularon matrices de confusión de tres semillas y se "
                "identificaron las confusiones principales, con atención "
                "específica a Desarrollo de aplicaciones."
            ),
            nombre="fase_5_analisis_errores",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-jerarquica", response_model=ExperimentRecord)
def ejecutar_fase_jerarquica_endpoint():
    try:
        resultado = ejecutar_fase_jerarquica()
        return guardar_experimento(
            resultado,
            contexto=(
                "Comparación de clasificación plana contra clasificación "
                "jerárquica. El primer nivel predice categoria_tematica y "
                "el segundo predice la subcategoría dentro de la categoría "
                "predicha. Se usan TF-IDF de unigramas, LinearSVC(C=2.0), "
                "cinco folds y tres semillas, ajustando cada vectorizador "
                "dentro del fold."
            ),
            nombre="fase_6_clasificacion_jerarquica",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-auditoria-taxonomia", response_model=ExperimentRecord)
def ejecutar_fase_auditoria_taxonomia_endpoint():
    try:
        resultado = ejecutar_fase_auditoria_taxonomia()
        return guardar_experimento(
            resultado,
            contexto=(
                "Auditoría experimental de la taxonomía manteniendo "
                "Desarrollo de aplicaciones como clase válida y dominante "
                "por el contexto de trabajos de grado de Ingeniería de "
                "Sistemas. Se comparan métricas con todas las clases, sin "
                "la clase dominante y con grupos semánticos candidatos. "
                "Los grupos se analizan únicamente para medir su efecto y "
                "no se modifican las etiquetas originales."
            ),
            nombre="fase_7_auditoria_taxonomia",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-taxonomia-simplificada", response_model=ExperimentRecord)
def ejecutar_fase_taxonomia_simplificada_endpoint():
    try:
        resultado = ejecutar_fase_taxonomia_simplificada()
        return guardar_experimento(
            resultado,
            contexto=(
                "Evaluación de una taxonomía simplificada de nueve "
                "subcategorías, manteniendo categoria_tematica como salida "
                "principal y agregando una subcategoría simplificada como "
                "segunda salida. Desarrollo de aplicaciones se conserva "
                "dentro de Desarrollo de software. Se comparan las métricas "
                "con las 23 subcategorías originales sin modificar las "
                "etiquetas fuente."
            ),
            nombre="fase_8_taxonomia_simplificada",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-categoria-principal", response_model=ExperimentRecord)
def ejecutar_fase_categoria_principal_endpoint():
    try:
        resultado = ejecutar_fase_categoria_principal()
        return guardar_experimento(
            resultado,
            contexto=(
                "Clasificación final únicamente por categoria_tematica. "
                "Se descartan las subcategorías por su baja representación "
                "y distribución desigual, sin eliminar documentos del "
                "conjunto fuente. Se utiliza TF-IDF de unigramas con "
                "LinearSVC(C=2.0, class_weight=balanced), cinco folds y "
                "tres semillas. El vectorizador se ajusta dentro de cada "
                "fold para evitar fuga de información."
            ),
            nombre="fase_9_categoria_principal_tfidf_svm_c2",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-cuatro-categorias", response_model=ExperimentRecord)
def ejecutar_fase_taxonomia_cuatro_categorias_endpoint():
    try:
        resultado = ejecutar_fase_taxonomia_cuatro_categorias()
        return guardar_experimento(
            resultado,
            contexto=(
                "Evaluación de una taxonomía operativa de cuatro categorías "
                "con cobertura de los 158 documentos. Se mantienen separadas "
                "Computación aplicada, Inteligencia artificial y Software e "
                "ingeniería de software; las demás categorías se agrupan en "
                "Otras áreas de computación. Se utiliza TF-IDF de unigramas "
                "con LinearSVC(C=2.0, class_weight=balanced), cinco folds y "
                "tres semillas, ajustando el vectorizador dentro de cada fold."
            ),
            nombre="fase_10_taxonomia_cuatro_categorias",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/fase-errores-cuatro-categorias", response_model=ExperimentRecord)
def ejecutar_fase_errores_cuatro_categorias_endpoint():
    try:
        resultado = ejecutar_fase_errores_cuatro_categorias()
        return guardar_experimento(
            resultado,
            contexto=(
                "Auditoría del modelo operativo de cuatro categorías. "
                "Se calculan métricas por clase, matriz de confusión "
                "acumulada y confusiones principales para los 158 "
                "documentos, utilizando TF-IDF de unigramas y "
                "LinearSVC(C=2.0) con cinco folds y tres semillas."
            ),
            nombre="fase_11_errores_cuatro_categorias",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-12-pesos", response_model=ExperimentRecord)
def ejecutar_experimento_12_pesos_endpoint():
    try:
        resultado = ejecutar_experimento_pesos_cuatro_categorias()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 12: comparación de class_weight=None, "
                "class_weight=balanced y pesos personalizados en la "
                "taxonomía operativa de cuatro categorías. Se conservan "
                "los 158 documentos, TF-IDF de unigramas, "
                "LinearSVC(C=2.0), cinco folds y tres semillas. El "
                "objetivo es evaluar si reducir el peso de Software e "
                "ingeniería de software y aumentar el de Otras áreas "
                "mejora el Macro-F1 sin eliminar documentos."
            ),
            nombre="experimento_12_pesos_clase",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-17-analisis-otras-areas", response_model=ExperimentRecord)
def ejecutar_experimento_17_analisis_otras_areas_endpoint():
    try:
        resultado = ejecutar_experimento_analisis_otras_areas()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 17: análisis focalizado de Otras áreas de "
                "computación. Se identifican las categorías originales que "
                "forman este grupo, las confusiones hacia Inteligencia "
                "artificial, Software y Computación aplicada, y el "
                "comportamiento de cada documento en las tres semillas. "
                "Se usa el modelo principal TF-IDF de unigramas con "
                "LinearSVC(C=2.0, class_weight=balanced), cinco folds y "
                "los 158 documentos completos."
            ),
            nombre="experimento_17_analisis_otras_areas",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-18-clasificacion-secundaria", response_model=ExperimentRecord)
def ejecutar_experimento_18_clasificacion_secundaria_endpoint():
    try:
        resultado = ejecutar_experimento_clasificacion_secundaria_otras()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 18: clasificación secundaria para los "
                "documentos cuya salida principal es Otras áreas de "
                "computación. Se comparan tres grupos semánticos: "
                "Algoritmos y datos; Sistemas y seguridad; e Interacción "
                "y gestión. El clasificador secundario se entrena solo "
                "con los 24 documentos de Otras áreas, usando TF-IDF de "
                "unigramas, LinearSVC(C=2.0, class_weight=balanced), "
                "tres folds y tres semillas. La categoría principal de "
                "cuatro clases se conserva como salida independiente."
            ),
            nombre="experimento_18_clasificacion_secundaria_otras",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-19-cascada-categorias", response_model=ExperimentRecord)
def ejecutar_experimento_19_cascada_categorias_endpoint():
    try:
        resultado = ejecutar_experimento_cascada_categorias_principales()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 19: comparación del modelo plano de cuatro "
                "categorías contra una arquitectura en cascada. La primera "
                "etapa distingue Otras áreas de computación frente a las "
                "tres categorías principales; la segunda distingue "
                "Computación aplicada, Inteligencia artificial y Software "
                "e ingeniería de software. Ambas etapas usan TF-IDF de "
                "unigramas y LinearSVC(C=2.0, class_weight=balanced), "
                "entrenadas dentro de cada fold sobre los 158 documentos. "
                "La salida final sigue siendo una sola categoría principal."
            ),
            nombre="experimento_19_cascada_categorias_principales",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-20-confianza-calibrada", response_model=ExperimentRecord)
def ejecutar_experimento_20_confianza_calibrada_endpoint():
    try:
        resultado = ejecutar_experimento_confianza_calibrada()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 20: evaluación de confianza calibrada para "
                "las predicciones de las cuatro categorías principales. "
                "Se usa LinearSVC(C=2.0, class_weight=balanced) calibrado "
                "con método sigmoide y validación interna, sin fuga de "
                "información. Se comparan umbrales de 0.50, 0.60, 0.70 y "
                "0.80 para verificar si las predicciones de alta confianza "
                "son correctas y si las de baja confianza corresponden a "
                "errores. Se conservan los 158 documentos, cinco folds y "
                "tres semillas."
            ),
            nombre="experimento_20_confianza_calibrada",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-13-submuestreo", response_model=ExperimentRecord)
def ejecutar_experimento_13_submuestreo_endpoint():
    try:
        resultado = ejecutar_experimento_submuestreo_software()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 13: submuestreo controlado de Software e "
                "ingeniería de software únicamente dentro del entrenamiento. "
                "Se comparan el conjunto completo, un máximo de 45 y un "
                "máximo de 36 ejemplos de esa clase. Los 158 documentos se "
                "mantienen en cada conjunto de prueba, usando TF-IDF de "
                "unigramas, LinearSVC(C=2.0, class_weight=balanced), cinco "
                "folds y tres semillas."
            ),
            nombre="experimento_13_submuestreo_software",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-14-seleccion-caracteristicas", response_model=ExperimentRecord)
def ejecutar_experimento_14_seleccion_caracteristicas_endpoint():
    try:
        resultado = ejecutar_experimento_seleccion_caracteristicas()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 14: selección de características con "
                "SelectKBest y chi-cuadrado después de TF-IDF. Se "
                "comparan todos los términos contra los 500, 1000 y "
                "2000 términos más informativos. La selección se ajusta "
                "dentro de cada fold para evitar fuga de información. "
                "Se conservan los 158 documentos, las cuatro categorías "
                "operativas, LinearSVC(C=2.0, class_weight=balanced), "
                "cinco folds y tres semillas."
            ),
            nombre="experimento_14_seleccion_caracteristicas",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-15-campos-academicos", response_model=ExperimentRecord)
def ejecutar_experimento_15_campos_academicos_endpoint():
    try:
        resultado = ejecutar_experimento_campos_academicos()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 15: comparación de combinaciones de título, "
                "resumen, palabras clave, objetivo general y objetivos "
                "específicos, excluyendo deliberadamente el texto completo. "
                "Los campos se extraen de los metadatos y del texto crudo "
                "persistido; no se usan las descripciones de la taxonomía. "
                "Se conservan los 158 documentos, las cuatro categorías "
                "operativas, TF-IDF de unigramas, LinearSVC(C=2.0, "
                "class_weight=balanced), cinco folds y tres semillas."
            ),
            nombre="experimento_15_campos_academicos",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-16-comparacion-modelos", response_model=ExperimentRecord)
def ejecutar_experimento_16_comparacion_modelos_endpoint():
    try:
        resultado = ejecutar_experimento_comparacion_modelos()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 16: comparación de siete modelos supervisados "
                "sobre el modelo principal basado en texto completo y el "
                "modelo alternativo basado en título, resumen, palabras "
                "clave, objetivo general y objetivos específicos. Se usa "
                "TF-IDF de unigramas, la taxonomía operativa de cuatro "
                "categorías, cinco folds y tres semillas. Se conservan los "
                "ajustes previos, incluyendo LinearSVC(C=2.0) y "
                "class_weight=balanced en los modelos compatibles."
            ),
            nombre="experimento_16_comparacion_modelos",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-21-seis-categorias", response_model=ExperimentRecord)
def ejecutar_experimento_21_seis_categorias_endpoint():
    try:
        resultado = ejecutar_experimento_seis_categorias_texto_vs_campos()
        return guardar_experimento(
            resultado,
            contexto=(
                "Comparación de texto completo limpio y cinco campos "
                "académicos bajo una taxonomía de seis categorías: Software "
                "e ingeniería de software; Computación aplicada; Inteligencia "
                "artificial; HCI y tecnologías IoT; Sistemas, redes y "
                "ciberseguridad; Procesamiento y administración de datos. "
                "Se usa TF-IDF de unigramas, LinearSVC(C=2.0, "
                "class_weight=balanced), cinco folds y tres semillas."
            ),
            nombre="experimento_21_seis_categorias_texto_vs_campos",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-22-remuestreo-seis-categorias", response_model=ExperimentRecord)
def ejecutar_experimento_22_remuestreo_seis_categorias_endpoint():
    try:
        resultado = ejecutar_experimento_remuestreo_seis_categorias()
        return guardar_experimento(
            resultado,
            contexto=(
                "Comparación de baseline con class_weight balanced, "
                "oversampling aleatorio y subsampling aleatorio para texto "
                "completo y cinco campos académicos, usando la taxonomía de "
                "seis categorías. El remuestreo se aplica únicamente al fold "
                "de entrenamiento. TF-IDF de unigramas, LinearSVC(C=2.0), "
                "cinco folds y tres semillas."
            ),
            nombre="experimento_22_remuestreo_seis_categorias",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/clasificacion/experimento-23-samplers-imblearn", response_model=ExperimentRecord)
def ejecutar_experimento_23_samplers_imblearn_endpoint():
    try:
        resultado = ejecutar_experimento_samplers_imblearn_seis_categorias()
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 23: comparación de referencia balanceada, "
                "RandomOverSampler, RandomUnderSampler y SMOTE sobre texto "
                "completo y cinco campos académicos, usando seis categorías. "
                "El remuestreo se aplica únicamente en train dentro de cada "
                "fold; SMOTE ajusta k_neighbors al soporte del fold. "
                "TF-IDF, LinearSVC(C=2.0), cinco folds y tres semillas."
            ),
            nombre="experimento_23_samplers_imblearn_seis_categorias",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post(
    "/clasificacion/experimento-24-optimizacion-modelos",
    response_model=ExperimentRecord,
)
def ejecutar_experimento_24_optimizacion_modelos_endpoint(
    request: Annotated[OptunaExperimentRequest, Depends()],
):
    try:
        resultado = ejecutar_experimentacion_modelos_optuna(
            n_trials=request.n_trials
        )
        return guardar_experimento(
            resultado,
            contexto=(
                "Experimento 24: comparación de regresión logística, KNN, "
                "SVM, Random Forest, Gradient Boosting y MLPClassifier en "
                "texto limpio y seis categorías. Optuna optimiza Macro-F1 "
                "con validación cruzada anidada; se reportan Accuracy, "
                "Precision macro, Recall macro, Macro-F1 y PR-AUC macro."
            ),
            nombre="experimento_24_optimizacion_modelos_optuna",
        )
    except (FileNotFoundError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


