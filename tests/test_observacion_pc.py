import importlib
import threading
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import rubi_state
from rubi_core import observacion_pc, observador_pc, proactividad
from rubi_core.servicio import crear_gestor_servicio

calendario_mod = importlib.import_module("herramientas.calendario")


class ObservacionPcTests(unittest.TestCase):
    def _politica(self, configuracion=None):
        config = configuracion or proactividad.CONFIGURACION_POR_DEFECTO
        return config, None, 0

    def _estado(self, aplicacion, pid, inactividad, cpu=10, memoria=40, acpi=None, gpu=None):
        return {
            "aplicacion": aplicacion,
            "pid": pid,
            "inactividad_segundos": inactividad,
            "cpu_pct": cpu,
            "memoria_pct": memoria,
            "temperatura_acpi_c": acpi,
            "temperatura_gpu_c": gpu,
            "temperaturas_disponibles": acpi is not None or gpu is not None,
        }

    def test_registra_cambios_de_app_y_avisa_si_sigue_abierta_con_inactividad(self):
        lector = Mock(side_effect=[
            self._estado("editor", 42, 0),
            self._estado("LockApp", 0, 1800),
            self._estado("LockApp", 0, 1900),
        ])
        notificador = Mock(return_value="Notificación enviada.")
        proceso_abierto = Mock(return_value=True)
        configuracion = proactividad.CONFIGURACION_POR_DEFECTO
        ahora = datetime.fromisoformat("2026-12-01T12:00:00-05:00")
        with (
            patch.object(
                observador_pc,
                "politica_actual",
                return_value=self._politica(configuracion),
            ),
            patch.object(observador_pc.rutinas, "observar_rutinas", return_value=[]),
        ):
            observar = observador_pc.crear_observador_pc(
                lector=lector,
                proceso_abierto=proceso_abierto,
                notificador=notificador,
                ahora_fn=lambda: ahora,
            )
            inicial = observar(threading.Event())
            inactivo = observar(threading.Event())
            repetido = observar(threading.Event())

        self.assertIn("Aplicación en primer plano: editor", inicial[0].resumen)
        self.assertTrue(any(evento.tipo == "alerta_pc" for evento in inactivo))
        self.assertEqual(repetido[-1].tipo, "muestra_recursos")
        self.assertEqual(notificador.call_count, 1)
        proceso_abierto.assert_called_once_with(42, "editor")
        self.assertEqual(inicial[0].datos, {"aplicacion": "editor"})

    def test_alerta_solo_tras_carga_sostenida_y_no_repite_el_mismo_pico(self):
        configuracion = {
            **proactividad.CONFIGURACION_POR_DEFECTO,
            "observacion_pc": {
                **proactividad.CONFIGURACION_POR_DEFECTO["observacion_pc"],
                "alerta_inactividad_minutos": 0,
                "muestras_alerta": 2,
            },
        }
        lector = Mock(return_value=self._estado("editor", 42, 0, cpu=96))
        notificador = Mock(return_value="Notificación enviada.")
        with patch.object(
            observador_pc,
            "politica_actual",
            return_value=self._politica(configuracion),
        ), patch.object(
            observador_pc.rutinas, "observar_rutinas", return_value=[]
        ):
            observar = observador_pc.crear_observador_pc(
                lector=lector,
                notificador=notificador,
                ahora_fn=lambda: datetime.fromisoformat(
                    "2026-12-01T12:00:00-05:00"
                ),
            )
            primera = observar(threading.Event())
            segunda = observar(threading.Event())
            tercera = observar(threading.Event())

        self.assertFalse(any(evento.tipo == "alerta_pc" for evento in primera))
        self.assertTrue(any(evento.tipo == "alerta_pc" for evento in segunda))
        self.assertFalse(any(evento.tipo == "alerta_pc" for evento in tercera))
        self.assertEqual(notificador.call_count, 1)

    def test_entrega_recordatorio_de_rutina_con_la_politica_proactiva(self):
        configuracion = proactividad.CONFIGURACION_POR_DEFECTO
        notificador = Mock(return_value="Notificación enviada.")
        recomendacion = (
            "recordatorio_agua",
            "Si te viene bien, toma un poco de agua.",
            {"intervalo_minutos": 90},
        )
        with (
            patch.object(
                observador_pc,
                "politica_actual",
                return_value=self._politica(configuracion),
            ),
            patch.object(
                observador_pc.rutinas,
                "observar_rutinas",
                return_value=[recomendacion],
            ),
            patch.object(observador_pc.rutinas, "registrar_intento") as marcar,
        ):
            observar = observador_pc.crear_observador_pc(
                lector=lambda: self._estado("editor", 42, 0),
                notificador=notificador,
                ahora_fn=lambda: datetime.fromisoformat(
                    "2026-12-01T12:00:00-05:00"
                ),
            )
            eventos = observar(threading.Event())

        self.assertIn("recordatorio_agua", {evento.tipo for evento in eventos})
        notificador.assert_called_once_with(
            "Rubi · Rutina amable",
            "Si te viene bien, toma un poco de agua.",
        )
        marcar.assert_called_once()

    def test_rutina_no_interrumpe_durante_horas_de_silencio(self):
        configuracion = proactividad.CONFIGURACION_POR_DEFECTO
        notificador = Mock(return_value="Notificación enviada.")
        recomendacion = (
            "recordatorio_sueno",
            "Quizá te convenga empezar a descansar.",
            {"noche": "2026-12-01"},
        )
        with (
            patch.object(
                observador_pc,
                "politica_actual",
                return_value=self._politica(configuracion),
            ),
            patch.object(
                observador_pc.rutinas,
                "observar_rutinas",
                return_value=[recomendacion],
            ),
            patch.object(observador_pc.rutinas, "registrar_intento") as marcar,
        ):
            observar = observador_pc.crear_observador_pc(
                lector=lambda: self._estado("editor", 42, 0),
                notificador=notificador,
                ahora_fn=lambda: datetime.fromisoformat(
                    "2026-12-01T23:00:00-05:00"
                ),
            )
            eventos = observar(threading.Event())

        self.assertFalse(any("recordatorio_sueno" in evento.tipo for evento in eventos))
        notificador.assert_not_called()
        marcar.assert_not_called()

    def test_no_informa_temperaturas_si_los_sensores_no_estan_disponibles(self):
        with (
            patch.object(observacion_pc.shutil, "which", return_value=None),
            patch.object(observacion_pc, "_exigir_windows"),
        ):
            temperatura_acpi = observacion_pc._temperatura_acpi_powershell()
            temperatura_gpu = observacion_pc._temperatura_gpu_nvidia()

        self.assertIsNone(temperatura_acpi)
        self.assertIsNone(temperatura_gpu)

    def test_lee_temperatura_gpu_nvidia_si_el_driver_la_expone(self):
        resultado = type("Resultado", (), {
            "returncode": 0,
            "stdout": "61\n68\n",
        })()
        with (
            patch.object(
                observacion_pc.shutil,
                "which",
                side_effect=["nvidia-smi.exe", None],
            ),
            patch.object(
                observacion_pc.subprocess,
                "run",
                return_value=resultado,
            ),
        ):
            temperatura = observacion_pc._temperatura_gpu_nvidia()

        self.assertEqual(temperatura, 68.0)

    def test_servicio_residente_registra_la_observacion_local(self):
        with TemporaryDirectory() as temporal:
            carpeta = Path(temporal)
            datos = self._estado("editor", 42, 0)
            with (
                patch.object(rubi_state, "DB_PATH", carpeta / "rubi.sqlite3"),
                patch.object(
                    calendario_mod,
                    "CALENDAR_PATH",
                    carpeta / "calendario.json",
                ),
                patch.object(
                    proactividad,
                    "PROACTIVITY_PATH",
                    carpeta / "proactividad.json",
                ),
            ):
                gestor = crear_gestor_servicio(
                    intervalo_calendario=60,
                    lector_pc=lambda: datos,
                    proceso_abierto=lambda _pid, _nombre: True,
                    notificador=Mock(return_value="Notificación enviada."),
                )
                gestor.iniciar()
                try:
                    for _ in range(100):
                        if any(
                            evento["tipo"] == "aplicacion_activa"
                            for evento in gestor.eventos()
                        ):
                            break
                        threading.Event().wait(0.01)
                finally:
                    gestor.detener()
                eventos = gestor.eventos()

        self.assertIn("aplicacion_activa", {evento["tipo"] for evento in eventos})
        self.assertIn("muestra_recursos", {evento["tipo"] for evento in eventos})


if __name__ == "__main__":
    unittest.main()
