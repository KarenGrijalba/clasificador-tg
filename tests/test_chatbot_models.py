import unittest

from pydantic import ValidationError

from app.models.chatbot import (
    ChatbotConsultaRequest,
    ChatbotConsultaResponse,
    ChatbotTrabajoResponse,
)


class ChatbotModelsTests(unittest.TestCase):
    def test_request_defaults_to_ten_results_and_trims_filters(self):
        request = ChatbotConsultaRequest(
            consulta="  inteligencia artificial  ",
            categoria="  Computación aplicada ",
            palabras_clave=["  aprendizaje automático  "],
        )

        self.assertEqual(request.consulta, "inteligencia artificial")
        self.assertEqual(request.categoria, "Computación aplicada")
        self.assertEqual(request.palabras_clave, ["aprendizaje automático"])
        self.assertEqual(request.limite, 10)
        self.assertEqual(request.pagina, 0)

    def test_request_rejects_empty_or_oversized_query(self):
        for consulta in ("   ", "a" * 1001):
            with self.subTest(consulta_length=len(consulta)):
                with self.assertRaises(ValidationError):
                    ChatbotConsultaRequest(consulta=consulta)

    def test_request_rejects_limits_above_ten_and_unknown_fields(self):
        with self.assertRaises(ValidationError):
            ChatbotConsultaRequest(consulta="redes", limite=11)

        with self.assertRaises(ValidationError):
            ChatbotConsultaRequest(consulta="redes", pagina=3)

        with self.assertRaises(ValidationError):
            ChatbotConsultaRequest(
                consulta="redes",
                eliminar_documentos=True,
            )

    def test_request_rejects_invalid_year_and_empty_keywords(self):
        with self.assertRaises(ValidationError):
            ChatbotConsultaRequest(consulta="redes", anio=32768)

        with self.assertRaises(ValidationError):
            ChatbotConsultaRequest(consulta="redes", palabras_clave=["  "])

    def test_response_preserves_source_id_and_rejects_more_than_ten_results(self):
        work = ChatbotTrabajoResponse(
            id_documento=42,
            codigo="TG-3743-0042",
            titulo="Búsqueda semántica",
            categoria="Inteligencia artificial",
            anio=2025,
        )
        response = ChatbotConsultaResponse(
            resultados=[work],
            total_resultados=1,
            pagina=0,
            hay_mas=False,
            puede_mostrar_mas=False,
        )

        self.assertEqual(response.resultados[0].id_documento, 42)
        self.assertEqual(response.resultados[0].codigo, "TG-3743-0042")

        with self.assertRaises(ValidationError):
            ChatbotConsultaResponse(
                resultados=[work] * 11,
                total_resultados=11,
                pagina=0,
                hay_mas=False,
                puede_mostrar_mas=False,
            )


if __name__ == "__main__":
    unittest.main()
