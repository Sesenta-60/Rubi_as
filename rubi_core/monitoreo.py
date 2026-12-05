"""Opt-in concurrent polling for trusted, explicitly registered monitors."""

import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timezone

from rubi_state import conectar

MAX_EVENTOS = 10000
MAX_RESUMEN_CARACTERES = 500
MAX_DATOS_EVENTO_CARACTERES = 16000
_LOG = logging.getLogger(__name__)


def _ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class EventoMonitor:
    tipo: str
    resumen: str
    datos: dict = field(default_factory=dict)


@dataclass
class _Monitor:
    id: str
    nombre: str
    intervalo: int
    callback: object
    habilitado: bool
    siguiente_ejecucion: float
    futuro: object = None
    cancelar: object = None


class GestorMonitores:
    """Run registered callbacks concurrently; no monitor starts implicitly."""

    def __init__(self, trabajadores=4):
        if int(trabajadores) < 1:
            raise ValueError("Se necesita al menos un trabajador.")
        self.trabajadores = int(trabajadores)
        self._monitores = {}
        self._bloqueo = threading.RLock()
        self._detener = threading.Event()
        self._planificador = None
        self._ejecutor = None

    def registrar(self, nombre, intervalo_segundos, callback, habilitado=None):
        nombre = str(nombre).strip()
        if not nombre:
            raise ValueError("El monitor necesita un nombre.")
        intervalo_segundos = int(intervalo_segundos)
        if intervalo_segundos < 1:
            raise ValueError("El intervalo debe ser de al menos un segundo.")
        if not callable(callback):
            raise TypeError("El monitor necesita una función ejecutable.")

        ahora = _ahora()
        with self._bloqueo:
            previo = self._monitores.get(nombre)
            if previo and previo.futuro and not previo.futuro.done():
                raise RuntimeError("No se puede reemplazar un monitor que está ejecutándose.")
            with closing(conectar()) as conexion:
                with conexion:
                    existente = conexion.execute(
                        "SELECT id, habilitado FROM monitor_jobs WHERE nombre = ?",
                        (nombre,),
                    ).fetchone()
                    if existente:
                        monitor_id = existente["id"]
                        activo = (
                            bool(existente["habilitado"])
                            if habilitado is None
                            else bool(habilitado)
                        )
                        conexion.execute(
                            """
                            UPDATE monitor_jobs
                            SET intervalo_segundos = ?, habilitado = ?,
                                actualizado_en = ?
                            WHERE id = ?
                            """,
                            (intervalo_segundos, int(activo), ahora, monitor_id),
                        )
                    else:
                        monitor_id = uuid.uuid4().hex
                        activo = bool(habilitado) if habilitado is not None else False
                        conexion.execute(
                            """
                            INSERT INTO monitor_jobs
                                (id, nombre, intervalo_segundos, habilitado, estado, actualizado_en)
                            VALUES (?, ?, ?, ?, 'detenido', ?)
                            """,
                            (monitor_id, nombre, intervalo_segundos, int(activo), ahora),
                        )
            siguiente = time.monotonic()
            if activo and self._planificador and self._planificador.is_alive():
                siguiente += intervalo_segundos
            self._monitores[nombre] = _Monitor(
                id=monitor_id,
                nombre=nombre,
                intervalo=intervalo_segundos,
                callback=callback,
                habilitado=activo,
                siguiente_ejecucion=siguiente,
            )
        return monitor_id

    def habilitar(self, nombre, habilitado=True):
        with self._bloqueo:
            monitor = self._monitores.get(str(nombre))
            if monitor is None:
                raise KeyError("No hay un monitor registrado con ese nombre.")
            monitor.habilitado = bool(habilitado)
            if monitor.habilitado:
                monitor.siguiente_ejecucion = time.monotonic()
            elif monitor.cancelar:
                monitor.cancelar.set()
            estado = "listo" if monitor.habilitado else "deshabilitado"
            if not (self._planificador and self._planificador.is_alive()):
                estado = "detenido" if monitor.habilitado else "deshabilitado"

        with closing(conectar()) as conexion:
            with conexion:
                conexion.execute(
                    """
                    UPDATE monitor_jobs
                    SET habilitado = ?, estado = ?, siguiente_ejecucion = ?,
                        actualizado_en = ?
                    WHERE id = ?
                    """,
                    (
                        int(monitor.habilitado),
                        estado,
                        time.time() if monitor.habilitado else None,
                        _ahora(),
                        monitor.id,
                    ),
                )
        return estado

    def iniciar(self):
        with self._bloqueo:
            if self._planificador and self._planificador.is_alive():
                return
            self._detener.clear()
            self._ejecutor = ThreadPoolExecutor(
                max_workers=self.trabajadores,
                thread_name_prefix="rubi-monitor",
            )
            ahora = time.monotonic()
            for monitor in self._monitores.values():
                monitor.siguiente_ejecucion = ahora
                monitor.futuro = None
                if monitor.habilitado:
                    self._persistir_estado(monitor, "listo")
            self._planificador = threading.Thread(
                target=self._bucle_planificador,
                name="rubi-monitor-scheduler",
                daemon=True,
            )
            self._planificador.start()

    def detener(self, esperar=True):
        self._detener.set()
        with self._bloqueo:
            for monitor in self._monitores.values():
                if monitor.cancelar:
                    monitor.cancelar.set()
            planificador = self._planificador
            ejecutor = self._ejecutor
        if planificador and planificador is not threading.current_thread():
            planificador.join()
        if ejecutor:
            ejecutor.shutdown(wait=esperar)
        with self._bloqueo:
            self._planificador = None
            self._ejecutor = None
            for monitor in self._monitores.values():
                if monitor.habilitado:
                    self._persistir_estado(monitor, "detenido")

    def estado(self):
        with closing(conectar()) as conexion:
            filas = conexion.execute(
                """
                SELECT id, nombre, intervalo_segundos, habilitado, estado,
                       iniciado_en, finalizado_en, siguiente_ejecucion, ultimo_error
                FROM monitor_jobs
                ORDER BY nombre
                """
            ).fetchall()
        return [dict(fila) for fila in filas]

    def eventos(self, limite=50, monitor_id=None):
        try:
            limite = max(1, min(int(limite), 500))
        except (TypeError, ValueError):
            raise ValueError("El límite debe ser un número entre 1 y 500.")
        consulta = """
            SELECT id, monitor_id, observado_en, tipo, resumen, datos_json
            FROM monitor_events
        """
        parametros = []
        if monitor_id:
            consulta += " WHERE monitor_id = ?"
            parametros.append(str(monitor_id))
        consulta += " ORDER BY observado_en DESC LIMIT ?"
        parametros.append(limite)
        with closing(conectar()) as conexion:
            filas = conexion.execute(consulta, parametros).fetchall()
        return [
            {
                "id": fila["id"],
                "monitor_id": fila["monitor_id"],
                "observado_en": fila["observado_en"],
                "tipo": fila["tipo"],
                "resumen": fila["resumen"],
                "datos": json.loads(fila["datos_json"]),
            }
            for fila in filas
        ]

    def _bucle_planificador(self):
        while not self._detener.is_set():
            ahora = time.monotonic()
            with self._bloqueo:
                for monitor in self._monitores.values():
                    if (
                        monitor.habilitado
                        and monitor.futuro is None
                        and monitor.siguiente_ejecucion <= ahora
                    ):
                        monitor.cancelar = threading.Event()
                        monitor.futuro = self._ejecutor.submit(
                            self._ejecutar_monitor, monitor, monitor.cancelar
                        )
            self._detener.wait(0.2)

    def _ejecutar_monitor(self, monitor, cancelar):
        iniciado = _ahora()
        self._persistir_estado(monitor, "ejecutando", iniciado_en=iniciado)
        error = None
        try:
            resultados = monitor.callback(cancelar)
            if resultados is None:
                resultados = []
            if isinstance(resultados, (str, bytes, dict)):
                raise TypeError("El monitor debe devolver una lista de EventoMonitor.")
            self._guardar_eventos(monitor.id, resultados)
        except Exception as excepcion:
            error = "%s: %s" % (type(excepcion).__name__, excepcion)
            _LOG.error("Falló el monitor %s: %s", monitor.nombre, error)
        finally:
            with self._bloqueo:
                detenido = self._detener.is_set()
                habilitado = monitor.habilitado
                monitor.futuro = None
                monitor.cancelar = None
                monitor.siguiente_ejecucion = (
                    time.monotonic() + monitor.intervalo
                    if habilitado and not detenido
                    else float("inf")
                )
                if detenido:
                    estado = "detenido"
                elif not habilitado:
                    estado = "deshabilitado"
                else:
                    estado = "error" if error else "listo"
            self._persistir_estado(
                monitor,
                estado,
                finalizado_en=_ahora(),
                siguiente_ejecucion=(
                    time.time() + monitor.intervalo
                    if habilitado and not detenido
                    else None
                ),
                ultimo_error=error if error else "",
            )

    def _guardar_eventos(self, monitor_id, eventos):
        preparados = []
        for evento in eventos:
            if not isinstance(evento, EventoMonitor):
                raise TypeError("Cada resultado debe ser una instancia de EventoMonitor.")
            tipo = str(evento.tipo).strip()
            resumen = str(evento.resumen).strip()
            if not tipo or len(tipo) > 80:
                raise ValueError("El tipo del evento debe tener entre 1 y 80 caracteres.")
            if not resumen or len(resumen) > MAX_RESUMEN_CARACTERES:
                raise ValueError(
                    "El resumen del evento debe tener entre 1 y %d caracteres."
                    % MAX_RESUMEN_CARACTERES
                )
            if not isinstance(evento.datos, dict):
                raise TypeError("Los datos del evento deben ser un objeto.")
            datos = json.dumps(evento.datos, ensure_ascii=False)
            if len(datos) > MAX_DATOS_EVENTO_CARACTERES:
                raise ValueError("Los datos del evento exceden el límite permitido.")
            preparados.append((uuid.uuid4().hex, monitor_id, _ahora(), tipo, resumen, datos))

        if not preparados:
            return
        with closing(conectar()) as conexion:
            with conexion:
                conexion.executemany(
                    """
                    INSERT INTO monitor_events
                        (id, monitor_id, observado_en, tipo, resumen, datos_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    preparados,
                )
                conexion.execute(
                    """
                    DELETE FROM monitor_events
                    WHERE id NOT IN (
                        SELECT id FROM monitor_events
                        ORDER BY observado_en DESC LIMIT ?
                    )
                    """,
                    (MAX_EVENTOS,),
                )

    @staticmethod
    def _persistir_estado(
        monitor,
        estado,
        iniciado_en=None,
        finalizado_en=None,
        siguiente_ejecucion=None,
        ultimo_error=None,
    ):
        with closing(conectar()) as conexion:
            with conexion:
                conexion.execute(
                    """
                    UPDATE monitor_jobs
                    SET estado = ?,
                        iniciado_en = COALESCE(?, iniciado_en),
                        finalizado_en = COALESCE(?, finalizado_en),
                        siguiente_ejecucion = ?,
                        ultimo_error = COALESCE(?, ultimo_error),
                        actualizado_en = ?
                    WHERE id = ?
                    """,
                    (
                        estado,
                        iniciado_en,
                        finalizado_en,
                        siguiente_ejecucion,
                        ultimo_error,
                        _ahora(),
                        monitor.id,
                    ),
                )
