import unittest
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

from app.api.routers import documentos
from app.database.repositories import documento_repository
from app.services import carga_service, document_processing_service


class PruebasReprocesamiento(unittest.TestCase):
    def test_metadata_extraida_pasa_fecha_y_preserva_resumen_existente(self):
        with patch.object(
            carga_service,
            "actualizar_metadatos_documento",
        ) as actualizar:
            carga_service.actualizar_metadata_documento(
                "TG-3743-0125",
                "Título extraído",
                ["Autora de prueba"],
                2025,
                ["clasificación"],
            )

        actualizar.assert_called_once()
        argumentos = actualizar.call_args.kwargs
        self.assertEqual(argumentos["code"], "TG-3743-0125")
        self.assertEqual(argumentos["title"], "Título extraído")
        self.assertIsNone(argumentos["summary"])
        self.assertEqual(argumentos["authors"], ["Autora de prueba"])
        self.assertEqual(argumentos["year"], 2025)
        self.assertEqual(argumentos["keywords"], ["clasificación"])
        self.assertTrue(argumentos["updated_at"])
        self.assertTrue(argumentos["preservar_resumen"])

    def test_reprocesamiento_actualiza_derivados_y_guarda_prediccion(self):
        codigo = "TG-3743-0125"
        texto_limpio = "texto limpio actualizado"
        resultado_extraccion = {
            "exito": True,
            "texto_crudo": "texto crudo actualizado",
            "texto_limpio": texto_limpio,
            "palabras_clave": ["actualizado"],
        }
        clasificacion = {
            "categoria_predicha": "Computación aplicada",
            "confianza": 0.8,
        }
        datos_pln = {"id_documento": codigo, "tokens_filtrados": ["texto"]}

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
            ) as guardar_extraccion,
            patch.object(
                document_processing_service,
                "clasificar_y_guardar_documento",
                return_value=clasificacion,
            ) as clasificar,
        ):
            resultado = document_processing_service.procesar_etapas_documento(
                codigo,
                b"pdf actualizado",
            )

        guardar_extraccion.assert_called_once_with(
            codigo,
            resultado_extraccion,
        )
        clasificar.assert_called_once_with(codigo, texto_limpio)
        self.assertTrue(resultado["exito"])
        self.assertEqual(resultado["clasificacion"], clasificacion)

    def test_actualizar_metadatos_no_modifica_la_categoria_real(self):
        connection = MagicMock()
        connection.__enter__.return_value = connection
        connection.execute.return_value.fetchone.return_value = (42,)

        with patch.object(
            documento_repository,
            "get_connection",
            return_value=connection,
        ):
            documento_repository.actualizar_metadatos_documento(
                code="TG-3743-0125",
                title="Título extraído",
                summary="Resumen manual",
                authors=[],
                year=2025,
                keywords=["datos"],
                updated_at="2026-11-20T15:00:00",
                preservar_resumen=True,
            )

        actualizacion = next(
            llamada.args[0]
            for llamada in connection.execute.call_args_list
            if llamada.args[0].lstrip().startswith("UPDATE documents")
        )
        self.assertNotIn("category_id", actualizacion)
        self.assertIn("WHEN %s THEN COALESCE", actualizacion)
        self.assertIn("NULLIF(btrim(summary), '')", actualizacion)
        self.assertIn("ELSE COALESCE(NULLIF(btrim(%s), '')", actualizacion)

    def test_reprocesa_pdf_guardado_sin_crear_otro_documento(self):
        codigo = "TG-3743-0125"
        contenido_pdf = b"bytes del PDF guardado"
        resultado_etapas = {
            "exito": True,
            "palabras_clave": ["clasificación"],
        }
        with (
            patch.object(
                document_processing_service,
                "obtener_pdf_documento",
                return_value=("documento.pdf", contenido_pdf, True),
            ),
            patch.object(
                document_processing_service,
                "procesar_etapas_documento",
                return_value=resultado_etapas,
            ) as procesar,
            patch.object(document_processing_service, "guardar_pdf") as guardar_pdf,
            patch.object(
                document_processing_service,
                "generar_nuevo_codigo",
            ) as generar_codigo,
        ):
            resultado = documentos.reprocesar_documento(codigo)

        procesar.assert_called_once_with(codigo, contenido_pdf)
        guardar_pdf.assert_not_called()
        generar_codigo.assert_not_called()
        self.assertTrue(resultado["exito"])
        self.assertEqual(resultado["id_documento"], codigo)
        self.assertEqual(resultado["palabras_clave"], ["clasificación"])

    def test_reprocesar_documento_inexistente_responde_404(self):
        with patch.object(
            document_processing_service,
            "obtener_pdf_documento",
            return_value=None,
        ):
            with self.assertRaises(HTTPException) as error:
                documentos.reprocesar_documento("TG-3743-9999")

        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()