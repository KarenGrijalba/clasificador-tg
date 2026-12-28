import unittest
from unittest.mock import MagicMock, patch

from pydantic import ValidationError

from app.database.repositories.chatbot_repository import buscar_trabajos_chatbot
from app.models.chatbot import ChatbotConsultaRequest
from app.services.chatbot_service import consultar_trabajos


class ChatbotSearchTests(unittest.TestCase):
    def setUp(self):
        patcher = patch(
            "app.services.chatbot_service.listar_nombres_categorias_activas",
            return_value=[],
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_request_allows_empty_query_when_a_filter_is_present(self):
        request = ChatbotConsultaRequest(consulta="  ", anio=2023)

        self.assertEqual(request.consulta, "")
        self.assertEqual(request.anio, 2023)

    def test_request_rejects_empty_query_without_filters(self):
        with self.assertRaisesRegex(ValidationError, "no puede estar vacía"):
            ChatbotConsultaRequest(consulta="  ")

    def test_search_uses_spanish_full_text_and_only_structured_metadata(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.return_value.fetchall.return_value = [
            (15, 42, "TG-3743-0042", "Redes neuronales", "Computación", 2025)
        ]

        with patch(
            "app.database.repositories.chatbot_repository.get_connection",
            return_value=connection,
        ):
            results, total_resultados = buscar_trabajos_chatbot(
                "redes neuronales",
                ["aprendizaje profundo"],
                "Computación",
                2025,
                10,
            )

        query, parameters = connection.execute.call_args.args
        self.assertIn("websearch_to_tsquery('spanish'::regconfig", query)
        self.assertIn("to_tsvector(", query)
        self.assertNotIn("pdf_data", query)
        self.assertNotIn("extracted_text", query)
        self.assertEqual(parameters, (
            "redes neuronales",
            ["aprendizaje profundo"],
            True,
            "Computación",
            "Computación",
            2025,
            2025,
            10,
            0,
        ))
        self.assertEqual(total_resultados, 15)
        self.assertEqual(results, [{
            "id_documento": 42,
            "codigo": "TG-3743-0042",
            "titulo": "Redes neuronales",
            "categoria": "Computación",
            "anio": 2025,
        }])

    def test_repository_returns_total_even_when_requested_page_is_empty(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.return_value.fetchall.return_value = [(15, None, None, None, None, None)]

        with patch(
            "app.database.repositories.chatbot_repository.get_connection",
            return_value=connection,
        ):
            results, total_resultados = buscar_trabajos_chatbot(
                "",
                [],
                None,
                2023,
                10,
                2,
            )

        self.assertEqual(results, [])
        self.assertEqual(total_resultados, 15)
        self.assertEqual(connection.execute.call_args.args[1][-2:], (10, 20))

    def test_repository_rejects_empty_query_and_limit_over_ten(self):
        with self.assertRaisesRegex(ValueError, "no puede estar vacía"):
            buscar_trabajos_chatbot("", [], None, None, 10)

        with patch(
            "app.database.repositories.chatbot_repository.get_connection",
        ) as get_connection:
            connection = get_connection.return_value.__enter__.return_value
            connection.execute.return_value.fetchall.return_value = [
                (0, None, None, None, None, None)
            ]
            buscar_trabajos_chatbot("", [], None, 2023, 10)

        with self.assertRaisesRegex(ValueError, "entre 1 y 10"):
            buscar_trabajos_chatbot("redes", [], None, None, 11)

        with self.assertRaisesRegex(ValueError, "entre 0 y 2"):
            buscar_trabajos_chatbot("redes", [], None, None, 10, 3)

    def test_service_extracts_year_and_removes_generic_request_words(self):
        request = ChatbotConsultaRequest(
            consulta="trabajos de grado publicados en el año 2023"
        )

        with patch(
            "app.services.chatbot_service.buscar_trabajos_chatbot",
            return_value=([], 0),
        ) as search:
            consultar_trabajos(request)

        self.assertEqual(search.call_args.args, ("", [], None, 2023, 10, 0))

    def test_service_passes_empty_query_for_year_only_search(self):
        request = ChatbotConsultaRequest(consulta="", anio=2023)

        with patch(
            "app.services.chatbot_service.buscar_trabajos_chatbot",
            return_value=([], 0),
        ) as search:
            consultar_trabajos(request)

        self.assertEqual(search.call_args.args, ("", [], None, 2023, 10, 0))

    def test_service_preserves_topic_when_extracting_year(self):
        request = ChatbotConsultaRequest(
            consulta=(
                "trabajos de grado sobre redes neuronales "
                "publicados en el año 2023"
            )
        )

        with patch(
            "app.services.chatbot_service.buscar_trabajos_chatbot",
            return_value=([], 0),
        ) as search:
            consultar_trabajos(request)

        self.assertEqual(search.call_args.args, ("redes neuronales", [], None, 2023, 10, 0))

    def test_service_detects_active_category_in_query_and_filters_by_it(self):
        request = ChatbotConsultaRequest(
            consulta="inteligencia artificial sobre redes neuronales"
        )
        row = {
            "id_documento": 42,
            "codigo": "TG-3743-0042",
            "titulo": "Redes neuronales",
            "categoria": "Inteligencia artificial",
            "anio": 2025,
        }

        with patch(
            "app.services.chatbot_service.listar_nombres_categorias_activas",
            return_value=["Computación aplicada", "Inteligencia artificial"],
        ):
            with patch(
                "app.services.chatbot_service.buscar_trabajos_chatbot",
                return_value=([row], 1),
            ) as search:
                consultar_trabajos(request)

        self.assertEqual(
            search.call_args.args,
            ("redes neuronales", [], "Inteligencia artificial", None, 10, 0),
        )

    def test_service_detects_categories_added_to_the_database_dynamically(self):
        request = ChatbotConsultaRequest(
            consulta="ciberseguridad avanzada"
        )

        with patch(
            "app.services.chatbot_service.listar_nombres_categorias_activas",
            return_value=["Ciberseguridad avanzada"],
        ):
            with patch(
                "app.services.chatbot_service.buscar_trabajos_chatbot",
                return_value=([], 0),
            ) as search:
                consultar_trabajos(request)

        self.assertEqual(
            search.call_args.args,
            ("", [], "Ciberseguridad avanzada", None, 10, 0),
        )

    def test_service_preserves_ids_and_caps_request_at_ten(self):
        request = ChatbotConsultaRequest(
            consulta="redes neuronales",
            limite=10,
        )
        row = {
            "id_documento": 42,
            "codigo": "TG-3743-0042",
            "titulo": "Redes neuronales",
            "categoria": "Computación",
            "anio": 2025,
        }

        with patch(
            "app.services.chatbot_service.buscar_trabajos_chatbot",
            return_value=([row], 15),
        ) as search:
            response = consultar_trabajos(request)

        self.assertEqual(response.resultados[0].id_documento, 42)
        self.assertEqual(response.resultados[0].codigo, "TG-3743-0042")
        self.assertEqual(response.total_resultados, 15)
        self.assertTrue(response.hay_mas)
        self.assertTrue(response.puede_mostrar_mas)
        self.assertEqual(search.call_args.args[-2:], (10, 0))

    def test_service_disables_more_pages_after_two_additional_pages(self):
        request = ChatbotConsultaRequest(
            consulta="",
            anio=2023,
            limite=10,
            pagina=2,
        )

        with patch(
            "app.services.chatbot_service.buscar_trabajos_chatbot",
            return_value=([], 37),
        ):
            response = consultar_trabajos(request)

        self.assertTrue(response.hay_mas)
        self.assertFalse(response.puede_mostrar_mas)

    def test_service_only_discloses_total_when_it_is_at_most_thirty(self):
        request = ChatbotConsultaRequest(consulta="inteligencia artificial")

        for total, expected in ((30, 30), (31, None)):
            with self.subTest(total=total):
                with patch(
                    "app.services.chatbot_service.buscar_trabajos_chatbot",
                    return_value=([], total),
                ):
                    response = consultar_trabajos(request)

                self.assertEqual(response.total_resultados, expected)


if __name__ == "__main__":
    unittest.main()
