import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-secret-key-with-at-least-32-bytes",
)

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.deps import administrador_requerido, usuario_actual
from app.api.routers import autenticacion, usuarios
from app.core.security import (
    create_access_token,
    hash_password,
    read_access_token,
    read_access_token_claims,
    verify_password,
)
from app.database.repositories import usuario_repository
from app.main import app
from app.models.usuario import RegistroUsuarioRequest
from app.services import autenticacion_service


class PruebasUsuarios(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_registro_exige_correo_institucional(self):
        usuario = RegistroUsuarioRequest(
            nombre="Consultor",
            correo="persona@correounivalle.edu.co",
            contrasena=" una-clave-segura ",
        )
        self.assertEqual(usuario.correo, "persona@correounivalle.edu.co")
        self.assertEqual(usuario.contrasena, " una-clave-segura ")

        with self.assertRaises(ValidationError):
            RegistroUsuarioRequest(
                nombre="Consultor",
                correo="persona@example.com",
                contrasena="una-clave-segura",
            )

    def test_hash_de_contrasena_no_guarda_el_texto_original(self):
        password_hash = hash_password("una-clave-segura")

        self.assertNotEqual(password_hash, "una-clave-segura")
        self.assertTrue(verify_password("una-clave-segura", password_hash))
        self.assertFalse(verify_password("otra-clave", password_hash))

    def test_token_jwt_se_firma_y_se_verifica(self):
        token = create_access_token(23)

        self.assertEqual(read_access_token(token), 23)
        self.assertIsNone(read_access_token("token-invalido"))

    def test_registro_publico_rechaza_el_campo_rol(self):
        usuario = {
            "id": 8,
            "nombre": "Consultor",
            "correo": "persona@correounivalle.edu.co",
            "rol": "consultor",
            "activo": True,
            "fecha_creacion": "2026-01-01T00:00:00+00:00",
            "fecha_actualizacion": "2026-01-01T00:00:00+00:00",
        }
        with patch.object(
            autenticacion,
            "registrar_usuario_service",
            return_value=usuario,
        ) as registrar:
            intento_de_escalar = self.client.post(
                "/usuarios/registro",
                json={
                    "nombre": "Consultor",
                    "correo": "persona@correounivalle.edu.co",
                    "contrase\u00f1a": "una-clave-segura",
                    "rol": "administrador",
                },
            )
            self.assertEqual(intento_de_escalar.status_code, 422)
            registrar.assert_not_called()

            response = self.client.post(
                "/usuarios/registro",
                json={
                    "nombre": "Consultor",
                    "correo": "persona@correounivalle.edu.co",
                    "contrase\u00f1a": "una-clave-segura",
                },
            )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["rol"], "consultor")
        self.assertNotIn("password_hash", response.json())
        registrar.assert_called_once_with(
            "Consultor",
            "persona@correounivalle.edu.co",
            "una-clave-segura",
        )

    def test_usuario_puede_actualizar_sus_datos_sin_cambiar_su_rol(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 23,
            "nombre": "Consultor",
            "correo": "persona@correounivalle.edu.co",
            "rol": "consultor",
            "activo": True,
            "fecha_creacion": "2026-01-01T00:00:00+00:00",
            "fecha_actualizacion": "2026-01-01T00:00:00+00:00",
        }
        actualizado = {
            **app.dependency_overrides[usuario_actual](),
            "nombre": "Nombre actualizado",
        }
        with patch.object(
            autenticacion,
            "actualizar_usuario_service",
            return_value=actualizado,
        ) as actualizar:
            response = self.client.patch(
                "/auth/me",
                json={"nombre": "Nombre actualizado"},
            )
            intento_cambiar_rol = self.client.patch(
                "/auth/me",
                json={"rol": "administrador"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["nombre"], "Nombre actualizado")
        self.assertEqual(intento_cambiar_rol.status_code, 422)
        actualizar.assert_called_once_with(23, {"nombre": "Nombre actualizado"})

    def test_crud_admin_requiere_token(self):
        response = self.client.get("/usuarios")

        self.assertEqual(response.status_code, 401)

    def test_usuario_consultor_no_puede_administrar_usuarios(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 8,
            "rol": "consultor",
            "activo": True,
        }

        response = self.client.get("/usuarios")

        self.assertEqual(response.status_code, 403)

    def test_admin_no_puede_inactivar_su_propia_cuenta(self):
        app.dependency_overrides[administrador_requerido] = lambda: {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }

        response = self.client.delete("/usuarios/7")

        self.assertEqual(response.status_code, 409)

    def test_admin_puede_reactivar_un_usuario(self):
        app.dependency_overrides[administrador_requerido] = lambda: {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }
        with patch.object(
            usuarios,
            "reactivar_usuario_service",
            return_value={
                "id": 8,
                "activo": True,
                "cambio": True,
                "mensaje": "Usuario reactivado.",
            },
        ) as reactivar:
            response = self.client.post("/usuarios/8/reactivar")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["activo"])
        reactivar.assert_called_once_with(8)

    def test_repositorio_reactiva_un_usuario_inactivo(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.side_effect = [
            MagicMock(fetchone=MagicMock(return_value=(False,))),
            MagicMock(
                fetchone=MagicMock(
                    return_value=(
                        8,
                        "Consultor",
                        "persona@correounivalle.edu.co",
                        "consultor",
                        True,
                        None,
                        None,
                    )
                )
            ),
        ]
        with patch.object(
            usuario_repository,
            "get_connection",
            return_value=connection,
        ):
            usuario = usuario_repository.cambiar_estado_usuario(8, True)

        self.assertTrue(usuario["activo"])
        self.assertTrue(usuario["cambio"])
        self.assertEqual(connection.execute.call_args_list[1].args[1], (True, 8))

    def test_logout_revoca_el_token_actual(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 23,
            "rol": "consultor",
            "activo": True,
        }
        with patch.object(
            autenticacion,
            "cerrar_sesion_service",
            return_value={"mensaje": "Sesión cerrada correctamente."},
        ) as cerrar:
            response = self.client.post(
                "/auth/logout",
                headers={"Authorization": "Bearer token-de-prueba"},
            )

        self.assertEqual(response.status_code, 200)
        cerrar.assert_called_once_with("token-de-prueba")

    def test_servicio_de_logout_revoca_jti_y_bloquea_el_token(self):
        token = create_access_token(23)
        claims = read_access_token_claims(token)
        self.assertIsNotNone(claims)

        with (
            patch.object(autenticacion_service, "revocar_access_token") as revocar,
            patch.object(
                autenticacion_service,
                "access_token_revocado",
                return_value=True,
            ),
        ):
            autenticacion_service.cerrar_sesion_service(token)
            self.assertIsNone(
                autenticacion_service.obtener_id_desde_token(token)
            )

        revocar.assert_called_once_with(claims.token_id, claims.expires_at)


if __name__ == "__main__":
    unittest.main()
