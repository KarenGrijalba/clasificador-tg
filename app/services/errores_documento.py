"""Errores de dominio relacionados con documentos."""


class DocumentoNoEncontradoError(Exception):
    """El documento solicitado no existe o no está disponible."""


class DocumentoInactivoError(Exception):
    """La operación requiere un documento activo."""


class PrediccionNoEncontradaError(Exception):
    """El documento aún no tiene una predicción registrada."""


class DocumentoDuplicadoError(ValueError):
    def __init__(self, codigo: str, activo: bool):
        self.codigo = codigo
        self.activo = activo
        super().__init__(
            f"El documento ya existe con código {codigo}."
        )
