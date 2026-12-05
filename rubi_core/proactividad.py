"""Local policy and user-facing history for proactive calendar reminders."""

import json
import os
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path

from rubi_state import PROACTIVITY_PATH, conectar

CONFIGURACION_POR_DEFECTO = {
    "version": 1,
    "habilitada": True,
    "horas_silencio": {
        "habilitado": True,
        "desde": "22:00",
        "hasta": "08:00",
    },
    "pausa_tras_interaccion_minutos": 2,
    "max_notificaciones_dia": 5,
    "observacion_pc": {
        "habilitado": True,
        "intervalo_segundos": 60,
        "alerta_inactividad_minutos": 30,
        "umbral_cpu_pct": 90,
        "umbral_memoria_pct": 90,
        "umbral_temperatura_c": 85,
        "muestras_alerta": 3,
    },
    "rutinas": {
        "agua": {
            "habilitada": True,
            "intervalo_minutos_min": 90,
            "intervalo_minutos_max": 150,
            "max_avisos_dia": 2,
        },
        "sueno": {
            "habilitada": True,
            "noches_minimas": 4,
            "historial_dias": 14,
            "margen_minutos": 30,
        },
    },
}


def _hora(valor, campo):
    try:
        resultado = datetime.strptime(str(valor), "%H:%M").time()
    except ValueError as error:
        raise ValueError("%s debe usar formato HH:MM." % campo) from error
    if resultado.strftime("%H:%M") != valor:
        raise ValueError("%s debe usar formato HH:MM." % campo)
    return resultado


