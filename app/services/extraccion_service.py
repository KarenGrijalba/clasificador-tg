# Extracción de texto y metadatos desde archivos PDF.

import re

import fitz

from app.services.normalizacion_service import corregir_acentos_latex


def extraer_texto_pdf(contenido_pdf: bytes) -> dict:
    """Extrae el texto completo y los metadatos del PDF recibido en memoria."""
    try:
        with fitz.open(stream=contenido_pdf, filetype="pdf") as documento:
            texto_crudo = "".join(pagina.get_text() for pagina in documento)
            if not texto_crudo or len(texto_crudo.strip()) < 20:
                return {
                    "exito": False,
                    "error": "El PDF no contiene texto extraíble",
                }

            metadatos = extraer_metadatos(documento[0].get_text())
            palabras_clave = extraer_palabras_clave(documento)

        return {
            "exito": True,
            "texto_crudo": texto_crudo,
            "texto_limpio": limpiar_texto(texto_crudo),
            "titulo_tg": metadatos["titulo_tg"],
            "autores": metadatos["autores"],
            "anio": metadatos["anio"],
            "palabras_clave": palabras_clave,
        }
    except Exception as error:
        return {"exito": False, "error": str(error)}


def extraer_palabras_clave(documento) -> list[str]:
    """Extrae palabras clave de la sección Resumen, hasta la página 15."""
    lineas = []
    for numero_pagina in range(min(15, len(documento))):
        lineas.extend(documento[numero_pagina].get_text().splitlines())

    indice_resumen = next(
        (
            indice
            for indice, linea in enumerate(lineas)
            if re.fullmatch(r"\s*resumen\s*:?\s*", linea, re.IGNORECASE)
        ),
        None,
    )
    if indice_resumen is None:
        return []

    patron_etiqueta = re.compile(
        r"^\s*palabras\s+claves?\s*:?[ \t]*(.*?)\s*$",
        re.IGNORECASE,
    )
    patron_seccion = re.compile(
        r"^\s*(?:abstract|keywords?|introducci[oó]n|cap[ií]tulo\b|"
        r"\d+(?:\.\d+)*\s+\S|\d+\s*[.)])",
        re.IGNORECASE,
    )

    for indice, linea in enumerate(lineas[indice_resumen + 1:], start=indice_resumen + 1):
        coincidencia = patron_etiqueta.match(linea)
        if coincidencia is None:
            continue

        contenido_en_linea = coincidencia.group(1).strip()
        if contenido_en_linea:
            return _separar_palabras_clave(contenido_en_linea)

        lineas_keywords = []
        for linea_siguiente in lineas[indice + 1:]:
            texto_linea = linea_siguiente.strip()
            if not texto_linea:
                if lineas_keywords:
                    break
                continue
            if patron_seccion.match(texto_linea):
                break
            lineas_keywords.append(texto_linea)
            if ("," in texto_linea or ";" in texto_linea) and len(lineas_keywords) >= 1:
                break
            if len(lineas_keywords) >= 3:
                break

        return _separar_palabras_clave(" ".join(lineas_keywords))

    return []


def _separar_palabras_clave(texto: str) -> list[str]:
    """Separa y corrige las palabras clave sin alterar el texto del PLN."""
    return [
        corregir_acentos_latex(termino.strip(" .;,:-\t"))
        for termino in re.split(r"[,;]", texto)
        if termino.strip(" .;,:-\t")
    ]


def limpiar_texto(texto: str) -> str:
    """Une palabras cortadas por guion y normaliza los espacios del PDF."""
    texto = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", texto)
    texto = re.sub(r"\n+", " ", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.replace("\x00", "").strip()


def es_posible_autor(linea: str) -> bool:
    """Indica si una línea parece contener el nombre completo de un autor."""
    palabras = linea.split()
    if not 3 <= len(palabras) <= 6:
        return False

    return all(
        re.fullmatch(r"[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+", palabra)
        for palabra in palabras
    )


def extraer_metadatos(texto_portada: str) -> dict:
    """Extrae título, autores y año a partir del texto de la portada."""
    lineas = [linea.strip() for linea in texto_portada.splitlines() if linea.strip()]
    titulo = None
    autores = []
    anio = None

    indice_universidad = next(
        (
            indice
            for indice, linea in enumerate(lineas)
            if "universidad del valle" in linea.lower()
        ),
        None,
    )

    if indice_universidad is not None:
        indice = indice_universidad - 1
        while indice >= 0 and es_posible_autor(lineas[indice]):
            autores.insert(0, corregir_acentos_latex(lineas[indice]))
            indice -= 1
        titulo = " ".join(lineas[:indice + 1]).strip()
    elif lineas:
        titulo = lineas[0]

    if titulo:
        titulo = corregir_acentos_latex(titulo)

    coincidencia = re.search(r"\b(19|20)\d{2}\b", texto_portada)
    if coincidencia:
        anio = int(coincidencia.group())

    return {"titulo_tg": titulo, "autores": autores, "anio": anio}
