import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from rubi_state import _directorio_datos


class DirectorioDatosTests(unittest.TestCase):
    def test_default_usa_estado_junto_al_proyecto(self):
        with patch.dict(os.environ, {}, clear=True):
            directorio = _directorio_datos()

        self.assertEqual(directorio, Path(__file__).resolve().parent.parent / "estado")

    def test_variable_de_entorno_tiene_prioridad(self):
        with TemporaryDirectory() as temporal:
            destino = Path(temporal) / "datos"
            with patch.dict(os.environ, {"RUBI_DATA_DIR": str(destino)}, clear=True):
                directorio = _directorio_datos()

        self.assertEqual(directorio, destino)


if __name__ == "__main__":
    unittest.main()
