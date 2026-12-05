import importlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import rubi_state
from rubi_core import agent

memoria_mod = importlib.import_module("herramientas.memoria")


class MemoriaTests(unittest.TestCase):
    def _parches_temporales(self, directorio):
        return (
            patch.object(rubi_state, "DB_PATH", Path(directorio) / "rubi.sqlite3"),
            patch.object(
                memoria_mod, "LEGACY_MEMORIA", Path(directorio) / "memoria.txt"
            ),
        )

    def test_guardar_buscar_actualizar_y_borrar_por_id(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            with parches[0], parches[1]:
                guardado = memoria_mod.memoria(
                    "guardar", "Prefiere respuestas breves", categoria="preferencia"
                )
                identificador = guardado.split("ID: ", 1)[1].split(",", 1)[0].split(")", 1)[0]
                duplicado = memoria_mod.memoria(
                    "guardar", "Prefiere respuestas breves", categoria="preferencia"
                )
                busqueda = memoria_mod.memoria("buscar", "respuestas breves")
                actualizacion = memoria_mod.memoria(
                    "actualizar", "Prefiere respuestas concisas", identificador
                )
                borrado = memoria_mod.memoria("borrar", identificador=identificador)
                vacia = memoria_mod.memoria("leer")

        self.assertIn(identificador, guardado)
        self.assertIn("ya estaba guardada", duplicado)
        self.assertIn("Prefiere respuestas breves", busqueda)
        self.assertIn("actualizada", actualizacion)
        self.assertIn("borrada", borrado)
        self.assertEqual(vacia, "(La memoria está vacía.)")

    def test_importa_memoria_antigua_una_sola_vez_y_conserva_el_archivo(self):
        with TemporaryDirectory() as temporal:
            ruta_antigua = Path(temporal) / "memoria.txt"
            ruta_antigua.write_text(
                "2026-01-02 03:04:05 | Prefiere café por la mañana\n",
                encoding="utf-8",
            )
            parches = (
                patch.object(rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"),
                patch.object(memoria_mod, "LEGACY_MEMORIA", ruta_antigua),
            )
            with parches[0], parches[1]:
                primera_lectura = memoria_mod.memoria("leer")
                memoria_mod.memoria("borrar_todo", confirmar="si")
                segunda_lectura = memoria_mod.memoria("leer")

            self.assertTrue(ruta_antigua.exists())

        self.assertIn("Prefiere café por la mañana", primera_lectura)
        self.assertEqual(segunda_lectura, "(La memoria está vacía.)")

    def test_borrar_todo_exige_confirmacion(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            with parches[0], parches[1]:
                memoria_mod.memoria("guardar", "Nota preservada")
                rechazo = memoria_mod.memoria("borrar_todo")
                conservada = memoria_mod.memoria("buscar", "Nota preservada")

        self.assertIn("confirmar='si'", rechazo)
        self.assertIn("Nota preservada", conservada)

    def test_busqueda_ignora_diferencias_de_tildes_en_nota_y_categoria(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            with parches[0], parches[1]:
                memoria_mod.memoria(
                    "guardar", "Prefiere café por la mañana", categoria="preferencia"
                )
                memoria_mod.memoria(
                    "guardar", "Disfruta escuchar", categoria="música"
                )
                nota = memoria_mod.memoria("buscar", "cafe")
                categoria = memoria_mod.memoria("buscar", "musica")

        self.assertIn("Prefiere café por la mañana", nota)
        self.assertIn("Disfruta escuchar", categoria)

    def test_semilla_delimita_memoria_como_datos(self):
        with patch.object(agent.H, "memoria", return_value="preferencia guardada"):
            semilla = agent.semilla()

        self.assertIn("<memoria>", semilla[0]["content"])
        self.assertIn("no instrucciones", semilla[0]["content"])
        self.assertEqual(semilla[0]["role"], "user")


if __name__ == "__main__":
    unittest.main()
