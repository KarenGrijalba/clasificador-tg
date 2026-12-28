import unittest

from app.services.extraccion_service import extraer_resumen


class ExtraccionResumenTests(unittest.TestCase):
    def test_no_toma_resumen_de_la_tabla_de_contenido(self):
        texto = """Lista de figuras
1. Temas en programación orientada a objetos. . . . . 18
2. Tiempo de repaso según los profesores. . . . . . 19
6 Resumen de encuesta a profesores. . . . . . . . 23
7 1. Introdución Hoy en día se sigue enseñando.
"""

        self.assertIsNone(extraer_resumen(texto))

    def test_prioriza_resumen_sobre_abstract(self):
        texto = """Abstract
This is the English abstract.
Resumen: Este es el resumen real en español.
Introducción
"""

        self.assertEqual(
            extraer_resumen(texto),
            "Este es el resumen real en español.",
        )

    def test_usa_abstract_si_no_hay_resumen(self):
        texto = """Abstract: This project develops an educational application.
Keywords: education, software
Introduction
"""

        self.assertEqual(
            extraer_resumen(texto),
            "This project develops an educational application.",
        )

    def test_no_acepta_resumen_sin_dos_puntos_o_guion(self):
        texto = """Resumen de encuesta a estudiantes
Este texto pertenece a la tabla de contenidos
"""

        self.assertIsNone(extraer_resumen(texto))

    def test_no_guarda_numero_romano_de_tabla_de_contenido(self):
        texto = """Resumen IX
1. Introducción
En esta sección se desarrolla el trabajo.
"""

        self.assertIsNone(extraer_resumen(texto))

    def test_no_toma_numero_romano_despues_de_resumen(self):
        texto = """Resumen
IX
1. Introducción
En esta sección se desarrolla el trabajo.
"""

        self.assertIsNone(extraer_resumen(texto))

    def test_detecta_resumen_independiente_con_texto_largo(self):
        texto = """Resumen
Colombia es un pais con reconocimientos en temas de educacion superior, sin embargo, con
el pasar de los anos esto ha disminuido de manera significativa.
Por lo cual, se emprendio un esfuerzo en la busqueda para abordar el problema.
Uno de los resultados clave de este proyecto se encuentra en la creacion del sistema.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("Colombia es un pais", resumen)
        self.assertIn("sistema.", resumen)

    def test_detecta_resumen_con_acentos_latex(self):
        texto = """Resumen
Colombia es un pa´ıs con reconocimientos en temas de educaci´on superior, sin embargo, con
el pasar de los a˜nos esto ha disminuido de manera significativa. Esto ha generado preocupaci´on
en el pa´ıs, que se ve afectado por la escasez de profesionales.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("Colombia", resumen)
        self.assertNotEqual(resumen.strip(), "IX")

    def test_no_incluye_capitulo_al_final_del_resumen(self):
        texto = """Resumen
Este documento plantea el desarrollo de un prototipo de aplicación web para aquellas personas
que desean incursionar en el ambito musical desde la parte teorica.
Capítulo 1
1. Introducción
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertNotIn("Capítulo 1", resumen)
        self.assertIn("prototipo de aplicación web", resumen)

    def test_no_incluye_numero_de_pagina_al_final(self):
        texto = """Resumen
El presente documento de Trabajo de grado se describe como el desarrollo de un Sistema de
Informacion para el registro y visualizacion de crimenes en la ciudad de Tulua Valle.
Luego, las funciones se implementaron y probaron para garantizar que el sistema fuera confiable.
6
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertTrue(resumen.endswith("confiable."))
        self.assertNotRegex(resumen, r"\s6$")

    def test_no_incluye_indice_de_figuras_al_final(self):
        texto = """Resumen
Este trabajo de grado presenta el diseño, desarrollo e implementación de una aplicación web educativa
orientada a facilitar el aprendizaje de agricultura urbana en adultos mayores.
ÍNDICE DE FIGURAS
Figura 1. Pantalla principal
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertNotIn("ÍNDICE DE FIGURAS", resumen)
        self.assertIn("adultos mayores", resumen)

    def test_detecta_resumen_numerado(self):
        texto = """1. Resumen
En la actualidad, la tendencia es hacia la sistematizacion de todos los procesos de facturacion.
El objetivo principal consiste en diseñar un software para la gestion eficiente de datos.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("tendencia", resumen)
        self.assertIn("software", resumen)

    def test_separa_numero_de_pagina_y_seccion_numerada(self):
        texto = """Resumen
Este proyecto evalua el desarrollo de una plataforma para apoyar procesos tecnicos.
Además, se identifican las metodologias adecuadas para el mantenimiento futuro del software. 10 4.
4. Introducción
En esta sección se presenta el contexto del proyecto.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("metodologias", resumen)
        self.assertNotIn("10", resumen)
        self.assertNotIn("4.", resumen)

    def test_separa_pagina_y_seccion_en_lineas_distintas(self):
        texto = """Resumen
El proyecto presenta una solucion educativa basada en tecnologias modernas.
10
4. Introducción
Contexto general del trabajo.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertNotIn("10", resumen)
        self.assertNotIn("Introducción", resumen)

    def test_detecta_resumen_con_punto_final(self):
        texto = """Resumen.
En este proyecto de trabajo de grado se dise˜na, modela y desarrolla una aplicacion prototipo
de analisis de sentimientos por vision de computadora.
La aplicacion tiene funcionalidades base que permiten escalar a mas opciones facilmente.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("trabajo de grado", resumen)
        self.assertIn("funcionalidades base", resumen)

    def test_no_toma_entradas_de_tabla_de_contenido(self):
        texto = """Tabla de contenido
Agradecimientos ................................................................................ 2
Resumen....................................................................................... 6
Abstract....................................................................................... 7
1. Introducción........................................................................ 8
1.1. Descripción del problema........................................................ 10
2. Marco referencial...................................................................... 17
Resumen
Este trabajo presenta el desarrollo de un sistema de gestion documental.
La solucion fue implementada y validada con usuarios reales.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("gestion documental", resumen)
        self.assertNotIn("Agradecimientos", resumen)
        self.assertNotIn("Marco referencial", resumen)

    def test_no_incluye_introduccion_con_punto_final(self):
        texto = """Resumen.
En este proyecto se desarrolla una aplicacion para analizar emociones de estudiantes.
Finalmente, se busca mejorar la comprension del aprendizaje.
Introducci´on.
La comprension de las emociones es fundamental para mejorar la calidad de la educacion.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertNotIn("Introducci", resumen)
        self.assertNotIn("comprension de las emociones", resumen)

    def test_no_corta_resumen_por_numero_romano_de_pagina(self):
        texto = """Resumen
Se espera que los resultados de esta investigacion contribuyan al avance del campo.
vii
Se buscan técnicas más avanzadas como inteligencia artificial adaptativa.
Con ello, este trabajo fortalece el vínculo entre tecnología y entretenimiento.
"""

        resumen = extraer_resumen(texto)

        self.assertIsNotNone(resumen)
        self.assertIn("técnicas más avanzadas", resumen)
        self.assertIn("entretenimiento", resumen)
        self.assertNotIn("vii", resumen)


if __name__ == "__main__":
    unittest.main()
