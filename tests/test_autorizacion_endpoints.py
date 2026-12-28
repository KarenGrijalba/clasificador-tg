import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-secret-key-with-at-least-32-bytes",
)

from fastapi.testclient import TestClient

from app.api.deps import administrador_requerido, usuario_actual
from app.database.repositories import documento_repository
from app.main import app


class PruebasAutorizacionEndpoints(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_endpoints_de_negocio_requieren_sesion(self):
        endpoints = [
            ("get", "/"),
            ("post", "/documentos"),
            ("get", "/documentos"),
            ("get", "/documentos/TG-3743-0001"),
            ("get", "/documentos/TG-3743-0001/pdf"),
            ("get", "/admin/documentos"),
            ("get", "/categorias/activas"),
            ("get", "/usuarios"),
            ("get", "/auth/me"),
            ("post", "/auth/logout"),
        ]

        for metodo, ruta in endpoints:
            with self.subTest(metodo=metodo, ruta=ruta):
                response = getattr(self.client, metodo)(ruta)
                self.assertEqual(response.status_code, 401)

    def test_rutas_admin_de_documentos_rechazan_a_consultores(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 8,
            "rol": "consultor",
            "activo": True,
        }

        response = self.client.get("/admin/documentos")

        self.assertEqual(response.status_code, 403)

    def test_consultores_no_pueden_modificar_documentos(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 8,
            "rol": "consultor",
            "activo": True,
        }
        respuestas = [
            self.client.post(
                "/documentos",
                files={"archivo": ("documento.pdf", b"%PDF-1.4", "application/pdf")},
            ),
            self.client.patch(
                "/documentos/TG-3743-0001",
                json={"titulo": "Título actualizado"},
            ),
            self.client.delete("/documentos/TG-3743-0001/inactivar"),
            self.client.post("/documentos/TG-3743-0001/reactivar"),
            self.client.post("/documentos/TG-3743-0001/reprocesar"),
        ]

        self.assertTrue(
            all(response.status_code == 403 for response in respuestas)
        )

    def test_borrados_definitivos_solo_estan_disponibles_en_desarrollo(self):
        administrador = {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }
        app.dependency_overrides[usuario_actual] = lambda: administrador
        app.dependency_overrides[administrador_requerido] = lambda: administrador

        with patch("app.api.deps.es_entorno_desarrollo", return_value=False):
            documento = self.client.delete("/documentos/TG-3743-0001")
            categoria = self.client.delete("/categorias/3")

        self.assertEqual(documento.status_code, 403)
        self.assertEqual(categoria.status_code, 403)

    def test_listado_y_busqueda_de_documentos_ordenan_por_codigo_ascendente(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.side_effect = [
            MagicMock(fetchone=MagicMock(return_value=(0,))),
            MagicMock(fetchall=MagicMock(return_value=[])),
        ]

        with patch.object(
            documento_repository,
            "get_connection",
            return_value=connection,
        ):
            documento_repository.buscar_documentos_activos(None, 20, 0)

        query = connection.execute.call_args_list[1].args[0]
        self.assertIn("ORDER BY d.code ASC, d.id ASC", query)


if __name__ == "__main__":
    unittest.main()
