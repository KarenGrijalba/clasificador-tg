"""Pruebas de lectura de repositorios contra PostgreSQL local."""

import unittest
from uuid import uuid4

from local_postgresql import comprobar_conexion_local
from app.database.repositories.categoria_repository import (
    listar_categorias_activas,
)
from app.database.repositories.chatbot_repository import (
    buscar_trabajos_chatbot,
)
from app.database.repositories.documento_repository import (
    obtener_pdf_documento,
)


class PostgreSQLLocalIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        comprobar_conexion_local()

    def test_lista_categorias_activas_desde_postgresql(self):
        categorias = listar_categorias_activas()

        self.assertIsInstance(categorias, list)
        for categoria in categorias:
            with self.subTest(categoria_id=categoria["id"]):
                self.assertIsInstance(categoria["nombre"], str)
                self.assertIsInstance(categoria["activo"], bool)
                self.assertIsInstance(categoria["cantidad_documentos"], int)

    def test_busca_trabajos_con_busqueda_de_texto_completo(self):
        termino = f"integracion{uuid4().hex}"

        trabajos, total = buscar_trabajos_chatbot(
            termino,
            [],
            None,
            None,
            10,
        )

        self.assertIsInstance(trabajos, list)
        self.assertIsInstance(total, int)
        self.assertGreaterEqual(total, len(trabajos))
        self.assertLessEqual(len(trabajos), 10)
        for trabajo in trabajos:
            self.assertEqual(
                set(trabajo),
                {"id_documento", "codigo", "titulo", "categoria", "anio"},
            )

    def test_consulta_pdf_inexistente_sin_modificar_registros(self):
        codigo = f"ITG-{uuid4().hex[:24]}"

        self.assertIsNone(obtener_pdf_documento(codigo))


if __name__ == "__main__":
    unittest.main()
