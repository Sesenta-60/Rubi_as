"""Authenticated local API for Rubi's companion mobile app."""

import ipaddress
import json
import logging
import os
import re
import secrets
import ssl
import threading
import uuid
from contextlib import closing
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import rubi_state

MAX_BODY_BYTES = 8192
MAX_MESSAGE_CHARACTERS = 2000
MAX_HISTORY_MESSAGES = 40
MAX_TOOL_TRACE_ITEMS = 12
MAX_TOOL_TRACE_CALL_CHARACTERS = 300
MAX_TOOL_TRACE_RESULT_CHARACTERS = 600
PRESENCIAS = {"casa", "fuera", "desconocido"}
ORIGENES_PRESENCIA = {"manual", "geofence"}
_LLM_SEMAPHORE = threading.BoundedSemaphore(1)


def _ahora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _normalizar_sesion(valor):
    try:
        return str(uuid.UUID(str(valor)))
    except (ValueError, TypeError, AttributeError):
        return None


def _normalizar_id_mensaje(valor):
    if (
        isinstance(valor, str)
        and re.fullmatch(r"[A-Za-z0-9._-]{1,100}", valor)
    ):
        return valor
    return None


def _leer_presencia():
    from .presencia import leer_presencia_movil

    return leer_presencia_movil()


def _guardar_presencia(estado, origen="manual"):
    actualizado = _ahora()
    with closing(rubi_state.conectar()) as conexion:
        with conexion:
            conexion.executemany(
                """
                INSERT INTO app_meta (clave, valor) VALUES (?, ?)
                ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor
                """,
                [
                    ("mobile_presence", estado),
                    ("mobile_presence_updated_at", actualizado),
                    ("mobile_presence_source", origen),
                ],
            )
    return {"status": estado, "updated_at": actualizado, "source": origen}


def _sanitizar_traza(items):
    if not isinstance(items, list):
        return []
    traza = []
    for item in items[:MAX_TOOL_TRACE_ITEMS]:
        if not isinstance(item, dict):
            continue
        llamada = item.get("call")
        resultado = item.get("result")
        if not isinstance(llamada, str) or not isinstance(resultado, str):
            continue
        traza.append({
            "call": llamada[:MAX_TOOL_TRACE_CALL_CHARACTERS],
            "result": resultado[:MAX_TOOL_TRACE_RESULT_CHARACTERS],
            "succeeded": bool(item.get("succeeded")),
        })
    return traza


def _leer_historial(session_id):
    with closing(rubi_state.conectar()) as conexion:
        fila = conexion.execute(
            "SELECT history_json FROM mobile_conversations WHERE id = ?",
            (session_id,),
        ).fetchone()
    if not fila:
        return []
    historial = json.loads(fila["history_json"])
    if not isinstance(historial, list):
        raise ValueError("El historial móvil guardado no es válido.")
    resultado = []
    for item in historial:
        if (
            not isinstance(item, dict)
            or item.get("role") not in ("user", "assistant")
            or not isinstance(item.get("content"), str)
        ):
            continue
        mensaje = {"role": item["role"], "content": item["content"]}
        if isinstance(item.get("id"), str):
            mensaje["id"] = item["id"]
        if item["role"] == "assistant":
            mensaje["tools"] = _sanitizar_traza(item.get("tools", []))
        resultado.append(mensaje)
    return resultado[-MAX_HISTORY_MESSAGES:]