def _validar_configuracion(datos):
    if (
        not isinstance(datos, dict)
        or type(datos.get("version")) is not int
        or datos["version"] != 1
    ):
        raise ValueError("proactividad.json debe ser un objeto con version: 1.")
    if not isinstance(datos.get("habilitada"), bool):
        raise ValueError("'habilitada' debe ser true o false.")
    silencio = datos.get("horas_silencio")
    if not isinstance(silencio, dict):
        raise ValueError("'horas_silencio' debe ser un objeto.")
    if not isinstance(silencio.get("habilitado"), bool):
        raise ValueError("'horas_silencio.habilitado' debe ser true o false.")
    desde = str(silencio.get("desde", ""))
    hasta = str(silencio.get("hasta", ""))
    if _hora(desde, "horas_silencio.desde") == _hora(
        hasta, "horas_silencio.hasta"
    ):
        raise ValueError("Las horas de silencio no pueden ser iguales.")

    pausa = datos.get("pausa_tras_interaccion_minutos")
    limite = datos.get("max_notificaciones_dia")
    if type(pausa) is not int or type(limite) is not int:
        raise ValueError("La pausa y el límite diario deben ser números enteros.")
    if not 0 <= pausa <= 1440:
        raise ValueError("La pausa debe estar entre 0 y 1440 minutos.")
    if not 0 <= limite <= 100:
        raise ValueError("El límite diario debe estar entre 0 y 100.")
    observacion = datos.get(
        "observacion_pc",
        CONFIGURACION_POR_DEFECTO["observacion_pc"],
    )
    if not isinstance(observacion, dict):
        raise ValueError("'observacion_pc' debe ser un objeto.")
    if not isinstance(observacion.get("habilitado"), bool):
        raise ValueError("'observacion_pc.habilitado' debe ser true o false.")
    valores_observacion = {}
    for clave in (
        "intervalo_segundos",
        "alerta_inactividad_minutos",
        "umbral_cpu_pct",
        "umbral_memoria_pct",
        "umbral_temperatura_c",
        "muestras_alerta",
    ):
        valor = observacion.get(
            clave,
            CONFIGURACION_POR_DEFECTO["observacion_pc"][clave],
        )
        if type(valor) is not int:
            raise ValueError("observacion_pc.%s debe ser un entero." % clave)
        valores_observacion[clave] = valor
    limites = {
        "intervalo_segundos": (15, 3600),
        "alerta_inactividad_minutos": (0, 1440),
        "umbral_cpu_pct": (1, 100),
        "umbral_memoria_pct": (1, 100),
        "umbral_temperatura_c": (50, 120),
        "muestras_alerta": (1, 20),
    }
    for clave, (minimo, maximo) in limites.items():
        if not minimo <= valores_observacion[clave] <= maximo:
            raise ValueError(
                "observacion_pc.%s debe estar entre %d y %d."
                % (clave, minimo, maximo)
            )
    rutinas = datos.get("rutinas", CONFIGURACION_POR_DEFECTO["rutinas"])
    if not isinstance(rutinas, dict):
        raise ValueError("'rutinas' debe ser un objeto.")
    agua = rutinas.get("agua", CONFIGURACION_POR_DEFECTO["rutinas"]["agua"])
    sueno = rutinas.get("sueno", CONFIGURACION_POR_DEFECTO["rutinas"]["sueno"])
    if not isinstance(agua, dict) or not isinstance(sueno, dict):
        raise ValueError("'rutinas.agua' y 'rutinas.sueno' deben ser objetos.")
    if not isinstance(agua.get("habilitada"), bool):
        raise ValueError("'rutinas.agua.habilitada' debe ser true o false.")
    if not isinstance(sueno.get("habilitada"), bool):
        raise ValueError("'rutinas.sueno.habilitada' debe ser true o false.")
    valores_agua = {}
    for clave in (
        "intervalo_minutos_min",
        "intervalo_minutos_max",
        "max_avisos_dia",
    ):
        valor = agua.get(
            clave,
            CONFIGURACION_POR_DEFECTO["rutinas"]["agua"][clave],
        )
        if type(valor) is not int:
            raise ValueError("rutinas.agua.%s debe ser un entero." % clave)
        valores_agua[clave] = valor
    limites_agua = {
        "intervalo_minutos_min": (30, 360),
        "intervalo_minutos_max": (30, 360),
        "max_avisos_dia": (0, 5),
    }
    for clave, (minimo, maximo) in limites_agua.items():
        if not minimo <= valores_agua[clave] <= maximo:
            raise ValueError(
                "rutinas.agua.%s debe estar entre %d y %d."
                % (clave, minimo, maximo)
            )
    if valores_agua["intervalo_minutos_min"] > valores_agua["intervalo_minutos_max"]:
        raise ValueError(
            "El intervalo mínimo de agua no puede superar el máximo."
        )
    valores_sueno = {}
    for clave in ("noches_minimas", "historial_dias", "margen_minutos"):
        valor = sueno.get(
            clave,
            CONFIGURACION_POR_DEFECTO["rutinas"]["sueno"][clave],
        )
        if type(valor) is not int:
            raise ValueError("rutinas.sueno.%s debe ser un entero." % clave)
        valores_sueno[clave] = valor
    limites_sueno = {
        "noches_minimas": (2, 30),
        "historial_dias": (7, 60),
        "margen_minutos": (10, 120),
    }
    for clave, (minimo, maximo) in limites_sueno.items():
        if not minimo <= valores_sueno[clave] <= maximo:
            raise ValueError(
                "rutinas.sueno.%s debe estar entre %d y %d."
                % (clave, minimo, maximo)
            )
    if valores_sueno["noches_minimas"] > valores_sueno["historial_dias"]:
        raise ValueError(
            "Las noches mínimas no pueden superar el historial configurado."
        )
    normalizada = dict(datos)
    normalizada.update({
        "version": 1,
        "habilitada": datos["habilitada"],
        "horas_silencio": {
            "habilitado": silencio["habilitado"],
            "desde": desde,
            "hasta": hasta,
        },
        "pausa_tras_interaccion_minutos": pausa,
        "max_notificaciones_dia": limite,
        "observacion_pc": {
            "habilitado": observacion["habilitado"],
            **valores_observacion,
        },
        "rutinas": {
            "agua": {
                "habilitada": agua["habilitada"],
                **valores_agua,
            },
            "sueno": {
                "habilitada": sueno["habilitada"],
                **valores_sueno,
            },
        },
    })
    return normalizada


