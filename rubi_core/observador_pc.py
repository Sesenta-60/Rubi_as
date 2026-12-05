"""Periodic local activity and resource observations for the resident service."""

from datetime import datetime

from herramientas.notificaciones import notificar

from .monitoreo import EventoMonitor
from .observacion_pc import leer_observacion_pc, proceso_sigue_abierto
from .proactividad import motivo_para_aplazar, politica_actual
from . import rutinas

_APLICACIONES_DE_BLOQUEO = {
    "lockapp",
    "logonui",
}


def crear_observador_pc(
    lector=leer_observacion_pc,
    proceso_abierto=proceso_sigue_abierto,
    notificador=notificar,
    ahora_fn=None,
    elegir_intervalo=rutinas.random.randint,
):
    estado = {
        "ultima_aplicacion": None,
        "ultimo_pid": None,
        "inactividad_notificada": False,
        "muestras_altas": {},
        "alertas_recursos": set(),
    }

    def observar(cancelar):
        if cancelar.is_set():
            return []
        ahora = (
            ahora_fn()
            if ahora_fn
            else datetime.now().astimezone()
        )
        configuracion, ultima_interaccion, notificaciones_hoy = politica_actual(ahora)
        politica_pc = configuracion["observacion_pc"]
        if not politica_pc["habilitado"]:
            return []

        datos = lector()
        eventos = []
        aplicacion = datos.get("aplicacion")
        pid = datos.get("pid")
        inactividad = max(0, int(datos.get("inactividad_segundos", 0)))

        if aplicacion and aplicacion.casefold() not in _APLICACIONES_DE_BLOQUEO:
            if aplicacion != estado["ultima_aplicacion"]:
                eventos.append(
                    EventoMonitor(
                        "aplicacion_activa",
                        "Aplicación en primer plano: %s" % aplicacion,
                        {"aplicacion": aplicacion},
                    )
                )
            estado["ultima_aplicacion"] = aplicacion
            estado["ultimo_pid"] = pid

        recursos = {
            "cpu_pct": datos.get("cpu_pct"),
            "memoria_pct": datos.get("memoria_pct"),
            "temperatura_acpi_c": datos.get("temperatura_acpi_c"),
            "temperatura_gpu_c": datos.get("temperatura_gpu_c"),
        }
        valores = [
            "CPU %s%%" % recursos["cpu_pct"]
            if recursos["cpu_pct"] is not None else "CPU sin lectura",
            "memoria %s%%" % recursos["memoria_pct"]
            if recursos["memoria_pct"] is not None else "memoria sin lectura",
            "ACPI %s °C" % recursos["temperatura_acpi_c"]
            if recursos["temperatura_acpi_c"] is not None
            else "temperatura ACPI no disponible",
            "GPU %s °C" % recursos["temperatura_gpu_c"]
            if recursos["temperatura_gpu_c"] is not None
            else "temperatura GPU no disponible",
        ]
        eventos.append(
            EventoMonitor(
                "muestra_recursos",
                " | ".join(valores),
                {
                    **recursos,
                    "temperaturas_disponibles": bool(
                        datos.get("temperaturas_disponibles")
                    ),
                },
            )
        )

        candidatos = []
        umbral_inactividad = politica_pc["alerta_inactividad_minutos"] * 60
        if not umbral_inactividad or inactividad < umbral_inactividad:
            estado["inactividad_notificada"] = False
        elif (
            umbral_inactividad
            and not estado["inactividad_notificada"]
            and estado["ultima_aplicacion"]
            and proceso_abierto(
                estado["ultimo_pid"],
                estado["ultima_aplicacion"],
            )
        ):
            minutos = inactividad // 60
            candidatos.append(
                (
                    "inactividad",
                    "El equipo lleva %d minutos sin actividad; %s sigue abierto."
                    % (minutos, estado["ultima_aplicacion"]),
                    {"aplicacion": estado["ultima_aplicacion"], "minutos": minutos},
                )
            )

        umbrales = (
            ("cpu_pct", politica_pc["umbral_cpu_pct"], "CPU"),
            ("memoria_pct", politica_pc["umbral_memoria_pct"], "memoria"),
            ("temperatura_acpi_c", politica_pc["umbral_temperatura_c"], "sensor ACPI"),
            ("temperatura_gpu_c", politica_pc["umbral_temperatura_c"], "GPU"),
        )
        cantidad_muestras = politica_pc["muestras_alerta"]
        for clave, limite, etiqueta in umbrales:
            valor = recursos[clave]
            if valor is None or valor < limite:
                estado["muestras_altas"][clave] = 0
                estado["alertas_recursos"].discard(clave)
                continue
            muestras = estado["muestras_altas"].get(clave, 0) + 1
            estado["muestras_altas"][clave] = muestras
            if (
                muestras >= cantidad_muestras
                and clave not in estado["alertas_recursos"]
            ):
                unidad = " °C" if clave.endswith("_c") else "%"
                candidatos.append(
                    (
                        clave,
                        "%s está en %s%s de forma sostenida."
                        % (etiqueta, valor, unidad),
                        {"metrica": clave, "valor": valor, "umbral": limite},
                    )
                )

        recordatorios_rutina = rutinas.observar_rutinas(
            ahora,
            inactividad,
            configuracion,
            elegir_intervalo=elegir_intervalo,
        )
        if not candidatos and recordatorios_rutina:
            candidatos.append(recordatorios_rutina[0])

        if not candidatos:
            return eventos

        motivo = motivo_para_aplazar(
            configuracion,
            ahora,
            ultima_interaccion,
            notificaciones_hoy,
        )
        if motivo:
            return eventos
        mensaje = "\n".join(candidato[1] for candidato in candidatos)
        rutina = candidatos[0][0] in (
            "recordatorio_agua",
            "recordatorio_sueno",
        )
        resultado = notificador(
            "Rubi · Rutina amable" if rutina else "Rubi · Aviso del equipo",
            mensaje,
        )
        if isinstance(resultado, str) and not resultado.startswith("Error:"):
            tipo = candidatos[0][0] if rutina else "alerta_pc"
            resumen = (
                "Recordatorio enviado: "
                if rutina
                else "Aviso enviado: "
            ) + "; ".join(candidato[1] for candidato in candidatos)
        else:
            tipo = candidatos[0][0] + "_error" if rutina else "alerta_pc_error"
            detalle = resultado if isinstance(resultado, str) else "respuesta inválida"
            resumen = "No se pudo enviar el aviso: %s" % detalle
        if rutina:
            rutinas.registrar_intento(
                candidatos[0],
                ahora,
                configuracion,
                elegir_intervalo=elegir_intervalo,
            )
        eventos.append(
            EventoMonitor(
                tipo,
                resumen,
                {
                    "alertas": [
                        {
                            "tipo": candidato[0],
                            **candidato[2],
                        }
                        for candidato in candidatos
                    ]
                },
            )
        )
        if any(candidato[0] == "inactividad" for candidato in candidatos):
            estado["inactividad_notificada"] = True
        if not rutina:
            estado["alertas_recursos"].update(
                candidato[0]
                for candidato in candidatos
                if candidato[0] != "inactividad"
            )
        return eventos

    return observar
