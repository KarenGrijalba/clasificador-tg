# Extracción de texto y metadatos desde archivos PDF.

import re
import unicodedata

import fitz

from app.services.normalizacion_service import corregir_acentos_latex


def extraer_texto_pdf(contenido_pdf: bytes) -> dict:
    """Extrae el texto completo y los metadatos del PDF recibido en memoria."""
    try:
        with fitz.open(stream=contenido_pdf, filetype="pdf") as documento:
            texto_crudo = "".join(
                pagina.get_text() for pagina in documento
            ).replace("\x00", "")
            if not texto_crudo or len(texto_crudo.strip()) < 20:
                return {
                    "exito": False,
                    "error": "El PDF no contiene texto extraíble",
                }

            metadatos = extraer_metadatos(documento[0].get_text())
            palabras_clave = extraer_palabras_clave(documento)
            resumen = extraer_resumen(documento)

        return {
            "exito": True,
            "texto_crudo": texto_crudo,
            "texto_limpio": limpiar_texto(texto_crudo),
            "titulo_tg": metadatos["titulo_tg"],
            "autores": metadatos["autores"],
            "anio": metadatos["anio"],
            "palabras_clave": palabras_clave,
            "resumen": resumen,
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

    for indice, linea in enumerate(
        lineas[indice_resumen + 1:],
        start=indice_resumen + 1,
    ):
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


_ENCABEZADO_RESUMEN = re.compile(
        r"^\s*(?:resumen(?:\s+ejecutivo)?|abstract|synthesis)"
        r"(?:\s*[:\-]\s*.*)?\s*$",
        re.IGNORECASE,
)
_FIN_RESUMEN = re.compile(
    r"^\s*(?:(?:\d+(?:[.)]|\.\d+)*)\s+)?(?:"
    r"palabras?\s+claves?|keywords?|introducci[oó]n(?:\.)?|introduction(?:\.)?|chapter(?:\.)?|abstract(?:\.)?|"
    r"cap[ií]tulo(?:\s+\d+(?:[.-].*)?)?|"
    r"objetivos?(?:\s+generales?)?|objetivo\s+general|"
    r"metodolog[ií]a|marco\s+te[oó]rico|antecedentes?|"
    r"justificaci[oó]n|estado\s+del\s+arte|revisi[oó]n\s+de\s+literatura|"
    r"[ií]ndice(?:\s+(?:general|de\s+figuras|de\s+tablas))?|tabla\s+de\s+contenido|"
    r"planteamiento\s+del\s+problema|descripci[oó]n\s+del\s+problema"
    r")(?:\s*[:\-].*)?\s*$",
    re.IGNORECASE,
)
_ENCABEZADO_NUMERADO = re.compile(
    r"^\s*(?:\d+\s+)?\d+(?:[.)]|\.\d+)*\s+[A-ZÁÉÍÓÚÜÑ]",
    re.IGNORECASE,
)
_NUMERO_DE_PAGINA = re.compile(
    r"^\s*(?:\d+|[ivxlcdm]+)\s*$",
    re.IGNORECASE,
)
_LINEA_TABULAR_RESUMEN = re.compile(
    r".*(?:\.{2,}|…|\s+[-–—]\s*\d+\s*$)",
    re.IGNORECASE,
)
_ENCABEZADO_TABLA_CONTENIDO = re.compile(
    r"^\s*(?:tabla\s+de\s+contenido|tabla\s+de\s+contenidos|índice(?:\s+general)?)\s*$",
    re.IGNORECASE,
)
_ENTRADA_TABLA_CONTENIDO = re.compile(
    r"^\s*(?=.*(?:\.{2,}|…))(?:"
    r"(?:\d+(?:[.)]\d*)*\s+)?"
    r"(?:resumen|abstract|introducci[oó]n|marco\s+referencial|"
    r"objetivos?|justificaci[oó]n|alcance|glosario|metodolog[ií]a)"
    r").*$",
    re.IGNORECASE,
)
_SUFIJO_PAGINA_SECCION = re.compile(
    r"^(?P<texto>.+?)\s+(?P<pagina>\d+)\s+(?P<seccion>\d+[.)])(?:\s+.*)?$",
    re.IGNORECASE,
)


def _normalizar_linea_resumen(linea: str) -> str:
    linea = corregir_acentos_latex(linea)
    linea = unicodedata.normalize("NFKC", linea)
    return re.sub(r"\s+", " ", linea).strip()


def _normalizar_resumen(texto: str) -> str:
    texto = texto.replace("\x00", "")
    texto = texto.replace("ﬁ", "fi").replace("ﬂ", "fl")
    texto = texto.replace("ﬀ", "ff").replace("ﬃ", "ffi").replace("ﬄ", "ffl")
    texto = corregir_acentos_latex(texto)
    texto = unicodedata.normalize("NFKC", texto)
    texto = re.sub(r"(?<=\w)-\s+(?=\w)", "", texto)
    texto = re.sub(r"\n+", " ", texto)
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def extraer_resumen(documento) -> str | None:
    """Extrae el resumen entre su encabezado y la siguiente sección académica."""
    if isinstance(documento, str):
        lineas = documento.splitlines()
    else:
        lineas = []
        for numero_pagina in range(min(15, len(documento))):
            lineas.extend(documento[numero_pagina].get_text().splitlines())

    candidatos = {
        "resumen": [],
        "abstract": [],
        "synthesis": [],
    }
    indice_tabla_contenido = next(
        (
            indice
            for indice, linea in enumerate(lineas)
            if _ENCABEZADO_TABLA_CONTENIDO.fullmatch(
                _normalizar_linea_resumen(linea)
            )
        ),
        None,
    )

    patrones_encabezado = {
        "resumen": re.compile(
            r"^\s*(?:\d+(?:[.)]|\.\d+)*\s+)?"
            r"resumen(?:\s+ejecutivo)?\s*(?::|-|\.)?\s*(.*?)\s*$",
            re.IGNORECASE,
        ),
        "abstract": re.compile(
            r"^\s*(?:\d+(?:[.)]|\.\d+)*\s+)?"
            r"abstract\s*(?::|-|\.)?\s*(.*?)\s*$",
            re.IGNORECASE,
        ),
        "synthesis": re.compile(
            r"^\s*(?:\d+(?:[.)]|\.\d+)*\s+)?"
            r"synthesis\s*(?::|-|\.)?\s*(.*?)\s*$",
            re.IGNORECASE,
        ),
    }

    for indice, linea in enumerate(lineas):
        linea_normalizada = _normalizar_linea_resumen(linea)
        if not linea_normalizada:
            continue

        if _LINEA_TABULAR_RESUMEN.fullmatch(linea_normalizada):
            continue
        if _ENTRADA_TABLA_CONTENIDO.fullmatch(linea_normalizada):
            continue
        if (
            indice_tabla_contenido is not None
            and indice_tabla_contenido <= indice
            and indice - indice_tabla_contenido <= 80
            and re.search(r"\.\s*\d+\s*$", linea_normalizada)
        ):
            continue

        for tipo, patron in patrones_encabezado.items():
            coincidencia = patron.fullmatch(linea_normalizada)
            if coincidencia is None:
                continue

            texto_inline = coincidencia.group(1).strip()
            titulo = tipo

            if texto_inline:
                etiqueta = re.match(
                    rf"^\s*(?:\d+(?:[.)]|\.\d+)*\s+)?"
                    rf"{re.escape(titulo)}(?:\s+ejecutivo)?\s*[:\-\.]",
                    linea_normalizada,
                    re.IGNORECASE,
                )
                if etiqueta is None:
                    continue
                if _NUMERO_DE_PAGINA.fullmatch(texto_inline):
                    continue
            else:
                primeras_lineas = []
                for linea_siguiente in lineas[indice + 1:]:
                    siguiente_normalizada = _normalizar_linea_resumen(linea_siguiente)
                    if not siguiente_normalizada:
                        continue
                    if (
                        _NUMERO_DE_PAGINA.fullmatch(siguiente_normalizada)
                        or _LINEA_TABULAR_RESUMEN.fullmatch(siguiente_normalizada)
                        or _ENCABEZADO_NUMERADO.match(siguiente_normalizada)
                        or _ENCABEZADO_TABLA_CONTENIDO.fullmatch(
                            siguiente_normalizada
                        )
                        or _ENTRADA_TABLA_CONTENIDO.fullmatch(
                            siguiente_normalizada
                        )
                        or _FIN_RESUMEN.match(siguiente_normalizada)
                    ):
                        break
                    primeras_lineas.append(siguiente_normalizada)
                    if len(_normalizar_resumen("\n".join(primeras_lineas))) >= 30:
                        break

                vista_previa = _normalizar_resumen("\n".join(primeras_lineas))

                if (
                    len(vista_previa) < 30
                ):
                    continue

            candidatos[tipo].append((indice, texto_inline))
            break

    encabezado = None
    contenido_inline = ""
    for tipo in ("resumen", "abstract", "synthesis"):
        if candidatos[tipo]:
            encabezado = candidatos[tipo][0]
            break

    if encabezado is None:
        return None

    indice_encabezado, contenido_inline = encabezado

    fragmentos = [contenido_inline] if contenido_inline else []
    for linea in lineas[indice_encabezado + 1:]:
        linea_normalizada = _normalizar_linea_resumen(linea)
        if not linea_normalizada:
            continue
        sufijo_seccion = _SUFIJO_PAGINA_SECCION.match(linea_normalizada)
        if sufijo_seccion is not None:
            texto_anterior = sufijo_seccion.group("texto").strip()
            if texto_anterior:
                fragmentos.append(texto_anterior)
            break
        if _FIN_RESUMEN.match(linea_normalizada):
            break
        if _ENCABEZADO_NUMERADO.match(linea_normalizada):
            break
        if _NUMERO_DE_PAGINA.fullmatch(linea_normalizada):
            continue
        fragmentos.append(linea_normalizada)

    resumen = _normalizar_resumen("\n".join(fragmentos))
    resumen = re.sub(
        r"\s+(?:\d+|[ivxlcdm]+)\s*$",
        "",
        resumen,
        flags=re.IGNORECASE,
    )
    return resumen or None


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


_PARTICULAS_NOMBRE = {
    "a", "al", "con", "de", "del", "en", "la", "las", "los",
    "para", "por", "y",
}
_PALABRAS_INSTITUCIONALES = {
    "computacion", "escuela", "facultad", "ingenieria", "programa",
    "sede", "sistemas", "universidad",
}
_MARCADOR_AUTORES = re.compile(
    r"^\s*(?:estudiantes?|autores?|autor(?:es)?\s+del\s+trabajo)\s*:?\s*$",
    re.IGNORECASE,
)
_FIN_BLOQUE_AUTORES = re.compile(
    r"^\s*(?:director(?:a)?|asesor(?:a)?|tutor(?:a)?|universidad|facultad|"
    r"escuela|programa|sede)\b",
    re.IGNORECASE,
)
_INSTITUCION = re.compile(
    r"^\s*(?:universidad|facultad|escuela|programa|sede|departamento)\b",
    re.IGNORECASE,
)
_ANCLA_INSTITUCIONAL_AUTORES = re.compile(
    r"^\s*(?:universidad|facultad|escuela|programa|departamento)\b",
    re.IGNORECASE,
)
_DECLARACION_TITULACION = re.compile(
    r"^\s*(?:tesis\s+para\s+optar|trabajo\s+de\s+grado|"
    r"documento\s+presentado|como\s+requisito|presentado\s+como)\b",
    re.IGNORECASE,
)
_DIRECTOR = re.compile(r"^\s*(?:director(?:a)?|asesor(?:a)?|tutor(?:a)?)\b", re.IGNORECASE)
_CORREO = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_CODIGO = re.compile(r"^\s*(?:c[oó]digo\s*[:#-]?\s*)?[\d][\d.\-/ ]{4,}\s*$", re.IGNORECASE)


def _es_palabra_de_nombre(palabra: str) -> bool:
    if palabra.lower() in _PARTICULAS_NOMBRE:
        return True
    return bool(re.fullmatch(r"[A-ZÁÉÍÓÚÜÑ][A-ZÁÉÍÓÚÜÑa-záéíóúüñ'-]*", palabra))


def es_posible_autor(linea: str) -> bool:
    """Reconoce nombres en mayúsculas o formato habitual y descarta instituciones."""
    linea = corregir_acentos_latex(linea)
    palabras = linea.split()
    if not 2 <= len(palabras) <= 7:
        return False

    palabras_clave = {palabra.strip(".,:;()[]").lower() for palabra in palabras}
    if palabras_clave & _PALABRAS_INSTITUCIONALES:
        return False

    palabras_relevantes = [
        palabra for palabra in palabras
        if palabra.lower() not in _PARTICULAS_NOMBRE
    ]
    return (
        len(palabras_relevantes) >= 2
        and all(_es_palabra_de_nombre(palabra) for palabra in palabras)
    )


def _limpiar_lineas(texto: str) -> list[str]:
    return [
        corregir_acentos_latex(linea.strip())
        for linea in texto.splitlines()
        if linea.strip()
    ]


def _extraer_autores_explicitos(lineas: list[str], indice_marcador: int) -> list[tuple[int, str]]:
    autores = []
    for indice in range(indice_marcador + 1, len(lineas)):
        linea = lineas[indice]
        if _FIN_BLOQUE_AUTORES.match(linea):
            break
        if es_posible_autor(linea):
            autores.append((indice, corregir_acentos_latex(linea)))
    return autores


def _extraer_autores_declaracion(lineas: list[str]) -> list[tuple[int, str]]:
    """Busca autores después de una frase que describe el requisito de titulación."""
    indice_declaracion = next(
        (
            indice
            for indice, linea in enumerate(lineas)
            if _DECLARACION_TITULACION.match(linea)
        ),
        None,
    )
    if indice_declaracion is None:
        return []

    autores = []
    for indice in range(indice_declaracion + 1, len(lineas)):
        linea = lineas[indice]
        if _DIRECTOR.match(linea) or _INSTITUCION.match(linea):
            break
        if es_posible_autor(linea):
            autores.append((indice, corregir_acentos_latex(linea)))
    return autores


def _tiene_identificador_cercano(lineas: list[str], indice: int) -> bool:
    inicio = max(0, indice - 1)
    fin = min(len(lineas), indice + 2)
    return any(
        _CORREO.search(linea) or _CODIGO.fullmatch(linea)
        for linea in lineas[inicio:fin]
    )


def _extraer_autores_sin_marcador(lineas: list[str]) -> list[tuple[int, str]]:
    autores_declaracion = _extraer_autores_declaracion(lineas)
    if autores_declaracion:
        return autores_declaracion

    indice_director = next(
        (indice for indice, linea in enumerate(lineas) if _DIRECTOR.match(linea)),
        len(lineas),
    )
    candidatos = []
    for indice, linea in enumerate(lineas[:indice_director]):
        if es_posible_autor(linea):
            candidatos.append((indice, corregir_acentos_latex(linea)))

    autores_con_identificador = [
        autor for autor in candidatos
        if _tiene_identificador_cercano(lineas, autor[0])
    ]
    if autores_con_identificador:
        return autores_con_identificador

    indice_institucion = next(
        (
            indice for indice, linea in enumerate(lineas)
            if _ANCLA_INSTITUCIONAL_AUTORES.match(linea)
        ),
        len(lineas),
    )
    return [
        autor for autor in candidatos
        if abs(indice_institucion - autor[0]) <= 3
    ]


def _limpiar_titulo(lineas: list[str]) -> str | None:
    lineas_titulo = [
        linea.strip(" .\t")
        for linea in lineas
        if not _DECLARACION_TITULACION.match(linea)
        and not _CORREO.search(linea)
        and not _CODIGO.fullmatch(linea)
        and re.search(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", linea)
    ]

    inicio_bloque_institucional = 0
    while (
        inicio_bloque_institucional < len(lineas_titulo)
        and _INSTITUCION.match(lineas_titulo[inicio_bloque_institucional])
    ):
        inicio_bloque_institucional += 1
    if inicio_bloque_institucional >= 2:
        lineas_titulo = lineas_titulo[inicio_bloque_institucional:]

    titulo = " ".join(lineas_titulo).strip()
    return corregir_acentos_latex(titulo) if titulo else None


def extraer_metadatos(texto_portada: str) -> dict:
    """Extrae título, autores y año usando marcadores y señales de portada."""
    lineas = _limpiar_lineas(texto_portada)
    titulo = None
    autores = []

    indice_marcador = next(
        (indice for indice, linea in enumerate(lineas) if _MARCADOR_AUTORES.fullmatch(linea)),
        None,
    )
    if indice_marcador is not None:
        autores_detectados = _extraer_autores_explicitos(lineas, indice_marcador)
        if autores_detectados:
            titulo = _limpiar_titulo(lineas[:indice_marcador])
            autores = [nombre for _, nombre in autores_detectados]

    if not autores:
        autores_detectados = _extraer_autores_sin_marcador(lineas)
        if autores_detectados:
            primer_autor = min(indice for indice, _ in autores_detectados)
            titulo = _limpiar_titulo(lineas[:primer_autor])
            autores = [nombre for _, nombre in autores_detectados]

    if titulo is None:
        autores_declaracion = _extraer_autores_declaracion(lineas)
        if autores_declaracion:
            titulo = _limpiar_titulo(lineas[:min(indice for indice, _ in autores_declaracion)])
            autores = [nombre for _, nombre in autores_declaracion]
        else:
            titulo = _limpiar_titulo(lineas)

    coincidencia = re.search(r"\b(19|20)\d{2}\b", texto_portada)
    anio = int(coincidencia.group()) if coincidencia else None
    return {"titulo_tg": titulo, "autores": autores, "anio": anio}
