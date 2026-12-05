import importlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

rutas_mod = importlib.import_module("herramientas.rutas")
from herramientas.rutas import buscar_ejecutable


class BuscarEjecutableTests(unittest.TestCase):
    def test_busca_en_unidades_actuales_sin_rutas_de_usuario_fijas(self):
        with TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            carpeta = raiz / "Mi Aplicacion"
            carpeta.mkdir()
            ejecutable = carpeta / "MiAplicacion.exe"
            ejecutable.touch()

            with (
                patch("herramientas.rutas._unidades_locales", return_value=[raiz]),
                patch.object(rutas_mod.shutil, "which", return_value=None),
                patch.dict(rutas_mod.os.environ, {}, clear=True),
            ):
                resultado = buscar_ejecutable("MiAplicacion")

        self.assertIn(str(ejecutable), resultado)

    def test_no_devuelve_una_carpeta_como_si_fuera_una_aplicacion(self):
        with TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            (raiz / "Editor").mkdir()

            with (
                patch("herramientas.rutas._unidades_locales", return_value=[raiz]),
                patch.object(rutas_mod.shutil, "which", return_value=None),
                patch.dict(rutas_mod.os.environ, {}, clear=True),
            ):
                resultado = buscar_ejecutable("Editor")

        self.assertIn("No encontré", resultado)
        self.assertNotIn("Ruta encontrada:", resultado)

    def test_resuelve_aplicacion_disponible_en_path_de_windows(self):
        with (
            patch.object(
                rutas_mod.shutil,
                "which",
                return_value=r"C:\Windows\System32\notepad.exe",
            ),
            patch.object(rutas_mod, "_unidades_locales") as explorar_unidades,
        ):
            resultado = buscar_ejecutable("Notepad")

        self.assertIn("Ruta encontrada:", resultado)
        self.assertIn("notepad.exe", resultado.casefold())
        explorar_unidades.assert_not_called()

    def test_busca_accesos_directos_del_menu_inicio_con_nombre_aproximado(self):
        with TemporaryDirectory() as temporal:
            raiz = Path(temporal)
            menu = raiz / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            menu.mkdir(parents=True)
            acceso = menu / "Visual Studio Code.lnk"
            acceso.touch()
            entorno = {"APPDATA": str(raiz)}
            with (
                patch.dict(rutas_mod.os.environ, entorno, clear=True),
                patch.object(rutas_mod.shutil, "which", return_value=None),
                patch.object(rutas_mod, "_unidades_locales") as explorar_unidades,
            ):
                resultado = buscar_ejecutable("Visual Studio Cdoe")

        self.assertIn(str(acceso), resultado)
        explorar_unidades.assert_not_called()


if __name__ == "__main__":
    unittest.main()
