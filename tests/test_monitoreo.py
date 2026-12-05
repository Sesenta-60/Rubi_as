import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import rubi_state
from rubi_core import EventoMonitor, GestorMonitores


class GestorMonitoresTests(unittest.TestCase):
    def test_ejecuta_monitores_concurrentes_y_persiste_eventos(self):
        with TemporaryDirectory() as temporal:
            with patch.object(rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"):
                barrera = threading.Barrier(2)
                gestor = GestorMonitores(trabajadores=2)

                def crear_callback(nombre):
                    def callback(cancelar):
                        barrera.wait(timeout=2)
                        return [
                            EventoMonitor(
                                "actividad",
                                "Observación de " + nombre,
                                {"origen": nombre},
                            )
                        ]
                    return callback

                gestor.registrar("calendario", 60, crear_callback("calendario"), True)
                gestor.registrar("rutina", 60, crear_callback("rutina"), True)
                gestor.iniciar()
                limite = time.monotonic() + 4
                while time.monotonic() < limite and len(gestor.eventos()) < 2:
                    time.sleep(0.02)
                gestor.detener()
                eventos = gestor.eventos()
                estados = gestor.estado()

        self.assertEqual(len(eventos), 2)
        self.assertEqual({evento["tipo"] for evento in eventos}, {"actividad"})
        self.assertEqual({evento["datos"]["origen"] for evento in eventos}, {
            "calendario", "rutina"
        })
        self.assertEqual({estado["estado"] for estado in estados}, {"detenido"})

    def test_monitor_permanece_inactivo_hasta_habilitarlo(self):
        with TemporaryDirectory() as temporal:
            with patch.object(rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"):
                ejecutado = threading.Event()
                gestor = GestorMonitores(trabajadores=1)
                gestor.registrar(
                    "inactivo",
                    60,
                    lambda _cancelar: (
                        ejecutado.set() or [EventoMonitor("prueba", "ejecutada")]
                    ),
                )
                gestor.iniciar()
                time.sleep(0.1)
                estaba_inactivo = not ejecutado.is_set()
                gestor.habilitar("inactivo")
                ejecutado.wait(timeout=2)
                gestor.detener()

        self.assertTrue(estaba_inactivo)
        self.assertTrue(ejecutado.is_set())

    def test_fallo_del_monitor_queda_visible_en_estado(self):
        with TemporaryDirectory() as temporal:
            with patch.object(rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"):
                gestor = GestorMonitores(trabajadores=1)
                gestor.registrar(
                    "fallido",
                    60,
                    lambda _cancelar: (_ for _ in ()).throw(RuntimeError("sin fuente")),
                    True,
                )
                gestor.iniciar()
                limite = time.monotonic() + 2
                estados = []
                while time.monotonic() < limite:
                    estados = gestor.estado()
                    if estados and estados[0]["estado"] == "error":
                        break
                    time.sleep(0.02)
                gestor.detener()

        self.assertEqual(estados[0]["estado"], "error")
        self.assertIn("sin fuente", estados[0]["ultimo_error"])


if __name__ == "__main__":
    unittest.main()
