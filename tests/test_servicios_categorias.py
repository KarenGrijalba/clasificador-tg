import unittest
from unittest.mock import patch

from app.services import categorias_service
from app.services.errores_categoria import CategoriaAsignadaError


class PruebasServicioCategorias(unittest.TestCase):
    def test_inactivar_categoria_asignada_lanza_error_conteo(self):
        resultado_repositorio = {
            "id": 4,
            "activo": True,
            "cambio": False,
            "bloqueada_por_documentos": True,
            "cantidad_documentos": 3,
        }
        with patch.object(
            categorias_service,
            "cambiar_estado_categoria",
            return_value=resultado_repositorio,
        ) as cambiar_estado:
            with self.assertRaises(CategoriaAsignadaError) as error:
                categorias_service.inactivar_categoria_service(4)

        cambiar_estado.assert_called_once_with(4, False)
        self.assertEqual(error.exception.category_id, 4)
        self.assertEqual(error.exception.cantidad_documentos, 3)


if __name__ == "__main__":
    unittest.main()
