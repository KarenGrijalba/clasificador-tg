import unittest
from unittest.mock import patch

import fitz

from app.services import document_processing_service
from app.services.errores_documento import DocumentoDuplicadoError
from app.services.validacion_service import validar_integridad_pdf


def crear_pdf(texto="Contenido suficiente para validar un documento PDF."):
    documento = fitz.open()
    pagina = documento.new_page()
    pagina.insert_text((72, 72), texto)
    contenido = documento.tobytes()
    documento.close()
    return contenido


class ValidacionDocumentoTests(unittest.TestCase):
    def test_acepta_pdf_con_texto_extraible(self):
        self.assertTrue(validar_integridad_pdf(crear_pdf()))

    def test_rechaza_contenido_vacio_pequeno_o_con_firma_invalida(self):
        for contenido in (b"", b"%PDF-1.7", b"X" * 150):
            with self.subTest(contenido=contenido[:10]):
                self.assertFalse(validar_integridad_pdf(contenido))

    def test_rechaza_pdf_sin_texto_en_primera_pagina(self):
        self.assertFalse(validar_integridad_pdf(crear_pdf("")))

    def test_rechaza_archivo_que_no_sea_pdf_sin_intentar_guardarlo(self):
        with (
            patch.object(
                document_processing_service,
                "validar_integridad_pdf",
            ) as validar,
            patch.object(document_processing_service, "guardar_pdf") as guardar,
        ):
            resultado, documento = (
                document_processing_service._registrar_documento_para_procesamiento(
                    "trabajo.txt",
                    b"contenido",
                )
            )

        self.assertIsNone(documento)
        self.assertFalse(resultado["exito"])
        self.assertEqual(resultado["etapa_fallida"], "validacion")
        validar.assert_not_called()
        guardar.assert_not_called()

    def test_rechaza_pdf_invalido_antes_de_generar_codigo_o_guardar(self):
        with (
            patch.object(
                document_processing_service,
                "validar_integridad_pdf",
                return_value=False,
            ),
            patch.object(
                document_processing_service,
                "generar_nuevo_codigo",
            ) as generar_codigo,
            patch.object(document_processing_service, "guardar_pdf") as guardar,
        ):
            resultado, documento = (
                document_processing_service._registrar_documento_para_procesamiento(
                    "trabajo.pdf",
                    b"contenido",
                )
            )

        self.assertIsNone(documento)
        self.assertEqual(resultado["etapa_fallida"], "validacion")
        generar_codigo.assert_not_called()
        guardar.assert_not_called()

    def test_rechaza_duplicado_y_expone_acciones_segun_estado(self):
        error = DocumentoDuplicadoError("TG-3743-0001", activo=False)
        with (
            patch.object(
                document_processing_service,
                "validar_integridad_pdf",
                return_value=True,
            ),
            patch.object(
                document_processing_service,
                "generar_nuevo_codigo",
                return_value="TG-3743-0002",
            ),
            patch.object(
                document_processing_service,
                "guardar_pdf",
                side_effect=error,
            ),
        ):
            resultado, documento = (
                document_processing_service._registrar_documento_para_procesamiento(
                    "trabajo.pdf",
                    crear_pdf(),
                )
            )

        self.assertIsNone(documento)
        self.assertEqual(resultado["id_documento_existente"], "TG-3743-0001")
        self.assertTrue(resultado["documento_inactivo"])
        self.assertEqual(
            resultado["acciones_disponibles"],
            ["reactivar", "reactivar_y_reprocesar"],
        )


if __name__ == "__main__":
    unittest.main()
