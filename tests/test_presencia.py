from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import rubi_state
from rubi_core import presencia


class PresenciaTests(unittest.TestCase):
    def test_contexto_incluye_presencia_manual_disponible(self):
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                with closing(rubi_state.conectar()) as conexion:
                    with conexion:
                        conexion.executemany(
                            "INSERT INTO app_meta (clave, valor) VALUES (?, ?)",
                            [
                                ("mobile_presence", "fuera"),
                                (
                                    "mobile_presence_updated_at",
                                    datetime.now().astimezone().isoformat(
                                        timespec="seconds"
                                    ),
                                ),
                            ],
                        )
                contexto = presencia.contexto_temporal()

        self.assertIn("indicó manualmente desde su teléfono", contexto)
        self.assertIn("fuera de casa", contexto)
        self.assertIn("No se comparten coordenadas con Rubi.", contexto)

    def test_contexto_identifica_presencia_de_geocerca_sin_coordenadas(self):
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                with closing(rubi_state.conectar()) as conexion:
                    with conexion:
                        conexion.executemany(
                            "INSERT INTO app_meta (clave, valor) VALUES (?, ?)",
                            [
                                ("mobile_presence", "casa"),
                                (
                                    "mobile_presence_updated_at",
                                    datetime.now().astimezone().isoformat(
                                        timespec="seconds"
                                    ),
                                ),
                                ("mobile_presence_source", "geofence"),
                            ],
                        )
                contexto = presencia.contexto_temporal()

        self.assertIn("La geocerca local del teléfono detectó en casa", contexto)
        self.assertIn("No se comparten coordenadas con Rubi.", contexto)

    def test_contexto_no_trata_presencia_movil_antigua_como_actual(self):
        anterior = (
            datetime.now().astimezone() - timedelta(minutes=16)
        ).isoformat(timespec="seconds")
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                with closing(rubi_state.conectar()) as conexion:
                    with conexion:
                        conexion.executemany(
                            "INSERT INTO app_meta (clave, valor) VALUES (?, ?)",
                            [
                                ("mobile_presence", "fuera"),
                                ("mobile_presence_updated_at", anterior),
                            ],
                        )
                contexto = presencia.contexto_temporal()

        self.assertNotIn("indicó manualmente desde su teléfono", contexto)

    def test_presencia_de_geocerca_antigua_pasa_a_desconocida(self):
        anterior = (
            datetime.now().astimezone() - timedelta(hours=25)
        ).isoformat(timespec="seconds")
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                with closing(rubi_state.conectar()) as conexion:
                    with conexion:
                        conexion.executemany(
                            "INSERT INTO app_meta (clave, valor) VALUES (?, ?)",
                            [
                                ("mobile_presence", "casa"),
                                ("mobile_presence_updated_at", anterior),
                                ("mobile_presence_source", "geofence"),
                            ],
                        )
                estado = presencia.leer_presencia_movil()

        self.assertEqual(estado["status"], "desconocido")
        self.assertEqual(estado["source"], "geofence")

    def test_mide_silencio_entre_mensajes_y_pausa_entre_sesiones(self):
        inicio = datetime(2026, 12, 1, 8, 0, tzinfo=timezone.utc)
        momentos = iter([
            inicio,
            inicio + timedelta(seconds=30),
            inicio + timedelta(seconds=31),
            inicio + timedelta(minutes=1),
            inicio + timedelta(hours=2),
            inicio + timedelta(hours=2, minutes=5),
            inicio + timedelta(hours=2, minutes=5, seconds=1),
        ])
        with TemporaryDirectory() as temporal:
            with (
                patch.object(rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"),
                patch.object(presencia, "_SESIONES", {}),
                patch.object(presencia, "_ULTIMA_INTERACCION", None),
                patch.object(presencia, "_AUSENCIA_ANTES_DEL_MENSAJE", None),
                patch.object(presencia, "_ahora", side_effect=lambda: next(momentos)),
            ):
                presencia.iniciar_sesion("chat")
                presencia.registrar_interaccion()
                presencia.cerrar_sesion("chat")
                presencia.iniciar_sesion("chat")
                contexto = presencia.registrar_interaccion()

        self.assertIn("Hora local actual:", contexto)
        self.assertIn("Tiempo desde el último mensaje recibido: 0 min.", contexto)
        self.assertIn(
            "Tiempo que el usuario estuvo sin hablar antes del mensaje actual: 2 h 4 min.",
            contexto,
        )
        self.assertIn(
            "Tiempo desde el último cierre o inicio interactivo registrado: 1 h 59 min.",
            contexto,
        )


if __name__ == "__main__":
    unittest.main()
