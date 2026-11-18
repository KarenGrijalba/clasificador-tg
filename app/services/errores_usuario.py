"""Errores de dominio relacionados con usuarios."""


class CorreoUsuarioDuplicadoError(Exception):
    """El correo institucional ya está registrado."""


class UsuarioNoEncontradoError(Exception):
    """El usuario solicitado no existe o no está disponible."""


class CredencialesInvalidasError(Exception):
    """El correo o la contraseña no son válidos."""


class TokenAccesoInvalidoError(Exception):
    """El token de acceso no es válido o expiró."""
