import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from app.database.repositories import document_classification_repository
from app.services import clasificacion_service, documentos_service
from app.services import document_processing_service
from app.services.entrenamiento_clasificador_service import (
    analizar_umbral_oof,
    crear_manifiesto_particion,
    entrenar_artefacto_final,
)


CATEGORIAS_Y_CONTEOS = (
    ("Software e ingeniería de software", 61),
    ("Computación aplicada", 37),
    ("Inteligencia artificial", 36),
    ("Interacción humano-computador (HCI) y tecnologías IoT", 6),
    ("Sistemas, redes y ciberseguridad", 7),
    ("Procesamiento y administración de datos", 9),
)


def crear_documentos_sinteticos():
    documentos = []
    consecutivo = 1
    for indice_categoria, (categoria, cantidad) in enumerate(
        CATEGORIAS_Y_CONTEOS
    ):
        for numero in range(cantidad):
            documentos.append({
                "codigo_documento": f"TEST-{consecutivo:03}",
                "texto_limpio": (
                    f"tokenclase{indice_categoria} documento {numero} "
                    "texto de prueba"
                ),
                "categoria": categoria,
                "categoria_id": indice_categoria + 1,
            })
            consecutivo += 1
    return documentos


class PruebasClasificacion(unittest.TestCase):
    def test_falla_el_procesamiento_si_no_se_puede_guardar_clasificacion(self):
        resultado_extraccion = {
            "exito": True,
            "texto_limpio": "texto",
            "palabras_clave": [],
        }
        with (
            patch.object(
                document_processing_service,
                "actualizar_estado_documento",
            ),
            patch.object(
                document_processing_service,
                "extraer_texto_pdf",
                return_value=resultado_extraccion,
            ),
            patch.object(
                document_processing_service,
                "guardar_resultado_extraccion",
            ),
            patch.object(
                document_processing_service,
                "clasificar_y_guardar_documento",
                side_effect=RuntimeError("No se pudo persistir la predicción"),
            ),
        ):
            resultado = document_processing_service.procesar_etapas_documento(
                "TG-3743-0001",
                b"pdf",
            )

        self.assertFalse(resultado["exito"])
        self.assertEqual(resultado["etapa_fallida"], "clasificacion")

    def test_particion_reserva_siete_y_deja_149_para_entrenamiento(self):
        documentos = crear_documentos_sinteticos()
        documento_excluido = next(
            documento
            for documento in documentos
            if documento["categoria"] == "Computación aplicada"
        )
        documento_excluido["codigo_documento"] = "TG-3743-0075"

        manifiesto = crear_manifiesto_particion(documentos, semilla=42)

        reservados = manifiesto["documentos_reservados"]
        codigos_reservados = {
            documento["codigo_documento"] for documento in reservados
        }
        self.assertEqual(len(codigos_reservados), 7)
        self.assertEqual(manifiesto["conteo_entrenamiento"], 149)
        self.assertEqual(
            {documento["categoria"] for documento in reservados},
            {
                "Software e ingeniería de software",
                "Computación aplicada",
                "Inteligencia artificial",
            },
        )
        self.assertFalse(
            codigos_reservados
            & set(manifiesto["documentos_entrenamiento"])
        )
        self.assertIn(
            "TG-3743-0075",
            manifiesto["codigos_excluidos_reserva"],
        )
        self.assertNotIn("TG-3743-0075", codigos_reservados)
        self.assertIn(
            "TG-3743-0075",
            manifiesto["documentos_entrenamiento"],
        )

    def test_umbral_usa_salida_oof_para_los_156_documentos(self):
        documentos = crear_documentos_sinteticos()
        manifiesto = crear_manifiesto_particion(documentos, semilla=42)

        analisis = analizar_umbral_oof(
            documentos,
            manifiesto,
            semillas=(42, 123),
            umbrales=(0.5, 0.7),
        )

        codigos_esperados = set(manifiesto["documentos_analisis"])
        self.assertEqual(analisis["documentos_evaluados"], 156)
        self.assertEqual(
            analisis["configuracion"]["codigos_reservados_incluidos_en_oof"],
            sorted(
                item["codigo_documento"]
                for item in manifiesto["documentos_reservados"]
            ),
        )
        self.assertEqual(len(analisis["metricas_promedio_por_umbral"]), 2)
        for resultado in analisis["resultados_por_semilla"]:
            self.assertEqual(set(resultado["codigos_oof"]), codigos_esperados)
            self.assertEqual(len(resultado["documentos_oof"]), 156)

    def test_entrenamiento_final_persiste_149_codigos_sin_reservados(self):
        documentos = crear_documentos_sinteticos()
        manifiesto = crear_manifiesto_particion(documentos, semilla=42)
        codigos_reservados = {
            item["codigo_documento"]
            for item in manifiesto["documentos_reservados"]
        }

        with tempfile.TemporaryDirectory() as directorio:
            ruta = Path(directorio) / "modelo.joblib"
            resultado = entrenar_artefacto_final(
                documentos,
                manifiesto,
                umbral_revision=0.7,
                ruta_artefacto=ruta,
            )

        codigos_entrenamiento = set(
            resultado["metadata"]["training_codes"]
        )
        self.assertEqual(len(codigos_entrenamiento), 149)
        self.assertFalse(codigos_entrenamiento & codigos_reservados)
        self.assertEqual(
            resultado["metadata"]["reserved_codes"],
            sorted(codigos_reservados),
        )
        self.assertEqual(len(resultado["muestra_verificada"]), 3)

    def test_confianza_es_la_probabilidad_de_la_categoria_predicha(self):
        modelo = Mock()
        modelo.classes_ = ["Computación aplicada", "Inteligencia artificial"]
        modelo.predict_proba.return_value = [[0.23, 0.77]]
        metadata = {
            "model_name": "linear_svc_tfidf_sigmoid",
            "configuration": {"classifier": {"C": 2.0}},
            "review_threshold": 0.8,
            "artifact_sha256": "a" * 64,
            "category_mapping": {
                "Computación aplicada": 1,
                "Inteligencia artificial": 2,
            },
        }

        with (
            patch.object(
                clasificacion_service,
                "cargar_artefacto_produccion",
                return_value=(modelo, metadata),
            ),
            patch.object(
                clasificacion_service,
                "guardar_prediccion_documento",
            ) as guardar,
        ):
            resultado = clasificacion_service.clasificar_y_guardar_documento(
                "TG-3743-0001",
                "texto limpio",
            )

        self.assertEqual(
            resultado["categoria_predicha"],
            "Inteligencia artificial",
        )
        self.assertEqual(resultado["confianza"], 0.77)
        self.assertTrue(resultado["sugerencia_revision"])
        self.assertEqual(
            guardar.call_args.kwargs["confidence"],
            resultado["probabilidades"][resultado["categoria_predicha"]],
        )

    def test_guardar_prediccion_actualiza_solo_la_prediccion_del_documento(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.side_effect = [
            MagicMock(fetchone=Mock(return_value=(12,))),
            MagicMock(fetchone=Mock(return_value=(4,))),
            MagicMock(fetchone=Mock(return_value=("2026-11-20T00:00:00Z",))),
        ]

        with patch.object(
            document_classification_repository,
            "get_connection",
            return_value=connection,
        ):
            document_classification_repository.guardar_prediccion_documento(
                codigo="TG-3743-0001",
                categoria_predicha_id=2,
                model_name="linear_svc_tfidf_sigmoid",
                model_parameters={},
                scores_by_category={"Inteligencia artificial": 0.8},
                confidence=0.8,
                review_threshold=0.7,
            )

        sentencias = [
            llamada.args[0]
            for llamada in connection.execute.call_args_list
        ]
        sentencia_upsert = sentencias[-1]
        self.assertIn("INSERT INTO public.document_classifications", sentencia_upsert)
        self.assertIn("ON CONFLICT (document_id) DO UPDATE", sentencia_upsert)
        self.assertFalse(any(
            "UPDATE public.documents" in sentencia
            for sentencia in sentencias
        ))

    def test_vista_consultor_prefiere_real_y_usa_predicha_si_no_hay_real(self):
        documento = {
            "codigo": "TG-3743-0001",
            "activo": True,
            "categoria_id": 3,
            "categoria_nombre": "Computación aplicada",
            "categoria_predicha_id": 4,
            "categoria_predicha_nombre": "Inteligencia artificial",
            "confianza": 0.4,
            "umbral_revision": 0.7,
        }

        administrador = documentos_service._agregar_url_pdf(
            documento,
            "administrador",
        )
        consultor = documentos_service._agregar_url_pdf(
            documento,
            "consultor",
        )
        consultor_sin_real = documentos_service._agregar_url_pdf(
            {**documento, "categoria_id": None, "categoria_nombre": None},
            "consultor",
        )

        self.assertEqual(administrador["categoria_id"], 3)
        self.assertEqual(administrador["categoria_predicha_id"], 4)
        self.assertTrue(administrador["sugerencia_revision"])
        self.assertEqual(consultor["categoria_id"], 3)
        self.assertNotIn("confianza", consultor)
        self.assertNotIn("categoria_predicha_id", consultor)
        self.assertEqual(consultor_sin_real["categoria_id"], 4)
        self.assertEqual(
            consultor_sin_real["categoria_nombre"],
            "Inteligencia artificial",
        )


if __name__ == "__main__":
    unittest.main()
