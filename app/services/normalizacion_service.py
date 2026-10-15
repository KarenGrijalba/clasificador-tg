# Funciones de normalización para texto extraído desde PDF.

import re

def corregir_acentos_latex(texto: str) -> str:
    """Corrige marcas de acento LaTeX en texto extraído desde PDF.
    Ejemplos:
        C´ODIGO -> CÓDIGO
        Tulu´a -> Tulúa
        ni˜nos -> niños
    """
    texto = re.sub(
        r"(?<=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ])\s+˜\s*([Nn])",
        lambda coincidencia: "Ñ" if coincidencia.group(1).isupper() else "ñ",
        texto,
    )

    # Convertir letras con marca de acento a Unicode con tilde real.
    patrones = [
        ("´", {"a": "á", "A": "Á", "e": "é", "E": "É", "i": "í", "I": "Í", "ı": "í", "o": "ó", "O": "Ó", "u": "ú", "U": "Ú"}),
        ("`", {"a": "à", "A": "À", "e": "è", "E": "È", "i": "ì", "I": "Ì", "o": "ò", "O": "Ò", "u": "ù", "U": "Ù"}),
        ("~", {"n": "ñ", "N": "Ñ"}),
        ("˜", {"n": "ñ", "N": "Ñ"}),
        ("'", {"a": "á", "A": "Á", "e": "é", "E": "É", "i": "í", "I": "Í", "o": "ó", "O": "Ó", "u": "ú", "U": "Ú", "n": "ñ", "N": "Ñ"}),
    ]

    for marca, mapa in patrones:
        for letra, reemplazo in mapa.items():
            texto = texto.replace(f"{marca}{letra}", reemplazo)
        for letra, reemplazo in mapa.items():
            texto = texto.replace(f"{letra}{marca}", reemplazo)

    # Normalizar espacios dobles
    texto = re.sub(r"\s+", " ", texto).strip()

    return texto


def normalizar_texto_latex(texto: str) -> str:

    # Elimina marcas de acento residuales para el modelamiento.
    texto = texto.replace("´", "")
    texto = texto.replace("`", "")
    # Une palabras separadas por guiones internos.
    texto = re.sub(
    r"(?<=[a-záéíóúñü])-(?=[a-záéíóúñü])",
    "",
    texto
    )

    # Une palabras partidas por guion y espacios.
    texto = re.sub(
        r"([a-záéíóúñü]+)-\s+([a-záéíóúñü]+)",
        r"\1\2",
        texto,
        flags=re.IGNORECASE
    )

    reemplazos = {

        # Convierte ligaduras Unicode a letras individuales.
        "ﬁ": "fi",
        "ﬂ": "fl",
        "ﬀ": "ff",
        "ﬃ": "ffi",
        "ﬄ": "ffl",

        # Corrige caracteres especiales extraídos del PDF.
        "ı": "i"
    }

    for viejo, nuevo in reemplazos.items():
        texto = texto.replace(viejo, nuevo)

    return texto