import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-secret-key-with-at-least-32-bytes",
)

from fastapi.testclient import TestClient

from app.api.deps import administrador_requerido, usuario_actual
from app.api.routers import categorias, documentos, usuarios
from app.database.repositories import (
    categoria_repository,
    documento_repository,
    usuario_repository,
)
from app.main import app


class PruebasFiltrosDeEstado(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.administrador = {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }
        app.dependency_overrides[usuario_actual] = lambda: self.administrador
        app.dependency_overrides[administrador_requerido] = (
            lambda: self.administrador
        )

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_busqueda_admin_documentos_pasa_categoria_y_estado(self):
        with patch.object(
            documentos,
            "buscar_documentos_admin_service",
            return_value={
                "total": 0,
                "pagina": 1,
                "por_pagina": 20,
                "documentos": [],
            },
        ) as buscar:
            response = self.client.get(
                "/admin/documentos/buscar"
                "?q=salud&categoria_id=5&activo=false"
            )

        self.assertEqual(response.status_code, 200)
        buscar.assert_called_once_with("salud", 1, 20, 5, False)

    def test_listado_admin_puede_ordenarse_por_fecha_de_carga(self):
        with patch.object(
            documentos,
            "listar_documentos_admin_service",
            return_value={
                "total": 0,
                "pagina": 1,
                "por_pagina": 5,
                "documentos": [],
            },
        ) as listar:
            response = self.client.get(
                "/admin/documentos?pagina=1&por_pagina=5&orden=fecha_carga"
            )

        self.assertEqual(response.status_code, 200)
        listar.assert_called_once_with(1, 5, None, None, True)

    def test_iniciar_carga_registra_documentos_y_agrega_trabajo_en_segundo_plano(self):
        codigo = "TG-3743-0001"
        with (
            patch.object(
                documentos,
                "registrar_lote_documentos",
                return_value=(
                    [{
                        "archivo": "trabajo.pdf",
                        "exito": False,
                        "aceptado": True,
                        "id_documento": codigo,
                    }],
                    [(codigo, "trabajo.pdf", b"pdf")],
                ),
            ),
            patch.object(documentos, "procesar_documentos_registrados") as procesar,
        ):
            response = self.client.post(
                "/documentos/cargas",
                files=[("archivo", ("trabajo.pdf", b"pdf", "application/pdf"))],
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["aceptados"], 1)
        self.assertEqual(response.json()["resultados"][0]["id_documento"], codigo)
        procesar.assert_called_once_with([codigo])

    def test_consultar_estado_de_documentos_pasa_los_codigos_al_repositorio(self):
        estados = [{
            "codigo": "TG-3743-0001",
            "estado": "processing",
            "etapa_procesamiento": "extraccion",
            "error_procesamiento": None,
        }]
        with patch(
            "app.api.routers.documentos.obtener_estados_procesamiento_documentos",
            return_value=estados,
        ) as consultar:
            response = self.client.get(
                "/admin/documentos/estado-procesamiento"
                "?codigos=TG-3743-0001&codigos=TG-3743-0002"
            )

        self.assertEqual(response.status_code, 200)
        consultar.assert_called_once_with(["TG-3743-0001", "TG-3743-0002"])
        self.assertEqual(response.json()[0]["estado"], "processing")

    def test_filtro_estado_de_documentos_no_es_accesible_a_consultores(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 8,
            "rol": "consultor",
            "activo": True,
        }
        app.dependency_overrides.pop(administrador_requerido)

        response = self.client.get(
            "/admin/documentos/buscar?q=salud&activo=false"
        )

        self.assertEqual(response.status_code, 403)

    def test_busqueda_categorias_pasa_el_estado(self):
        with patch.object(
            categorias,
            "listar_categorias_service",
            return_value={
                "total": 0,
                "pagina": 1,
                "por_pagina": 20,
                "categorias": [],
            },
        ) as listar:
            response = self.client.get("/categorias?activo=false")

        self.assertEqual(response.status_code, 200)
        listar.assert_called_once_with(None, True, 1, 20, False)

    def test_busqueda_usuarios_pasa_el_estado(self):
        with patch.object(
            usuarios,
            "listar_usuarios_service",
            return_value={
                "total": 0,
                "pagina": 1,
                "por_pagina": 20,
                "usuarios": [],
            },
        ) as listar:
            response = self.client.get("/usuarios?activo=false")

        self.assertEqual(response.status_code, 200)
        listar.assert_called_once_with(None, True, 1, 20, False)

    def test_repositorios_aplican_estado_inactivo_en_busquedas(self):
        casos = [
            (
                documento_repository,
                "buscar_documentos_admin",
                ("salud", 20, 0, 5, False),
            ),
            (
                categoria_repository,
                "listar_categorias",
                (None, True, 20, 0, False),
            ),
            (
                usuario_repository,
                "listar_usuarios",
                (None, True, 20, 0, False),
            ),
        ]

        for repositorio, funcion, argumentos in casos:
            with self.subTest(repositorio=repositorio.__name__):
                connection = MagicMock()
                connection.__enter__.return_value = connection
                connection.execute.side_effect = [
                    MagicMock(fetchone=MagicMock(return_value=(0,))),
                    MagicMock(fetchall=MagicMock(return_value=[])),
                ]
                with patch.object(
                    repositorio,
                    "get_connection",
                    return_value=connection,
                ):
                    getattr(repositorio, funcion)(*argumentos)

                consulta = connection.execute.call_args_list[0]
                self.assertIn("is_active = %s", consulta.args[0])
                self.assertIn(False, consulta.args[1])

    def test_busqueda_documentos_filtra_por_categoria_efectiva(self):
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
            documento_repository.buscar_documentos_activos(
                None,
                20,
                0,
                5,
            )

        for consulta in connection.execute.call_args_list:
            self.assertIn(
                "COALESCE(d.category_id, dc.predicted_category_id)",
                consulta.args[0],
            )


if __name__ == "__main__":
    unittest.main()
