import importlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import Mock, patch

import rubi_state
from herramientas import notificaciones
from rubi_core import proactividad
from rubi_core.servicio import crear_gestor_calendario, revisar_calendario

calendario_mod = importlib.import_module("herramientas.calendario")


class CalendarioTests(unittest.TestCase):
    def _parches_temporales(self, directorio):
        return (
            patch.object(rubi_state, "DB_PATH", Path(directorio) / "rubi.sqlite3"),
            patch.object(
                calendario_mod,
                "CALENDAR_PATH",
                Path(directorio) / "calendario.json",
            ),
            patch.object(
                proactividad,
                "PROACTIVITY_PATH",
                Path(directorio) / "proactividad.json",
            ),
        )

    def _desactivar_silencio(self):
        config = proactividad.asegurar_archivo_proactividad()
        config["horas_silencio"]["habilitado"] = False
        proactividad.PROACTIVITY_PATH.write_text(
            json.dumps(config), encoding="utf-8"
        )

    def test_crea_edita_y_borra_eventos_en_archivo_legible(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            inicio = (
                datetime.now().astimezone() + timedelta(days=1)
            ).replace(microsecond=0)
            with parches[0], parches[1], parches[2]:
                agregado = calendario_mod.calendario(
                    "agregar",
                    titulo="Cita",
                    inicio=inicio.isoformat(),
                    descripcion="Llevar documentos",
                )
                identificador = agregado.split("ID: ", 1)[1].splitlines()[0]
                ruta = calendario_mod.CALENDAR_PATH
                estructura = json.loads(ruta.read_text(encoding="utf-8"))
                listado = calendario_mod.calendario("listar")
                editado = calendario_mod.calendario(
                    "actualizar",
                    identificador=identificador,
                    titulo="Cita médica",
                    recordatorio_minutos=20,
                )
                encontrado = calendario_mod.calendario(
                    "buscar", titulo="médica"
                )
                borrado = calendario_mod.calendario(
                    "borrar", identificador=identificador
                )

        self.assertEqual(estructura["version"], 1)
        self.assertEqual(estructura["eventos"][0]["titulo"], "Cita")
        self.assertIn("Llevar documentos", listado)
        self.assertIn("Cita médica", editado)
        self.assertIn("Cita médica", encontrado)
        self.assertIn("borrado", borrado)

    def test_eventos_futuros_devuelve_solo_recordatorios_aun_vigentes(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            ahora = datetime.now().astimezone().replace(microsecond=0)
            with parches[0], parches[1], parches[2]:
                futuro = calendario_mod.calendario(
                    "agregar",
                    titulo="Cita futura",
                    inicio=(ahora + timedelta(hours=1)).isoformat(),
                    recordatorio_minutos=10,
                )
                calendario_mod.calendario(
                    "agregar",
                    titulo="Recordatorio vencido",
                    inicio=(ahora + timedelta(minutes=5)).isoformat(),
                    recordatorio_minutos=10,
                )
                eventos = calendario_mod.eventos_futuros(ahora=ahora)

        identificador = futuro.split("ID: ", 1)[1].splitlines()[0]
        self.assertEqual(len(eventos), 1)
        self.assertEqual(eventos[0]["id"], identificador)
        self.assertEqual(eventos[0]["titulo"], "Cita futura")
        self.assertEqual(
            datetime.fromisoformat(eventos[0]["recordatorio_en"]),
            ahora + timedelta(minutes=50),
        )

    def test_archivo_editado_a_mano_se_lee_y_archivo_invalido_no_se_sobrescribe(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            inicio = (datetime.now().astimezone() + timedelta(days=1)).replace(
                microsecond=0
            )
            with parches[0], parches[1], parches[2]:
                calendario_mod.calendario(
                    "agregar", titulo="Reunión", inicio=inicio.isoformat()
                )
                ruta = calendario_mod.CALENDAR_PATH
                datos = json.loads(ruta.read_text(encoding="utf-8"))
                datos["eventos"][0]["titulo"] = "Reunión editada"
                ruta.write_text(json.dumps(datos), encoding="utf-8")
                lectura = calendario_mod.calendario("listar")
                ruta.write_text("{", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "No pude leer"):
                    calendario_mod.calendario("listar")
                contenido_invalido = ruta.read_text(encoding="utf-8")

        self.assertIn("Reunión editada", lectura)
        self.assertEqual(contenido_invalido, "{")

    def test_recordatorio_se_entrega_una_sola_vez(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            inicio = (datetime.now().astimezone() + timedelta(minutes=5)).replace(
                microsecond=0
            )
            notificador = Mock(return_value="Notificación enviada.")
            with parches[0], parches[1], parches[2]:
                self._desactivar_silencio()
                agregado = calendario_mod.calendario(
                    "agregar",
                    titulo="Llamar al dentista",
                    inicio=inicio.isoformat(),
                    recordatorio_minutos=10,
                )
                identificador = agregado.split("ID: ", 1)[1].splitlines()[0]
                primero = revisar_calendario(threading.Event(), notificador)
                segundo = revisar_calendario(threading.Event(), notificador)

        self.assertEqual(identificador, primero[0].datos["evento_id"])
        self.assertEqual(segundo, [])
        notificador.assert_called_once()

    def test_configuracion_proactiva_se_crea_y_rechaza_datos_invalidos(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            with parches[0], parches[1], parches[2]:
                config = proactividad.asegurar_archivo_proactividad()
                ruta = proactividad.PROACTIVITY_PATH
                self.assertTrue(ruta.is_file())
                estructura = json.loads(ruta.read_text(encoding="utf-8"))
                estructura["rutinas"]["agua"]["intervalo_minutos_min"] = 200
                estructura["rutinas"]["agua"]["intervalo_minutos_max"] = 100
                ruta.write_text(json.dumps(estructura), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "intervalo mínimo"):
                    proactividad.cargar_configuracion()

                estructura["rutinas"] = proactividad.CONFIGURACION_POR_DEFECTO[
                    "rutinas"
                ]
                estructura["max_notificaciones_dia"] = "muchas"
                ruta.write_text(json.dumps(estructura), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Configuración inválida"):
                    proactividad.cargar_configuracion()

        self.assertEqual(config["max_notificaciones_dia"], 5)

    def test_migra_configuracion_anterior_sin_observacion_pc(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            with parches[0], parches[1], parches[2]:
                anterior = json.loads(
                    json.dumps(proactividad.CONFIGURACION_POR_DEFECTO)
                )
                anterior.pop("observacion_pc")
                anterior.pop("rutinas")
                proactividad.PROACTIVITY_PATH.write_text(
                    json.dumps(anterior), encoding="utf-8"
                )

                cargada = proactividad.cargar_configuracion()
                persistida = json.loads(
                    proactividad.PROACTIVITY_PATH.read_text(encoding="utf-8")
                )

        self.assertEqual(
            cargada["observacion_pc"],
            proactividad.CONFIGURACION_POR_DEFECTO["observacion_pc"],
        )
        self.assertEqual(
            cargada["rutinas"],
            proactividad.CONFIGURACION_POR_DEFECTO["rutinas"],
        )
        self.assertEqual(persistida["observacion_pc"], cargada["observacion_pc"])
        self.assertEqual(persistida["rutinas"], cargada["rutinas"])

    def test_politica_respeta_horas_silencio_interaccion_y_limite(self):
        configuracion = json.loads(
            json.dumps(proactividad.CONFIGURACION_POR_DEFECTO)
        )
        ahora = datetime.fromisoformat("2026-12-01T23:30:00+00:00")
        self.assertEqual(
            proactividad.motivo_para_aplazar(configuracion, ahora),
            "horario_de_silencio",
        )

        configuracion["horas_silencio"]["habilitado"] = False
        reciente = ahora - timedelta(minutes=1)
        self.assertEqual(
            proactividad.motivo_para_aplazar(
                configuracion, ahora, ultima_interaccion=reciente
            ),
            "interaccion_reciente",
        )
        self.assertEqual(
            proactividad.motivo_para_aplazar(
                configuracion, ahora, notificaciones_hoy=5
            ),
            "limite_diario",
        )
        self.assertIsNone(
            proactividad.motivo_para_aplazar(
                configuracion,
                ahora,
                ultima_interaccion=ahora - timedelta(minutes=3),
                notificaciones_hoy=4,
            )
        )

    def test_servicio_aplaza_en_horas_silencio_y_notifica_al_habilitar(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            ahora = datetime.now().astimezone().replace(microsecond=0)
            inicio_silencio = (ahora - timedelta(minutes=5)).strftime("%H:%M")
            fin_silencio = (ahora + timedelta(minutes=5)).strftime("%H:%M")
            inicio_evento = ahora + timedelta(minutes=5)
            notificador = Mock(return_value="Notificación enviada.")
            with parches[0], parches[1], parches[2]:
                configuracion = proactividad.asegurar_archivo_proactividad()
                configuracion["horas_silencio"].update({
                    "habilitado": True,
                    "desde": inicio_silencio,
                    "hasta": fin_silencio,
                })
                proactividad.PROACTIVITY_PATH.write_text(
                    json.dumps(configuracion), encoding="utf-8"
                )
                calendario_mod.calendario(
                    "agregar",
                    titulo="Cita",
                    inicio=inicio_evento.isoformat(),
                    recordatorio_minutos=10,
                )
                aplazado = revisar_calendario(
                    threading.Event(), notificador, ahora=ahora
                )
                configuracion["horas_silencio"]["habilitado"] = False
                proactividad.PROACTIVITY_PATH.write_text(
                    json.dumps(configuracion), encoding="utf-8"
                )
                enviado = revisar_calendario(
                    threading.Event(), notificador, ahora=ahora
                )

        self.assertEqual(aplazado, [])
        self.assertEqual(len(enviado), 1)
        notificador.assert_called_once()

    def test_historial_muestra_avisos_enviados_por_el_servicio(self):
        with TemporaryDirectory() as temporal:
            parches = self._parches_temporales(temporal)
            inicio = (datetime.now().astimezone() + timedelta(minutes=5)).replace(
                microsecond=0
            )
            notificador = Mock(side_effect=[
                "Error: Windows no mostró la notificación.",
                "Notificación enviada.",
            ])
            with parches[0], parches[1], parches[2]:
                self._desactivar_silencio()
                calendario_mod.calendario(
                    "agregar",
                    titulo="Falla",
                    inicio=inicio.isoformat(),
                    recordatorio_minutos=10,
                )
                calendario_mod.calendario(
                    "agregar",
                    titulo="Reunión",
                    inicio=inicio.isoformat(),
                    recordatorio_minutos=10,
                )
                gestor = crear_gestor_calendario(
                    intervalo_segundos=1,
                    notificador=notificador,
                )
                gestor.iniciar()
                try:
                    for _ in range(200):
                        if len(gestor.eventos()) >= 2:
                            break
                        threading.Event().wait(0.01)
                finally:
                    gestor.detener()
                historial = proactividad.historial_avisos()

        self.assertIn("No se pudo enviar Falla", historial)
        self.assertIn("Notificado: Reunión", historial)
        self.assertEqual(notificador.call_count, 2)

    def test_notificacion_powershell_codifica_contenido_y_no_lanza_ventana(self):
        resultado = type("Resultado", (), {"returncode": 0, "stdout": "", "stderr": ""})()
        with (
            patch.object(notificaciones.os, "name", "nt"),
            patch.object(notificaciones.shutil, "which", return_value="powershell.exe"),
            patch.object(notificaciones.subprocess, "run", return_value=resultado) as run,
        ):
            salida = notificaciones.notificar("Reunión privada", "Hablar con Ana")

        argumentos = run.call_args.args[0]
        self.assertEqual(salida, "Notificación enviada.")
        self.assertNotIn("Reunión privada", argumentos[-1])
        self.assertEqual(run.call_args.kwargs["creationflags"], notificaciones.subprocess.CREATE_NO_WINDOW)


if __name__ == "__main__":
    unittest.main()
