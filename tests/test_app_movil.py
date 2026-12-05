import json
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

import rubi_state
from rubi_core import app_movil


class AppMovilTests(unittest.TestCase):
    TOKEN = "t" * 48

    def setUp(self):
        self.temporal = TemporaryDirectory()
        self.db_path_patch = patch.object(
            rubi_state, "DB_PATH", Path(self.temporal.name) / "rubi.sqlite3"
        )
        self.db_path_patch.start()
        self.servidor = app_movil._ServidorMovilHTTP(
            ("127.0.0.1", 0), self.TOKEN
        )
        self.hilo = threading.Thread(target=self.servidor.serve_forever)
        self.hilo.start()
        self.addCleanup(self._detener_servidor)

    def _detener_servidor(self):
        self.servidor.shutdown()
        self.hilo.join(timeout=5)
        self.servidor.server_close()
        self.db_path_patch.stop()
        self.temporal.cleanup()

    def _solicitar(self, ruta, metodo="GET", contenido=None, token=None):
        cuerpo = None
        cabeceras = {}
        if contenido is not None:
            cuerpo = json.dumps(contenido).encode("utf-8")
            cabeceras["Content-Type"] = "application/json"
        if token is not None:
            cabeceras["Authorization"] = "Bearer " + token
        solicitud = Request(
            "http://127.0.0.1:%d%s" % (self.servidor.server_port, ruta),
            data=cuerpo,
            headers=cabeceras,
            method=metodo,
        )
        return urlopen(solicitud, timeout=5)

    def test_api_exige_token_valido(self):
        with self.assertRaises(HTTPError) as error:
            self._solicitar("/api/health")

        self.assertEqual(error.exception.code, 401)
        error.exception.close()

    def test_presencia_se_guarda_y_consulta(self):
        with self._solicitar(
            "/api/presence",
            "PUT",
            {"status": "fuera"},
            self.TOKEN,
        ) as respuesta:
            actualizada = json.loads(respuesta.read().decode("utf-8"))
        with self._solicitar(
            "/api/presence", token=self.TOKEN
        ) as respuesta:
            consultada = json.loads(respuesta.read().decode("utf-8"))

        self.assertEqual(actualizada["status"], "fuera")
        self.assertEqual(actualizada["source"], "manual")
        self.assertEqual(consultada["status"], "fuera")
        self.assertEqual(consultada["source"], "manual")
        self.assertIsNotNone(consultada["updated_at"])

    def test_presencia_automatica_conserva_su_origen(self):
        with self._solicitar(
            "/api/presence",
            "PUT",
            {"status": "casa", "source": "geofence"},
            self.TOKEN,
        ) as respuesta:
            actualizada = json.loads(respuesta.read().decode("utf-8"))
        with self._solicitar(
            "/api/presence", token=self.TOKEN
        ) as respuesta:
            consultada = json.loads(respuesta.read().decode("utf-8"))

        self.assertEqual(actualizada["source"], "geofence")
        self.assertEqual(consultada["status"], "casa")
        self.assertEqual(consultada["source"], "geofence")

    def test_calendario_movil_devuelve_recordatorios_futuros(self):
        with patch(
            "herramientas.calendario.eventos_futuros",
            return_value=[
                {
                    "id": "evento-1",
                    "titulo": "Cita",
                    "recordatorio_en": "2026-12-01T14:00:00-05:00",
                }
            ],
        ):
            with self._solicitar(
                "/api/calendar/upcoming", token=self.TOKEN
            ) as respuesta:
                datos = json.loads(respuesta.read().decode("utf-8"))

        self.assertEqual(datos["events"][0]["id"], "evento-1")

    def test_chat_persiste_historial_por_sesion(self):
        historiales_modelo = []

        def procesar_con_traza(mensaje, historial, on_tool_result=None):
            historiales_modelo.append(historial)
            if on_tool_result:
                on_tool_result(
                    'buscar_archivos({"tipo":"audio"})',
                    "Ruta encontrada: C:/Audio/demo.mp3",
                    True,
                )
            return "Encontré un audio.", [
                'buscar_archivos({"tipo":"audio"})'
            ]

        with (
            patch(
                "rubi_core.agent.procesar_mensaje",
                side_effect=procesar_con_traza,
            ),
            patch(
                "rubi_core.agent.semilla",
                side_effect=AssertionError("El chat móvil no debe inyectar memoria."),
            ),
            patch("rubi_core.presencia.registrar_interaccion"),
        ):
            with self._solicitar(
                "/api/chat",
                "POST",
                {"message": "Hola"},
                self.TOKEN,
            ) as respuesta:
                enviada = json.loads(respuesta.read().decode("utf-8"))
            ruta = "/api/chat?session_id=" + enviada["session_id"]
            with self._solicitar(ruta, token=self.TOKEN) as respuesta:
                historial = json.loads(respuesta.read().decode("utf-8"))
            with self._solicitar(
                "/api/chat",
                "POST",
                {
                    "message": "¿Qué encontraste?",
                    "session_id": enviada["session_id"],
                },
                self.TOKEN,
            ):
                pass

        self.assertEqual(enviada["reply"], "Encontré un audio.")
        self.assertEqual(enviada["tools"][0]["call"], 'buscar_archivos({"tipo":"audio"})')
        self.assertEqual(
            enviada["tools"][0]["result"],
            "Ruta encontrada: C:/Audio/demo.mp3",
        )
        self.assertEqual(
            [mensaje["content"] for mensaje in historial["messages"]],
            ["Hola", "Encontré un audio."],
        )
        self.assertEqual(
            historial["messages"][1]["tools"],
            enviada["tools"],
        )
        self.assertTrue(historiales_modelo[1])
        self.assertEqual(
            [mensaje["content"] for mensaje in historiales_modelo[1]],
            ["Hola", "Encontré un audio."],
        )
        self.assertEqual(historiales_modelo[1][1]["tools"], enviada["tools"])
        self.assertEqual(
            set(historiales_modelo[1][0]),
            {"role", "content"},
        )
        self.assertEqual(
            set(historiales_modelo[1][1]),
            {"role", "content", "tools"},
        )

    def test_chat_confirma_recepcion_y_reintenta_sin_duplicar(self):
        sesion = "0b4c6676-4453-4ad0-8855-470c6fbab554"
        mensaje_id = "mensaje-movil-1"
        iniciado = threading.Event()
        continuar = threading.Event()
        respuestas = []
        errores = []

        def procesar(_mensaje, _historial, on_tool_result=None):
            iniciado.set()
            if not continuar.wait(timeout=5):
                raise TimeoutError("La prueba no liberó el procesamiento.")
            if on_tool_result:
                on_tool_result("cerrar_proceso()", "Proceso cerrado.", True)
            return "Listo.", ["cerrar_proceso()"]

        def enviar():
            try:
                with self._solicitar(
                    "/api/chat",
                    "POST",
                    {
                        "session_id": sesion,
                        "message": "Cierra Editor",
                        "client_message_id": mensaje_id,
                    },
                    self.TOKEN,
                ) as respuesta:
                    respuestas.append(json.loads(respuesta.read().decode("utf-8")))
            except Exception as error:
                errores.append(error)

        with (
            patch("rubi_core.agent.procesar_mensaje", side_effect=procesar) as ejecutar,
            patch("rubi_core.agent.semilla", return_value=[]),
            patch("rubi_core.presencia.registrar_interaccion"),
        ):
            hilo = threading.Thread(target=enviar)
            hilo.start()
            try:
                self.assertTrue(iniciado.wait(timeout=5))
                with self._solicitar(
                    "/api/chat?session_id=" + sesion,
                    token=self.TOKEN,
                ) as respuesta:
                    historial_pendiente = json.loads(
                        respuesta.read().decode("utf-8")
                    )
                self.assertEqual(
                    historial_pendiente["messages"][-1]["id"],
                    mensaje_id,
                )

                with self._solicitar(
                    "/api/chat",
                    "POST",
                    {
                        "session_id": sesion,
                        "message": "Cierra Editor",
                        "client_message_id": mensaje_id,
                    },
                    self.TOKEN,
                ) as respuesta:
                    duplicado = json.loads(respuesta.read().decode("utf-8"))
                    self.assertEqual(respuesta.status, 202)
                self.assertEqual(duplicado["status"], "received")
            finally:
                continuar.set()
                hilo.join(timeout=5)

            self.assertFalse(hilo.is_alive())
            self.assertEqual(errores, [])
            self.assertEqual(len(respuestas), 1)
            self.assertEqual(respuestas[0]["reply"], "Listo.")

            with self._solicitar(
                "/api/chat",
                "POST",
                {
                    "session_id": sesion,
                    "message": "Cierra Editor",
                    "client_message_id": mensaje_id,
                },
                self.TOKEN,
            ) as respuesta:
                repetida = json.loads(respuesta.read().decode("utf-8"))

        self.assertEqual(repetida["reply"], "Listo.")
        ejecutar.assert_called_once()

    def test_rechaza_estado_de_presencia_no_admitido(self):
        with self.assertRaises(HTTPError) as error:
            self._solicitar(
                "/api/presence",
                "PUT",
                {"status": "ubicación exacta"},
                self.TOKEN,
            )

        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_rechaza_estado_de_presencia_con_tipo_invalido(self):
        with self.assertRaises(HTTPError) as error:
            self._solicitar(
                "/api/presence",
                "PUT",
                {"status": []},
                self.TOKEN,
            )

        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_rechaza_origen_de_presencia_no_admitido(self):
        with self.assertRaises(HTTPError) as error:
            self._solicitar(
                "/api/presence",
                "PUT",
                {"status": "casa", "source": "gps"},
                self.TOKEN,
            )

        self.assertEqual(error.exception.code, 400)
        error.exception.close()

    def test_presencia_antigua_pasa_a_desconocida(self):
        anterior = (
            datetime.now().astimezone() - timedelta(minutes=16)
        ).isoformat(timespec="seconds")
        with closing(rubi_state.conectar()) as conexion:
            with conexion:
                conexion.executemany(
                    "INSERT INTO app_meta (clave, valor) VALUES (?, ?)",
                    [
                        ("mobile_presence", "fuera"),
                        ("mobile_presence_updated_at", anterior),
                    ],
                )
        with self._solicitar(
            "/api/presence", token=self.TOKEN
        ) as respuesta:
            presencia = json.loads(respuesta.read().decode("utf-8"))

        self.assertEqual(presencia["status"], "desconocido")

    def test_acceso_remoto_requiere_tls(self):
        with patch.dict(
            "os.environ",
            {"RUBI_MOBILE_TLS_CERT": "", "RUBI_MOBILE_TLS_KEY": ""},
        ):
            with self.assertRaisesRegex(ValueError, "requiere TLS"):
                app_movil.crear_servidor(
                    host="192.168.1.20",
                    puerto=0,
                    token=self.TOKEN,
                )

    def test_servidor_local_permite_http_y_cierra_el_socket(self):
        servidor = app_movil.crear_servidor(
            host="127.0.0.1",
            puerto=0,
            token=self.TOKEN,
        )
        try:
            self.assertEqual(servidor.server_address[0], "127.0.0.1")
        finally:
            servidor.server_close()


if __name__ == "__main__":
    unittest.main()
