# Servicio para el preprocesamiento de texto extraído de documentos PDF
# app/services/preprocesamiento_service.py

from app.services.normalizacion_service import normalizar_texto_latex
import re
import spacy
from nltk.stem import SnowballStemmer
from app.database.repositories.texto_repository import guardar_tokens_documento

# Modelo en español para tokenizar el texto.
nlp = spacy.load("es_core_news_sm")

# Reductor de palabras al radical en español.
stemmer = SnowballStemmer("spanish")

def procesar_texto(id_documento: str, texto: str):

    # Normaliza artefactos de formato antes de tokenizar.
    texto = texto.lower()
    texto = normalizar_texto_latex(texto)

    # Conserva letras y espacios.
    texto = re.sub(r"[^a-záéíóúñü\s]", " ", texto)
    texto = re.sub(r"\s+", " ", texto).strip()

    # Tokenización
    doc = nlp(texto)

    tokens_filtrados = []
    stems = []

    for token in doc:

        # Omite palabras vacías.
        if token.is_stop:
            continue

        # Omite tokens de hasta dos caracteres.
        if len(token.text) <= 2:
            continue

        tokens_filtrados.append(token.text)

        # Calcula el radical del token.
        stem = stemmer.stem(token.text)

        if stem:
            stems.append(stem)

    return {
        "id_documento": id_documento,
        "tokens_filtrados": tokens_filtrados,
        "stems": stems,
        "cantidad_tokens": len(tokens_filtrados),
        "cantidad_stems": len(stems)
    }


def guardar_pln(nuevo_doc: dict):
    guardar_tokens_documento(
        nuevo_doc["id_documento"],
        nuevo_doc["tokens_filtrados"],
        nuevo_doc["stems"]
    )