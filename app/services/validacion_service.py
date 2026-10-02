# Servicio para validar la integridad de archivos PDF.

import fitz

def validar_integridad_pdf(contenido: bytes) -> bool:

    # Rechaza archivos vacíos o demasiado pequeños.
    if not contenido or len(contenido) < 100:
        return False
    
    # Comprueba la firma del formato PDF.
    if not contenido.startswith(b"%PDF"):
            return False

    try:
        # Intenta abrir el PDF directamente desde memoria.
        with fitz.open(stream=contenido, filetype="pdf") as documento:
            if documento.page_count == 0:
                return False

            texto = documento.load_page(0).get_text()
            return bool(texto and len(texto.strip()) >= 10)

    except Exception:
        return False