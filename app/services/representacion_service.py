# Servicio para generar representaciones textuales y guardarlas en PostgreSQL.

from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from app.database.repositories.representacion_repository import (
    desactivar_representaciones_activas,
    guardar_representaciones,
)
from app.database.repositories.texto_repository import obtener_documentos_pln

def construir_corpus(datos_pln):

    corpus = []

    for documento in datos_pln:

        texto = " ".join(
            documento["tokens_filtrados"]
        )

        corpus.append(texto)

    return corpus

def actualizar_representacion():
    documentos = obtener_documentos_pln()
    if not documentos:
        desactivar_representaciones_activas()
        return {
            "exito": True,
            "representacion_activa": False,
            "documentos": 0,
            "mensaje": (
                "No quedan documentos preprocesados; no hay una "
                "representación activa."
            ),
        }

    corpus = construir_corpus(documentos)
    vectorizador_bow = CountVectorizer()
    matriz_bow = vectorizador_bow.fit_transform(corpus)
    vectorizador_tfidf = TfidfVectorizer()
    matriz_tfidf = vectorizador_tfidf.fit_transform(corpus)
    guardar_representaciones(
        [
            ("bow", vectorizador_bow, matriz_bow),
            ("tfidf", vectorizador_tfidf, matriz_tfidf),
        ],
        [documento["id_documento"] for documento in documentos]
    )

    return {
        "exito": True,
        "representacion_activa": True,
        "documentos": len(corpus),
        "bow": {
            "tecnica": "bow",
            "documentos": matriz_bow.shape[0],
            "vocabulario": matriz_bow.shape[1]
        },
        "tfidf": {
            "tecnica": "tfidf",
            "documentos": matriz_tfidf.shape[0],
            "vocabulario": matriz_tfidf.shape[1]
        }
    }