def _guardar_historial(session_id, historial):
    actualizado = _ahora()
    contenido = json.dumps(
        historial[-MAX_HISTORY_MESSAGES:],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    with closing(rubi_state.conectar()) as conexion:
        with conexion:
            conexion.execute(
                """
                INSERT INTO mobile_conversations (id, history_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    history_json = excluded.history_json,
                    updated_at = excluded.updated_at
                """,
                (session_id, contenido, actualizado),
            )


class _ServidorMovilHTTP(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, direccion, token):
        self.token = token
        super().__init__(direccion, _ManejadorMovil)


class _ManejadorMovil(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "RubiMobile"
    sys_version = ""

    def log_message(self, formato, *argumentos):
        logging.info("Rubi mobile API: " + formato, *argumentos)

    def _json(self, codigo, contenido):
        cuerpo = json.dumps(contenido, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(cuerpo)
        self.close_connection = True

    def _autorizado(self):
        esquema, separador, token = self.headers.get("Authorization", "").partition(" ")
        return (
            separador
            and esquema.casefold() == "bearer"
            and secrets.compare_digest(token, self.server.token)
        )

    def _leer_json(self):
        tipo = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        if tipo != "application/json":
            raise ValueError("Content-Type debe ser application/json.")
        try:
            longitud = int(self.headers.get("Content-Length", ""))
        except ValueError as error:
            raise ValueError("Content-Length no es válido.") from error
        if longitud < 1 or longitud > MAX_BODY_BYTES:
            raise ValueError("El tamaño del mensaje no es válido.")
        try:
            contenido = self.rfile.read(longitud).decode("utf-8")
            datos = json.loads(contenido)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError("El cuerpo debe contener JSON UTF-8 válido.") from error
        if not isinstance(datos, dict):
            raise ValueError("El cuerpo JSON debe ser un objeto.")
        return datos

    def do_GET(self):
        if not self._autorizado():
            self._json(401, {"error": "Autenticación requerida."})
            return

        ruta = urlsplit(self.path)
        if ruta.path == "/api/health":
            self._json(200, {"status": "ok", "assistant": "Rubi"})
            return
        if ruta.path == "/api/presence":
            try:
                self._json(200, _leer_presencia())
            except Exception:
                logging.exception("No se pudo leer la presencia móvil.")
                self._json(500, {"error": "No se pudo leer la presencia."})
            return
        if ruta.path == "/api/calendar/upcoming":
            try:
                from herramientas.calendario import eventos_futuros

                self._json(200, {"events": eventos_futuros()})
            except Exception:
                logging.exception("No se pudieron leer recordatorios del calendario móvil.")
                self._json(500, {"error": "No se pudieron leer los recordatorios."})
            return
        if ruta.path == "/api/chat":
            parametros = parse_qs(ruta.query)
            session_id = _normalizar_sesion(
                parametros.get("session_id", [""])[0]
            )
            if parametros.get("session_id") and session_id is None:
                self._json(400, {"error": "El identificador de sesión no es válido."})
                return
            session_id = session_id or str(uuid.uuid4())
            try:
                historial = _leer_historial(session_id)
            except (ValueError, json.JSONDecodeError):
                logging.exception("El historial móvil guardado no es válido.")
                self._json(500, {"error": "No se pudo leer el historial."})
                return
            self._json(
                200,
                {"session_id": session_id, "messages": historial},
            )
            return
        self._json(404, {"error": "Ruta no encontrada."})

    def do_PUT(self):
        if not self._autorizado():
            self._json(401, {"error": "Autenticación requerida."})
            return
        if urlsplit(self.path).path != "/api/presence":
            self._json(404, {"error": "Ruta no encontrada."})
            return
        try:
            datos = self._leer_json()
        except ValueError as error:
            self._json(400, {"error": str(error)})
            return
        estado = datos.get("status")
        origen = datos.get("source", "manual")
        if not isinstance(estado, str) or estado not in PRESENCIAS:
            self._json(
                400,
                {"error": "status debe ser casa, fuera o desconocido."},
            )
            return
        if not isinstance(origen, str) or origen not in ORIGENES_PRESENCIA:
            self._json(
                400,
                {"error": "source debe ser manual o geofence."},
            )
            return
        try:
            self._json(200, _guardar_presencia(estado, origen))
        except Exception:
            logging.exception("No se pudo guardar la presencia móvil.")
            self._json(500, {"error": "No se pudo guardar la presencia."})

    def do_POST(self):
        if not self._autorizado():
            self._json(401, {"error": "Autenticación requerida."})
            return
        if urlsplit(self.path).path != "/api/chat":
            self._json(404, {"error": "Ruta no encontrada."})
            return
        try:
            datos = self._leer_json()
        except ValueError as error:
            self._json(400, {"error": str(error)})
            return

        texto = datos.get("message")
        if not isinstance(texto, str) or not texto.strip():
            self._json(400, {"error": "Escribe un mensaje antes de enviarlo."})
            return
        texto = texto.strip()
        if len(texto) > MAX_MESSAGE_CHARACTERS:
            self._json(
                400,
                {
                    "error": "El mensaje no puede superar %d caracteres."
                    % MAX_MESSAGE_CHARACTERS
                },
            )
            return

        session_id = _normalizar_sesion(datos.get("session_id"))
        if datos.get("session_id") and session_id is None:
            self._json(400, {"error": "El identificador de sesión no es válido."})
            return
        session_id = session_id or str(uuid.uuid4())
        message_id = _normalizar_id_mensaje(datos.get("client_message_id"))
        if datos.get("client_message_id") and message_id is None:
            self._json(400, {"error": "El identificador del mensaje no es válido."})
            return
        message_id = message_id or str(uuid.uuid4())

        def responder_mensaje_existente(historial):
            for indice, item in enumerate(historial):
                if item.get("id") != message_id or item.get("role") != "user":
                    continue
                if item.get("content") != texto:
                    return 409, {
                        "error": "El identificador ya pertenece a otro mensaje."
                    }
                if (
                    indice + 1 < len(historial)
                    and historial[indice + 1].get("role") == "assistant"
                ):
                    respuesta_guardada = historial[indice + 1]
                    return 200, {
                        "session_id": session_id,
                        "reply": respuesta_guardada["content"],
                        "tools": respuesta_guardada.get("tools", []),
                    }
                return 202, {
                    "status": "received",
                    "session_id": session_id,
                    "message_id": message_id,
                }
            return None

        try:
            historial = _leer_historial(session_id)
            existente = responder_mensaje_existente(historial)
            if existente:
                self._json(*existente)
                return
        except (ValueError, json.JSONDecodeError):
            logging.exception("El historial móvil guardado no es válido.")
            self._json(500, {"error": "No se pudo leer el historial."})
            return

        if not _LLM_SEMAPHORE.acquire(timeout=1):
            self._json(503, {"error": "Rubi está atendiendo otra solicitud."})
            return
        try:
            from .agent import procesar_mensaje
            from .presencia import registrar_interaccion

            registrar_interaccion()
            historial = _leer_historial(session_id)
            existente = responder_mensaje_existente(historial)
            if existente:
                self._json(*existente)
                return
            historial.append({
                "role": "user",
                "content": texto,
                "id": message_id,
            })
            historial = historial[-MAX_HISTORY_MESSAGES:]
            _guardar_historial(session_id, historial)
            historial_modelo = [
                {
                    "role": mensaje["role"],
                    "content": mensaje["content"],
                    **(
                        {"tools": mensaje["tools"]}
                        if mensaje.get("tools")
                        else {}
                    ),
                }
                for mensaje in historial[:-1]
            ]
            traza = []

            def registrar_herramienta(llamada, resultado, exitosa):
                if len(traza) >= MAX_TOOL_TRACE_ITEMS:
                    return
                traza.append({
                    "call": str(llamada)[:MAX_TOOL_TRACE_CALL_CHARACTERS],
                    "result": str(resultado)[:MAX_TOOL_TRACE_RESULT_CHARACTERS],
                    "succeeded": bool(exitosa),
                })

            respuesta, _ = procesar_mensaje(
                texto,
                historial_modelo,
                on_tool_result=registrar_herramienta,
            )
            if not isinstance(respuesta, str) or not respuesta.strip():
                raise RuntimeError("Rubi devolvió una respuesta vacía.")
            respuesta = respuesta.strip()
            historial.append({
                "role": "assistant",
                "content": respuesta,
                "tools": traza,
            })
            historial = historial[-MAX_HISTORY_MESSAGES:]
            _guardar_historial(session_id, historial)
        except Exception:
            logging.exception("Falló una solicitud de chat desde la app móvil.")
            self._json(
                503,
                {"error": "No pude completar el mensaje. Intenta de nuevo."},
            )
            return
        finally:
            _LLM_SEMAPHORE.release()

        self._json(
            200,
            {"session_id": session_id, "reply": respuesta, "tools": traza},
        )


def crear_servidor(host=None, puerto=None, token=None):
    host = host or os.environ.get("RUBI_MOBILE_HOST", "127.0.0.1")
    puerto = puerto or int(os.environ.get("RUBI_MOBILE_PORT", "8765"))
    token = token if token is not None else os.environ.get("RUBI_MOBILE_TOKEN", "")
    if len(token) < 32:
        raise ValueError(
            "Configura RUBI_MOBILE_TOKEN con un secreto aleatorio de al menos 32 caracteres."
        )
    try:
        direccion = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError(
            "RUBI_MOBILE_HOST debe ser una dirección IPv4 explícita."
        ) from error
    if direccion.version != 4 or direccion.is_unspecified:
        raise ValueError(
            "RUBI_MOBILE_HOST debe ser 127.0.0.1 o una IPv4 privada específica."
        )
    remoto = not direccion.is_loopback
    if remoto and not (
        direccion.is_private
        or direccion in ipaddress.ip_network("100.64.0.0/10")
    ):
        raise ValueError("El servidor móvil solo admite direcciones privadas.")

    certificado = os.environ.get("RUBI_MOBILE_TLS_CERT")
    clave = os.environ.get("RUBI_MOBILE_TLS_KEY")
    if bool(certificado) != bool(clave):
        raise ValueError("Configura juntos RUBI_MOBILE_TLS_CERT y RUBI_MOBILE_TLS_KEY.")
    if remoto and not certificado:
        raise ValueError(
            "Para escuchar fuera de localhost se requiere TLS y una IP privada "
            "(por ejemplo, la IP de una VPN personal)."
        )
    contexto = None
    if certificado:
        contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexto.load_cert_chain(certfile=certificado, keyfile=clave)
    servidor = _ServidorMovilHTTP((host, puerto), token)
    if contexto:
        try:
            servidor.socket = contexto.wrap_socket(
                servidor.socket, server_side=True
            )
        except OSError:
            servidor.server_close()
            raise
    return servidor


def ejecutar_servidor():
    try:
        servidor = crear_servidor()
    except (OSError, ValueError) as error:
        print("Error: no pude iniciar el servidor móvil: %s" % error)
        return 1
    host, puerto = servidor.server_address[:2]
    esquema = "https" if os.environ.get("RUBI_MOBILE_TLS_CERT") else "http"
    print(
        "API móvil de Rubi activa en %s://%s:%s. Ctrl+C para detener."
        % (esquema, host, puerto)
    )
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor móvil de Rubi detenido.")
    finally:
        servidor.shutdown()
        servidor.server_close()
    return 0
