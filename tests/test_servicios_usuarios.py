import unittest
from unittest.mock import patch

from app.services import usuarios_service


class PruebasServicioUsuarios(unittest.TestCase):
    def test_actualizacion_normaliza_correo_y_guarda_hash_de_contrasena(self):
        usuario = {
            "id": 12,
            "nombre": "Consultor",
            "correo": "persona@correounivalle.edu.co",
            "rol": "consultor",
            "activo": True,
        }
        with (
            patch.object(
                usuarios_service,
                "hash_password",
                return_value="hash-seguro",
            ) as hash_password,
            patch.object(
                usuarios_service,
                "actualizar_usuario",
                return_value=usuario,
            ) as actualizar,
        ):
            resultado = usuarios_service.actualizar_usuario_service(
                12,
                {
                    "correo": "  PERSONA@CORREOUNIVALLE.EDU.CO ",
                    "contrasena": "nueva-clave-segura",
                },
            )

        hash_password.assert_called_once_with("nueva-clave-segura")
        actualizar.assert_called_once_with(
            12,
            {
                "correo": "persona@correounivalle.edu.co",
                "password_hash": "hash-seguro",
            },
        )
        self.assertEqual(resultado, usuario)


if __name__ == "__main__":
    unittest.main()
