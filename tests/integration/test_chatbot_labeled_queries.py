"""Evaluación piloto de consultas etiquetadas contra PostgreSQL local."""

import json
from pathlib import Path
import unittest

from local_postgresql import comprobar_conexion_local, get_connection
from app.models.chatbot import ChatbotConsultaRequest
from app.services.chatbot_service import consultar_trabajos


RUTA_CONSULTAS = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "chatbot_query_set_pilot.json"
)


def _codigos_esperados(categoria, anio):
    with get_connection() as connection:
        filas = connection.execute(
            """
            SELECT d.code
            FROM public.documents AS d
            LEFT JOIN public.categories AS categoria_real
              ON categoria_real.id = d.category_id
             AND categoria_real.is_active
            LEFT JOIN public.document_classifications AS dc
              ON dc.document_id = d.id
            LEFT JOIN public.categories AS categoria_predicha
              ON categoria_predicha.id = dc.predicted_category_id
             AND categoria_predicha.is_active
            WHERE d.is_active
              AND d.status = 'processed'
              AND lower(btrim(COALESCE(
                  categoria_real.name,
                  categoria_predicha.name,
                  ''
              ))) = lower(btrim(%s))
              AND d.publication_year = %s
            """,
            (categoria, anio),
        ).fetchall()
    return {fila[0] for fila in filas}


class ChatbotLabeledQueryEvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        comprobar_conexion_local()
        cls.consultas = json.loads(
            RUTA_CONSULTAS.read_text(encoding="utf-8")
        )

    def test_20_consultas_etiquetadas_recuperan_documentos_esperados(self):
        self.assertEqual(len(self.consultas), 20)
        verdaderos_positivos = 0
        documentos_relevantes = 0
        documentos_recuperados = 0
        consultas_exactas = 0
        consultas_sin_resultados = 0

        for caso in self.consultas:
            with self.subTest(consulta=caso["consulta"]):
                esperados = _codigos_esperados(
                    caso["categoria_esperada"],
                    caso["anio_esperado"],
                )
                recuperados = []

                for pagina in range(3):
                    respuesta = consultar_trabajos(
                        ChatbotConsultaRequest(
                            consulta=caso["consulta"],
                            limite=10,
                            pagina=pagina,
                        )
                    )
                    recuperados.extend(
                        trabajo.codigo for trabajo in respuesta.resultados
                    )
                    if not respuesta.hay_mas:
                        break
                else:
                    self.fail("La consulta excedió el máximo de páginas permitido.")

                recuperados_set = set(recuperados)
                coincidencias = esperados & recuperados_set
                verdaderos_positivos += len(coincidencias)
                documentos_relevantes += len(esperados)
                documentos_recuperados += len(recuperados_set)
                consultas_exactas += recuperados_set == esperados
                consultas_sin_resultados += not esperados and not recuperados_set

                self.assertEqual(len(recuperados), len(recuperados_set))
                self.assertEqual(recuperados_set, esperados)

        precision = verdaderos_positivos / documentos_recuperados
        recall = verdaderos_positivos / documentos_relevantes
        tasa_coincidencia = consultas_exactas / len(self.consultas)
        print(
            "Evaluación piloto chatbot: "
            f"{consultas_exactas}/{len(self.consultas)} consultas exactas; "
            f"precision={precision:.3f}; recall={recall:.3f}; "
            f"{consultas_sin_resultados} consultas sin resultados previstas."
        )

        self.assertEqual(consultas_exactas, len(self.consultas))
        self.assertEqual(precision, 1.0)
        self.assertEqual(recall, 1.0)
        self.assertEqual(consultas_sin_resultados, 1)


if __name__ == "__main__":
    unittest.main()
