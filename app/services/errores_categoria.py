"""Errores de dominio relacionados con categorías."""


class CategoriaNoEncontradaError(Exception):
    """La categoría solicitada no existe o no está disponible."""


class CategoriaInactivaError(Exception):
    """La categoría existe, pero está inactiva."""


class CategoriaDuplicadaError(Exception):
    """Ya existe una categoría con el mismo nombre."""


class CategoriaAsignadaError(Exception):
    """No se puede inactivar o eliminar una categoría asignada."""

    def __init__(self, category_id, cantidad_documentos=None):
        self.category_id = category_id
        self.cantidad_documentos = cantidad_documentos
        super().__init__(category_id, cantidad_documentos)
