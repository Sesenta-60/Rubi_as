import json
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import rubi_state
from rubi_core import rutinas, proactividad


class RutinasTests(unittest.TestCase):
    def _configuracion(self):
        return json.loads(json.dumps(proactividad.CONFIGURACION_POR_DEFECTO))

    def test_registra_marcas_aproximadas_sin_duplicar_muestras_del_mismo_uso(self):
        base = datetime(2026, 12, 1, 21, 0).astimezone()
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                self.assertTrue(rutinas.registrar_actividad_pc(base, 0))
                self.assertFalse(
                    rutinas.registrar_actividad_pc(
                        base + timedelta(minutes=4), 240
                    )
                )
                self.assertTrue(
                    rutinas.registrar_actividad_pc(
                        base + timedelta(minutes=7), 0
                    )
                )
                muestras = rutinas._actividad_reciente(base, dias=2)

        self.assertEqual(len(muestras), 2)

    def test_aprende_hora_mediana_de_fin_de_uso_cruzando_medianoche(self):
        configuracion = self._configuracion()
        configuracion["rutinas"]["sueno"]["noches_minimas"] = 3
        zona = datetime.now().astimezone().tzinfo
        ahora = datetime(2026, 12, 10, 20, 0, tzinfo=zona)
        muestras = [
            datetime(2026, 12, 5, 23, 0, tzinfo=zona),
            datetime(2026, 12, 6, 23, 30, tzinfo=zona),
            datetime(2026, 12, 8, 0, 30, tzinfo=zona),
        ]

        hora, noches = rutinas.estimar_hora_fin_uso(
            ahora,
            configuracion,
            muestras=muestras,
        )

        self.assertEqual((hora, noches), (23 * 60 + 30, 3))

    def test_agua_se_programa_con_intervalo_variable_y_solo_tras_uso_activo(self):
        configuracion = self._configuracion()
        configuracion["rutinas"]["sueno"]["habilitada"] = False
        ahora = datetime(2026, 12, 1, 10, 0).astimezone()
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                inicial = rutinas.observar_rutinas(
                    ahora,
                    0,
                    configuracion,
                    elegir_intervalo=lambda _minimo, _maximo: 90,
                )
                antes = rutinas.observar_rutinas(
                    ahora + timedelta(minutes=89),
                    0,
                    configuracion,
                    elegir_intervalo=lambda _minimo, _maximo: 90,
                )
                inactivo = rutinas.observar_rutinas(
                    ahora + timedelta(minutes=90),
                    181,
                    configuracion,
                    elegir_intervalo=lambda _minimo, _maximo: 90,
                )
                debido = rutinas.observar_rutinas(
                    ahora + timedelta(minutes=90),
                    0,
                    configuracion,
                    elegir_intervalo=lambda _minimo, _maximo: 90,
                )
                rutinas.registrar_intento(
                    debido[0],
                    ahora + timedelta(minutes=90),
                    configuracion,
                    elegir_intervalo=lambda _minimo, _maximo: 120,
                )
                proxima = rutinas._proxima_agua()

        self.assertEqual(inicial, [])
        self.assertEqual(antes, [])
        self.assertEqual(inactivo, [])
        self.assertEqual(debido[0][0], "recordatorio_agua")
        self.assertEqual(proxima, ahora + timedelta(minutes=210))

    def test_recordatorio_de_descanso_necesita_patron_y_se_envia_una_vez_por_noche(self):
        configuracion = self._configuracion()
        configuracion["rutinas"]["sueno"]["noches_minimas"] = 3
        configuracion["rutinas"]["agua"]["habilitada"] = False
        zona = datetime.now().astimezone().tzinfo
        ahora = datetime(2026, 12, 10, 23, 5, tzinfo=zona)
        muestras = [
            datetime(2026, 12, 5, 23, 0, tzinfo=zona),
            datetime(2026, 12, 6, 23, 30, tzinfo=zona),
            datetime(2026, 12, 8, 0, 30, tzinfo=zona),
        ]
        with TemporaryDirectory() as temporal:
            with patch.object(
                rubi_state, "DB_PATH", Path(temporal) / "rubi.sqlite3"
            ):
                with closing(rubi_state.conectar()) as conexion:
                    with conexion:
                        conexion.executemany(
                            "INSERT INTO pc_activity (ultimo_input_utc) VALUES (?)",
                            [
                                (
                                    muestra.astimezone(timezone.utc)
                                    .isoformat(timespec="seconds"),
                                )
                                for muestra in muestras
                            ],
                        )
                primera = rutinas.observar_rutinas(
                    ahora,
                    0,
                    configuracion,
                )
                if primera:
                    rutinas.registrar_intento(
                        primera[0],
                        ahora,
                        configuracion,
                    )
                segunda = rutinas.observar_rutinas(
                    ahora + timedelta(minutes=1),
                    0,
                    configuracion,
                )

        recordatorio = next(
            item for item in primera if item[0] == "recordatorio_sueno"
        )
        self.assertEqual(recordatorio[2]["hora_estimada"], "23:30")
        self.assertFalse(any(item[0] == "recordatorio_sueno" for item in segunda))


if __name__ == "__main__":
    unittest.main()
