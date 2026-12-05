from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rubi_core import inicio


class InicioTests(unittest.TestCase):
    def test_instala_y_quita_solo_el_lanzador_de_rubi(self):
        with TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            appdata = raiz / "perfil"
            proyecto = raiz / "Rubi project"
            proyecto.mkdir()
            ruta = (
                appdata
                / "Microsoft"
                / "Windows"
                / "Start Menu"
                / "Programs"
                / "Startup"
                / inicio.NOMBRE_INICIO
            )
            with (
                patch.object(inicio, "_es_windows", return_value=True),
                patch.object(inicio, "BASE", proyecto),
                patch.dict(inicio.os.environ, {"APPDATA": str(appdata)}),
            ):
                instalacion = inicio.instalar_inicio()
                contenido = ruta.read_text(encoding="utf-8")
                retirada = inicio.quitar_inicio()

        self.assertIn("Inicio automático configurado", instalacion)
        self.assertIn("Rubi.bat", contenido)
        self.assertIn("--servicio", contenido)
        self.assertIn("RUBI_DATA_DIR", contenido)
        self.assertIn(str(proyecto / "estado"), contenido)
        self.assertIn("Inicio automático de Rubi eliminado", retirada)
        self.assertFalse(ruta.exists())

    def test_no_instala_inicio_fuera_de_windows(self):
        with patch.object(inicio, "_es_windows", return_value=False):
            resultado = inicio.instalar_inicio()

        self.assertTrue(resultado.startswith("Error:"))


if __name__ == "__main__":
    unittest.main()
