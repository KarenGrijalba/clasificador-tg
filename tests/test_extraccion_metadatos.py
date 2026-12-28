import unittest
from unittest.mock import patch

from app.services.extraccion_service import (
    extraer_metadatos,
    extraer_resumen,
    extraer_texto_pdf,
)


class PruebasExtraccionMetadatos(unittest.TestCase):
    def test_extrae_resumen_hasta_palabras_clave_y_lo_normaliza(self):
        texto = """RESUMEN
Este siste-
ma clasifica trabajos acad´emicos con t´ecnicas de texto.
Palabras clave: clasificación, minería de texto
Introducción
Texto que no pertenece al resumen."""

        resumen = extraer_resumen(texto)

        self.assertEqual(
            resumen,
            "Este sistema clasifica trabajos académicos con técnicas de texto.",
        )

    def test_no_acepta_resumen_seguido_de_un_encabezado_academico(self):
        texto = """RESUMEN
Introducción
Este texto pertenece al desarrollo del documento y no al resumen."""

        self.assertIsNone(extraer_resumen(texto))

    def test_extrae_resumen_inline_despues_del_encabezado(self):
        texto = """RESUMEN: El presente proyecto propone una clasificación automática.
1. Introducción
Este texto no pertenece al resumen."""

        resumen = extraer_resumen(texto)

        self.assertEqual(
            resumen,
            "El presente proyecto propone una clasificación automática.",
        )

    def test_extrae_resumen_en_abstract_detiene_antes_de_introduccion(self):
        texto = """Abstract
The system analyzes academic documents and summarizes results.
Introduction
This section is outside the abstract."""

        resumen = extraer_resumen(texto)

        self.assertEqual(
            resumen,
            "The system analyzes academic documents and summarizes results.",
        )

    def test_elimina_nul_del_texto_crudo_y_limpio(self):
        class PaginaSimulada:
            def get_text(self):
                return "Texto de prueba suficientemente largo\x00 para extraer"

        class DocumentoSimulado:
            paginas = [PaginaSimulada()]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return None

            def __iter__(self):
                return iter(self.paginas)

            def __getitem__(self, indice):
                return self.paginas[indice]

            def __len__(self):
                return len(self.paginas)

        with patch(
            "app.services.extraccion_service.fitz.open",
            return_value=DocumentoSimulado(),
        ):
            resultado = extraer_texto_pdf(b"PDF simulado")

        self.assertTrue(resultado["exito"])
        self.assertNotIn("\x00", resultado["texto_crudo"])
        self.assertNotIn("\x00", resultado["texto_limpio"])

    def test_extrae_titulo_y_varios_autores_con_marcador(self):
        portada = """IMPLEMENTACIÓN DE UN AGENTE INTELIGENTE COLABORATIVO USANDO
TÉCNICAS DE INTELIGENCIA ARTIFICIAL EN UN VIDEOJUEGO SHOOTER
.
Estudiantes
MICHAEL STIVENS PALACIOS GAVIRIA
201356132
LUIS ALBERTO ROMERO CASTRO
201866236
Director:
Ing M.sc
CARLOS ANDRES DELGADO SAAVEDRA
Universidad del valle
Escuela de Ingeniería de Sistemas y Computación
Facultad de Ingenieria, Ingenieria en sistemas de información
Tuluá, Colombia
Octubre 2020"""

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "IMPLEMENTACIÓN DE UN AGENTE INTELIGENTE COLABORATIVO USANDO "
            "TÉCNICAS DE INTELIGENCIA ARTIFICIAL EN UN VIDEOJUEGO SHOOTER",
        )
        self.assertEqual(
            resultado["autores"],
            [
                "MICHAEL STIVENS PALACIOS GAVIRIA",
                "LUIS ALBERTO ROMERO CASTRO",
            ],
        )
        self.assertEqual(resultado["anio"], 2020)

    def test_separa_autor_en_mayusculas_del_titulo_y_la_institucion(self):
        portada = """SISTEMA DE RECOMENDACIÓN PARA RESTAURANTES EN DIRECTORIOS
TELEFÓNICOS EN LÍNEA
CRISTHIAN DAVID LANCHEROS RAMADA
cristhian.david@correounivalle.edu.co
FACULTAD DE INGENIERÍA
ESCUELA DE INGENIERÍA DE SISTEMAS Y COMPUTACIÓN
UNIVERSIDAD DEL VALLE
TULUÁ - VALLE DEL CAUCA
2021"""

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "SISTEMA DE RECOMENDACIÓN PARA RESTAURANTES EN DIRECTORIOS "
            "TELEFÓNICOS EN LÍNEA",
        )
        self.assertEqual(
            resultado["autores"],
            ["CRISTHIAN DAVID LANCHEROS RAMADA"],
        )

    def test_conserva_titulo_multilinea_con_terminos_institucionales(self):
        portada = """Prototipo de un sistema de alerta temprana de bajo rendimiento académico en los
programas de la Facultad de Ingeniería de la Universidad del Valle Sede Tuluá.

Daniel Meja Vélez
201663916

Universidad del Valle
Escuela de Ingeniería De Sistemas y Computación
Ingeniería de Sistemas
Tuluá – Valle del Cauca
2021"""

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "Prototipo de un sistema de alerta temprana de bajo rendimiento "
            "académico en los programas de la Facultad de Ingeniería de la "
            "Universidad del Valle Sede Tuluá",
        )
        self.assertEqual(resultado["autores"], ["Daniel Meja Vélez"])

    def test_corrige_apellido_con_tilde_separada_por_el_pdf(self):
        marca_tilde = chr(0x02DC)
        portada = (
            "ANALISIS DE PRUEBAS DE MUTACION PARA PRUEBAS DE SOFTWARE EN\n"
            "APLICACIONES PYTHON\n"
            "JORGE STEVEN REYES LONDO " + marca_tilde + "NO\n"
            "Código: 1667619\n"
            "reyes.jorge@correounivalle.edu.co\n"
            "FACULTAD DE INGENIERÍA\n"
            "ESCUELA DE INGENIERÍA DE SISTEMAS Y COMPUTACIÓN\n"
            "PROGRAMA ACADÉMICO DE INGENIERÍA DE SISTEMAS\n"
            "TULUÁ – VALLE DEL CAUCA\n"
            "2021"
        )

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "ANALISIS DE PRUEBAS DE MUTACION PARA PRUEBAS DE SOFTWARE EN "
            "APLICACIONES PYTHON",
        )
        self.assertEqual(resultado["autores"], ["JORGE STEVEN REYES LONDOÑO"])

    def test_separa_universidad_entre_titulo_y_autor(self):
        portada = """HERRAMIENTA PARA LA ASIGNACIÓN DE SALONES EN LA
UNIVERSIDAD DEL VALLE SEDE TULUÁ
JHOJAN ALEXANDER VELASQUEZ ERAZO
Código: 201556089
jhojan.velasquez@correounivalle.edu.co
FACULTAD DE INGENIERÍA
ESCUELA DE INGENIERÍA DE SISTEMAS Y COMPUTACIÓN
PROGRAMA ACADÉMICO DE INGENIERÍA DE SISTEMAS
TULUÁ – VALLE DEL CAUCA
2022"""

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "HERRAMIENTA PARA LA ASIGNACIÓN DE SALONES EN LA "
            "UNIVERSIDAD DEL VALLE SEDE TULUÁ",
        )
        self.assertEqual(
            resultado["autores"],
            ["JHOJAN ALEXANDER VELASQUEZ ERAZO"],
        )

    def test_conserva_sede_en_titulo_y_detecta_autor_sin_codigo(self):
        portada = """HERRAMIENTA PARA LA CLASIFICACIÓN DE LAS OBSERVACIONES
EN LA EVALUACIÓN DOCENTE DE LA UNIVERSIDAD DEL VALLE
SEDE TULUÁ.
SEBASTIÁN DELGADO ALEGRÍAS
Universidad del Valle
Facultad de ingeniería
Escuela de ingeniería de sistemas y computación
Tuluá
2021"""

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "HERRAMIENTA PARA LA CLASIFICACIÓN DE LAS OBSERVACIONES "
            "EN LA EVALUACIÓN DOCENTE DE LA UNIVERSIDAD DEL VALLE "
            "SEDE TULUÁ",
        )
        self.assertEqual(resultado["autores"], ["SEBASTIÁN DELGADO ALEGRÍAS"])

    def test_extrae_autores_despues_de_declaracion_de_tesis(self):
        portada = """UNIVERSIDAD DEL VALLE
FACULTAD DE INGENIERÍA
Departamento de Ingeniería
APLICACIÓN GAMIFICADA PARA EL APOYO DEL PROCESO
DE ENSEÑANZA EN COMPETENCIAS DEL PENSAMIENTO
COMPUTACIONAL
Tesis para optar al título de Ingeniero en sistemas
CRISTIAN ALEXANDER OSPINA PELAEZ
JUAN SEBASTIAN CHAVEZ MURILLO
Directora : Yuri Mercedes Bermúdez Mazuera
Tuluá, Colombia
2022"""

        resultado = extraer_metadatos(portada)

        self.assertEqual(
            resultado["titulo_tg"],
            "APLICACIÓN GAMIFICADA PARA EL APOYO DEL PROCESO DE ENSEÑANZA "
            "EN COMPETENCIAS DEL PENSAMIENTO COMPUTACIONAL",
        )
        self.assertEqual(
            resultado["autores"],
            [
                "CRISTIAN ALEXANDER OSPINA PELAEZ",
                "JUAN SEBASTIAN CHAVEZ MURILLO",
            ],
        )


if __name__ == "__main__":
    unittest.main()