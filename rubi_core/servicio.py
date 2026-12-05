"""Foreground-managed Windows service for local calendar reminders."""

import time
from datetime import datetime

from herramientas.calendario import (
    asegurar_archivo_calendario,
    completar_recordatorio,
    eventos_para_recordar,
    reservar_recordatorio,
)
from herramientas.notificaciones import notificar

from .monitoreo import EventoMonitor, GestorMonitores
from .presencia import iniciar_sesion, cerrar_sesion
from .proactividad import (
    asegurar_archivo_proactividad,
    cargar_configuracion,
    motivo_para_aplazar,
    politica_actual,
)
from .observador_pc import crear_observador_pc
from .observacion_pc import leer_observacion_pc, proceso_sigue_abierto


def revisar_calendario(cancelar, notificador=notificar, ahora=None):
    if ahora is None:
        ahora = datetime.now().astimezone()
    configuracion, ultima_interaccion, notificaciones_hoy = politica_actual(ahora)
    if not configuracion["habilitada"]:
        return []
    observaciones = []
    for evento in eventos_para_recordar(ahora):
        if cancelar.is_set():
            break
        motivo = motivo_para_aplazar(
            configuracion,
            ahora,
            ultima_interaccion,
            notificaciones_hoy,
        )
        if motivo:
            continue
        if not reservar_recordatorio(evento):
            continue
        inicio = datetime.fromisoformat(evento["inicio"])
        mensaje = "%s — %s" % (
            inicio.strftime("%Y-%m-%d %H:%M"),
            evento["titulo"],
        )
        resultado = notificador("Rubi · Recordatorio", mensaje)
        if not isinstance(resultado, str) or resultado.startswith("Error:"):
            error = resultado if isinstance(resultado, str) else "respuesta inválida"
            completar_recordatorio(evento, error=error)
            observaciones.append(
                EventoMonitor(
                    "recordatorio_error",
                    "No se pudo enviar %s: %s" % (evento["titulo"], error),
                    {"evento_id": evento["id"], "inicio": evento["inicio"]},
                )
            )
            break
        completar_recordatorio(evento)
        observaciones.append(
            EventoMonitor(
                "recordatorio",
                "Notificado: %s" % evento["titulo"],
                {"evento_id": evento["id"], "inicio": evento["inicio"]},
            )
        )
        break
    return observaciones


def crear_gestor_calendario(intervalo_segundos=30, notificador=notificar):
    gestor = GestorMonitores(trabajadores=1)
    gestor.registrar(
        "calendario_local",
        intervalo_segundos,
        lambda cancelar: revisar_calendario(cancelar, notificador),
        habilitado=True,
    )
    return gestor


def crear_gestor_servicio(
    intervalo_calendario=30,
    notificador=notificar,
    lector_pc=leer_observacion_pc,
    proceso_abierto=proceso_sigue_abierto,
):
    gestor = GestorMonitores(trabajadores=1)
    gestor.registrar(
        "calendario_local",
        intervalo_calendario,
        lambda cancelar: revisar_calendario(cancelar, notificador),
        habilitado=True,
    )
    politica_pc = cargar_configuracion()["observacion_pc"]
    gestor.registrar(
        "observacion_pc",
        politica_pc["intervalo_segundos"],
        crear_observador_pc(
            lector=lector_pc,
            proceso_abierto=proceso_abierto,
            notificador=notificador,
        ),
        habilitado=True,
    )
    return gestor


def ejecutar_servicio(intervalo_segundos=30):
    iniciar_sesion("servicio")
    try:
        asegurar_archivo_calendario()
        configuracion = asegurar_archivo_proactividad()
        gestor = crear_gestor_servicio(intervalo_segundos)
        gestor.iniciar()
        if configuracion["habilitada"]:
            if configuracion["observacion_pc"]["habilitado"]:
                print(
                    "Rubi está pendiente del calendario y observando el equipo. "
                    "Ctrl+C para detener."
                )
            else:
                print("Rubi está pendiente del calendario. Ctrl+C para detener.")
        else:
            print(
                "La proactividad está pausada en proactividad.json. "
                "Puedes activarla allí sin reiniciar el servicio. Ctrl+C para detener."
            )
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nServicio de Rubi detenido.")
        finally:
            gestor.detener()
    finally:
        cerrar_sesion("servicio")
    return 0
