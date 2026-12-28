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
from app.api.routers import categorias, documentos
from app.database.repositories import categoria_repository
from app.main import app
from app.models.categoria import DatosCategoriaRequest
from app.services import categorias_service
from app.services.errores_categoria import CategoriaAsignadaError


class PruebasCategorias(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_categoria_exige_nombre_y_descripcion_no_vacios(self):
        categoria = DatosCategoriaRequest(
            nombre="  Salud  ",
            descripcion="  Área de ciencias de la salud  ",
        )
        self.assertEqual(categoria.nombre, "Salud")
        self.assertEqual(categoria.descripcion, "Área de ciencias de la salud")

        with self.assertRaises(ValidationError):
            DatosCategoriaRequest(nombre="   ", descripcion="Descripción")

    def test_listado_publico_devuelve_solo_categorias_activas(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 8,
            "rol": "consultor",
            "activo": True,
        }
        with patch.object(
            categorias,
            "listar_categorias_activas_service",
            return_value=[{
                "id": 3,
                "nombre": "Salud",
                "descripcion": "Área de ciencias de la salud",
                "cantidad_documentos": 5,
            }],
        ):
            response = self.client.get("/categorias/activas")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["id"], 3)
        self.assertEqual(response.json()[0]["cantidad_documentos"], 5)

    def test_consultas_administrativas_incluyen_cantidad_de_documentos(self):
        app.dependency_overrides[administrador_requerido] = lambda: {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }
        categoria = {
            "id": 3,
            "nombre": "Salud",
            "descripcion": "Área de ciencias de la salud",
            "activo": True,
            "fecha_creacion": "2026-01-01T00:00:00+00:00",
            "fecha_actualizacion": "2026-01-01T00:00:00+00:00",
            "cantidad_documentos": 5,
        }
        with patch.object(
            categorias,
            "listar_categorias_service",
            return_value={
                "total": 1,
                "pagina": 1,
                "por_pagina": 20,
                "categorias": [categoria],
            },
        ):
            listado = self.client.get("/categorias")
        with patch.object(
            categorias,
            "obtener_categoria_service",
            return_value=categoria,
        ):
            detalle = self.client.get("/categorias/3")

        self.assertEqual(listado.status_code, 200)
        self.assertEqual(
            listado.json()["categorias"][0]["cantidad_documentos"],
            5,
        )
        self.assertEqual(detalle.status_code, 200)
        self.assertEqual(detalle.json()["cantidad_documentos"], 5)

    def test_repositorio_calcula_documentos_asignados_a_categoria(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.return_value.fetchall.return_value = [
            (3, "Salud", "Descripción", True, None, None, 5),
        ]
        with patch.object(
            categoria_repository,
            "get_connection",
            return_value=connection,
        ):
            categorias_activas = categoria_repository.listar_categorias_activas()

        self.assertEqual(categorias_activas[0]["cantidad_documentos"], 5)
        query = connection.execute.call_args.args[0]
        self.assertIn("SELECT COUNT(*)", query)
        self.assertIn(
            "COALESCE(d.category_id, dc.predicted_category_id)",
            query,
        )

    def test_crud_de_categorias_requiere_administrador(self):
        response = self.client.get("/categorias")

        self.assertEqual(response.status_code, 401)

    def test_borrado_definitivo_de_categoria_asignada_responde_409(self):
        app.dependency_overrides[administrador_requerido] = lambda: {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }
        with (
            patch("app.api.deps.es_entorno_desarrollo", return_value=True),
            patch.object(
                categorias,
                "eliminar_categoria_service",
                side_effect=CategoriaAsignadaError(3),
            ),
        ):
            response = self.client.delete("/categorias/3")

        self.assertEqual(response.status_code, 409)

    def test_inactivar_categoria_asignada_responde_409(self):
        app.dependency_overrides[administrador_requerido] = lambda: {
            "id": 7,
            "rol": "administrador",
            "activo": True,
        }
        with patch.object(
            categorias,
            "inactivar_categoria_service",
            side_effect=CategoriaAsignadaError(3, 5),
        ):
            response = self.client.delete("/categorias/3/inactivar")

        self.assertEqual(response.status_code, 409)
        self.assertIn("5 documentos asignados", response.json()["detail"])

    def test_repositorio_impide_inactivar_categoria_con_documentos(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.side_effect = [
            MagicMock(
                fetchone=MagicMock(
                    return_value=(3, "Salud", "Descripción", True, None, None, 5)
                )
            ),
            MagicMock(fetchone=MagicMock(return_value=(5,))),
        ]
        with patch.object(
            categoria_repository,
            "get_connection",
            return_value=connection,
        ):
            categoria = categoria_repository.cambiar_estado_categoria(3, False)

        self.assertTrue(categoria["bloqueada_por_documentos"])
        self.assertEqual(categoria["cantidad_documentos"], 5)
        self.assertEqual(connection.execute.call_count, 2)

    def test_funcion_para_clasificacion_solo_entrega_categorias_activas(self):
        with patch.object(
            categorias_service,
            "listar_categorias_activas",
            return_value=[{
                "id": 3,
                "nombre": "Salud",
                "descripcion": "Área de ciencias de la salud",
                "activo": True,
            }],
        ):
            resultado = (
                categorias_service
                .obtener_categorias_activas_para_clasificacion()
            )

        self.assertEqual(resultado, [{"id": 3, "nombre": "Salud"}])


    def test_busqueda_de_documentos_pasa_la_categoria_seleccionada(self):
        app.dependency_overrides[usuario_actual] = lambda: {
            "id": 8,
            "rol": "consultor",
            "activo": True,
        }
        with patch.object(
            documentos,
            "buscar_documentos_service",
            return_value={
                "total": 0,
                "pagina": 1,
                "por_pagina": 20,
                "documentos": [],
            },
        ) as buscar:
            response = self.client.get(
                "/documentos?categoria_id=3&q=salud"
            )

        self.assertEqual(response.status_code, 200)
        buscar.assert_called_once_with("salud", 1, 20, 3)

    def test_asignar_categoria_a_documento_requiere_administrador(self):
        response = self.client.patch(
            "/documentos/TG-3743-0001/categoria",
            json={"categoria_id": 3},
        )

        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