def _guardar_configuracion(datos):
    PROACTIVITY_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=PROACTIVITY_PATH.parent,
            prefix=".proactividad-",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            json.dump(datos, archivo, ensure_ascii=False, indent=2)
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(str(temporal), str(PROACTIVITY_PATH))
    finally:
        if temporal and temporal.exists():
            temporal.unlink()


def cargar_configuracion(asegurar=False):
    if not PROACTIVITY_PATH.exists():
        if not asegurar:
            return dict(CONFIGURACION_POR_DEFECTO)
        _guardar_configuracion(CONFIGURACION_POR_DEFECTO)
    try:
        contenido = json.loads(PROACTIVITY_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("No pude leer proactividad.json: %s" % error) from error
    try:
        normalizada = _validar_configuracion(contenido)
    except ValueError as error:
        raise ValueError("Configuración inválida en %s: %s" % (PROACTIVITY_PATH, error)) from error
    if contenido != normalizada:
        _guardar_configuracion(normalizada)
    return normalizada


def asegurar_archivo_proactividad():
    return cargar_configuracion(asegurar=True)


def _en_horas_silencio(configuracion, ahora):
    silencio = configuracion["horas_silencio"]
    if not silencio["habilitado"]:
        return False
    desde = _hora(silencio["desde"], "horas_silencio.desde")
    hasta = _hora(silencio["hasta"], "horas_silencio.hasta")
    hora = ahora.timetz().replace(tzinfo=None)
    if desde < hasta:
        return desde <= hora < hasta
    return hora >= desde or hora < hasta


def _ultima_interaccion():
    with closing(conectar()) as conexion:
        fila = conexion.execute(
            "SELECT valor FROM app_meta WHERE clave = 'ultima_interaccion'"
        ).fetchone()
    if not fila:
        return None
    momento = datetime.fromisoformat(fila["valor"])
    return momento.astimezone()


def _notificaciones_de_hoy(ahora):
    with closing(conectar()) as conexion:
        filas = conexion.execute(
            """
            SELECT notificado_en FROM calendar_reminders
            WHERE estado = 'enviado' AND notificado_en IS NOT NULL
            """
        ).fetchall()
    total = sum(
        datetime.fromisoformat(fila["notificado_en"]).astimezone().date() == ahora.date()
        for fila in filas
    )
    with closing(conectar()) as conexion:
        alertas = conexion.execute(
            """
            SELECT observado_en FROM monitor_events
            WHERE tipo IN (
                'alerta_pc', 'recordatorio_agua', 'recordatorio_sueno'
            )
            """
        ).fetchall()
    return total + sum(
        datetime.fromisoformat(fila["observado_en"]).astimezone().date() == ahora.date()
        for fila in alertas
    )


def motivo_para_aplazar(
    configuracion,
    ahora,
    ultima_interaccion=None,
    notificaciones_hoy=0,
):
    if ahora.tzinfo is None:
        ahora = ahora.astimezone()
    if not configuracion["habilitada"]:
        return "avisos_desactivados"
    if _en_horas_silencio(configuracion, ahora):
        return "horario_de_silencio"
    pausa = configuracion["pausa_tras_interaccion_minutos"]
    if pausa and ultima_interaccion:
        segundos = (ahora - ultima_interaccion.astimezone()).total_seconds()
        if 0 <= segundos < pausa * 60:
            return "interaccion_reciente"
    if notificaciones_hoy >= configuracion["max_notificaciones_dia"]:
        return "limite_diario"
    return None


def politica_actual(ahora=None):
    configuracion = cargar_configuracion()
    if ahora is None:
        ahora = datetime.now().astimezone()
    return (
        configuracion,
        _ultima_interaccion(),
        _notificaciones_de_hoy(ahora),
    )


def mostrar_configuracion():
    configuracion = cargar_configuracion(asegurar=True)
    with closing(conectar()) as conexion:
        monitores = conexion.execute(
            """
            SELECT nombre, estado, ultimo_error
            FROM monitor_jobs
            WHERE nombre IN ('calendario_local', 'observacion_pc')
            ORDER BY nombre
            """
        ).fetchall()
    silencio = configuracion["horas_silencio"]
    estado = "activa" if configuracion["habilitada"] else "pausada"
    horario = (
        "%s-%s" % (silencio["desde"], silencio["hasta"])
        if silencio["habilitado"]
        else "desactivado"
    )
    resultado = (
        "Proactividad local: %s\n"
        "Horas de silencio: %s\n"
        "Pausa tras hablar con Rubi: %d min\n"
        "Límite: %d notificaciones por día\n"
        "Avisos enviados hoy: %d\n"
        "Observación del equipo: %s cada %d s\n"
        "Umbrales: CPU %d%%, memoria %d%%, temperatura %d °C\n"
        "Rutinas: descanso %s, agua %s\n"
        "Estado de los monitores: %s\n"
        "Configuración editable: %s"
    ) % (
        estado,
        horario,
        configuracion["pausa_tras_interaccion_minutos"],
        configuracion["max_notificaciones_dia"],
        _notificaciones_de_hoy(datetime.now().astimezone()),
        "activa" if configuracion["observacion_pc"]["habilitado"] else "pausada",
        configuracion["observacion_pc"]["intervalo_segundos"],
        configuracion["observacion_pc"]["umbral_cpu_pct"],
        configuracion["observacion_pc"]["umbral_memoria_pct"],
        configuracion["observacion_pc"]["umbral_temperatura_c"],
        "activa" if configuracion["rutinas"]["sueno"]["habilitada"] else "pausada",
        "activa" if configuracion["rutinas"]["agua"]["habilitada"] else "pausada",
        ", ".join(
            "%s: %s" % (fila["nombre"], fila["estado"])
            for fila in monitores
        ) if monitores else "sin iniciar",
        PROACTIVITY_PATH,
    )
    errores = [
        fila["ultimo_error"]
        for fila in monitores
        if fila["ultimo_error"]
    ]
    if errores:
        return resultado + "\nÚltimo error: %s" % " | ".join(errores)
    return resultado


def historial_avisos(limite=20):
    try:
        limite = max(1, min(int(limite), 100))
    except (TypeError, ValueError) as error:
        raise ValueError("El límite debe ser un número entre 1 y 100.") from error
    with closing(conectar()) as conexion:
        filas = conexion.execute(
            """
            SELECT e.observado_en, e.resumen
            FROM monitor_events e
            JOIN monitor_jobs j ON j.id = e.monitor_id
            WHERE e.tipo IN (
                'recordatorio', 'recordatorio_error', 'alerta_pc',
                'alerta_pc_error', 'recordatorio_agua',
                'recordatorio_agua_error', 'recordatorio_sueno',
                'recordatorio_sueno_error'
            )
            ORDER BY e.observado_en DESC
            LIMIT ?
            """,
            (limite,),
        ).fetchall()
    if not filas:
        return "(Todavía no hay avisos registrados por Rubi.)"
    return "\n".join(
        "%s | %s"
        % (
            datetime.fromisoformat(fila["observado_en"]).astimezone().strftime(
                "%Y-%m-%d %H:%M"
            ),
            fila["resumen"],
        )
        for fila in filas
    )


def historial_actividad(limite=20):
    try:
        limite = max(1, min(int(limite), 100))
    except (TypeError, ValueError) as error:
        raise ValueError("El límite debe ser un número entre 1 y 100.") from error
    with closing(conectar()) as conexion:
        filas = conexion.execute(
            """
            SELECT e.observado_en, e.resumen
            FROM monitor_events e
            JOIN monitor_jobs j ON j.id = e.monitor_id
            WHERE j.nombre = 'observacion_pc'
                AND e.tipo IN ('aplicacion_activa', 'muestra_recursos')
            ORDER BY e.observado_en DESC
            LIMIT ?
            """,
            (limite,),
        ).fetchall()
    if not filas:
        return "(Todavía no hay observaciones del equipo.)"
    return "\n".join(
        "%s | %s"
        % (
            datetime.fromisoformat(fila["observado_en"]).astimezone().strftime(
                "%Y-%m-%d %H:%M"
            ),
            fila["resumen"],
        )
        for fila in filas
    )
