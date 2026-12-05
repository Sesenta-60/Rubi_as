"""Local sleep-pattern learning and occasional hydration reminders."""

import random
from contextlib import closing
from datetime import datetime, timedelta, timezone
from statistics import median

from rubi_state import conectar

RETENCION_ACTIVIDAD_DIAS = 180
VENTANA_USUARIO_ACTIVO_SEGUNDOS = 180
SEPARACION_REGISTROS_SEGUNDOS = 300
MAX_RETRASO_AGUA_HORAS = 4
CLAVE_PROXIMA_AGUA = "rutina_agua_siguiente"
CLAVE_ULTIMO_SUENO = "rutina_sueno_ultima_noche"


def _ahora_utc(ahora):
    if ahora.tzinfo is None:
        ahora = ahora.astimezone()
    return ahora.astimezone(timezone.utc)


def _leer_meta(clave):
    with closing(conectar()) as conexion:
        fila = conexion.execute(
            "SELECT valor FROM app_meta WHERE clave = ?", (clave,)
        ).fetchone()
    return fila["valor"] if fila else None


def _guardar_meta(clave, valor):
    with closing(conectar()) as conexion:
        with conexion:
            conexion.execute(
                """
                INSERT INTO app_meta (clave, valor) VALUES (?, ?)
                ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor
                """,
                (clave, str(valor)),
            )


def registrar_actividad_pc(ahora, inactividad_segundos):
    """Persist only coarse timestamps; no keys, content, or window titles."""
    observado = _ahora_utc(ahora)
    momento = observado - timedelta(
        seconds=max(0, int(inactividad_segundos))
    )
    valor = momento.isoformat(timespec="seconds")
    cutoff = (
        observado - timedelta(days=RETENCION_ACTIVIDAD_DIAS)
    ).isoformat(timespec="seconds")
    with closing(conectar()) as conexion:
        with conexion:
            conexion.execute(
                "DELETE FROM pc_activity WHERE ultimo_input_utc < ?", (cutoff,)
            )
            if valor < cutoff:
                return False
            ultimo = conexion.execute(
                "SELECT ultimo_input_utc FROM pc_activity "
                "ORDER BY ultimo_input_utc DESC LIMIT 1"
            ).fetchone()
            if ultimo:
                anterior = datetime.fromisoformat(ultimo["ultimo_input_utc"])
                if (
                    momento - anterior
                ).total_seconds() < SEPARACION_REGISTROS_SEGUNDOS:
                    return False
            cursor = conexion.execute(
                "INSERT OR IGNORE INTO pc_activity (ultimo_input_utc) VALUES (?)",
                (valor,),
            )
    return cursor.rowcount > 0


def _actividad_reciente(ahora, dias):
    cutoff = (
        _ahora_utc(ahora) - timedelta(days=dias)
    ).isoformat(timespec="seconds")
    with closing(conectar()) as conexion:
        filas = conexion.execute(
            """
            SELECT ultimo_input_utc FROM pc_activity
            WHERE ultimo_input_utc >= ?
            ORDER BY ultimo_input_utc
            """,
            (cutoff,),
        ).fetchall()
    return [
        datetime.fromisoformat(fila["ultimo_input_utc"]).astimezone()
        for fila in filas
    ]


def _fecha_noche(momento):
    if momento.hour >= 18:
        return momento.date()
    if momento.hour < 12:
        return momento.date() - timedelta(days=1)
    return None


def _minutos_noche(momento):
    if momento.hour >= 18:
        return momento.hour * 60 + momento.minute
    if momento.hour < 12:
        return 1440 + momento.hour * 60 + momento.minute
    return None


def estimar_hora_fin_uso(ahora, configuracion, muestras=None):
    """Estimate the usual end of evening computer use from completed nights."""
    rutina = configuracion["rutinas"]["sueno"]
    if muestras is None:
        muestras = _actividad_reciente(
            ahora,
            rutina["historial_dias"] + 1,
        )
    noche_actual = ahora.date()
    if ahora.hour < 12:
        noche_actual -= timedelta(days=1)
    desde = ahora.date() - timedelta(days=rutina["historial_dias"])
    ultimas_por_noche = {}
    for momento in muestras:
        local = momento.astimezone()
        noche = _fecha_noche(local)
        if noche is None or noche < desde or noche >= noche_actual:
            continue
        minuto = _minutos_noche(local)
        anterior = ultimas_por_noche.get(noche)
        if anterior is None or minuto > anterior:
            ultimas_por_noche[noche] = minuto
    if len(ultimas_por_noche) < rutina["noches_minimas"]:
        return None, len(ultimas_por_noche)
    return int(median(ultimas_por_noche.values())), len(ultimas_por_noche)


def _proxima_agua():
    valor = _leer_meta(CLAVE_PROXIMA_AGUA)
    return datetime.fromisoformat(valor).astimezone() if valor else None


def _programar_agua(ahora, rutina, elegir_intervalo):
    minutos = elegir_intervalo(
        rutina["intervalo_minutos_min"],
        rutina["intervalo_minutos_max"],
    )
    proxima = ahora + timedelta(minutes=minutos)
    _guardar_meta(CLAVE_PROXIMA_AGUA, proxima.isoformat(timespec="seconds"))
    return proxima


def _avisos_agua_hoy(ahora):
    with closing(conectar()) as conexion:
        filas = conexion.execute(
            """
            SELECT observado_en FROM monitor_events
            WHERE tipo = 'recordatorio_agua'
            """
        ).fetchall()
    return sum(
        datetime.fromisoformat(fila["observado_en"]).astimezone().date()
        == ahora.date()
        for fila in filas
    )


def observar_rutinas(
    ahora,
    inactividad_segundos,
    configuracion,
    elegir_intervalo=random.randint,
):
    """Return due routine reminders when the user is actively at the computer."""
    opciones = configuracion["rutinas"]
    sueno = opciones["sueno"]
    agua = opciones["agua"]
    if sueno["habilitada"]:
        registrar_actividad_pc(ahora, inactividad_segundos)
    if inactividad_segundos > VENTANA_USUARIO_ACTIVO_SEGUNDOS:
        return []

    recordatorios = []
    if agua["habilitada"] and agua["max_avisos_dia"]:
        proxima = _proxima_agua()
        if proxima is None:
            _programar_agua(ahora, agua, elegir_intervalo)
        elif ahora >= proxima + timedelta(hours=MAX_RETRASO_AGUA_HORAS):
            _programar_agua(ahora, agua, elegir_intervalo)
        elif ahora >= proxima and _avisos_agua_hoy(ahora) < agua["max_avisos_dia"]:
            recordatorios.append(
                (
                    "recordatorio_agua",
                    "Llevas un rato usando la computadora. Si te viene bien, toma un poco de agua.",
                    {"intervalo_minutos": agua["intervalo_minutos_max"]},
                )
            )

    if sueno["habilitada"]:
        noche = _fecha_noche(ahora)
        minuto_actual = _minutos_noche(ahora)
        if noche and minuto_actual is not None:
            hora_estimada, noches = estimar_hora_fin_uso(ahora, configuracion)
            ultima_noche = _leer_meta(CLAVE_ULTIMO_SUENO)
            if (
                hora_estimada is not None
                and ultima_noche != noche.isoformat()
                and hora_estimada - sueno["margen_minutos"]
                <= minuto_actual
                <= hora_estimada + 180
            ):
                hora = "%02d:%02d" % (
                    (hora_estimada // 60) % 24,
                    hora_estimada % 60,
                )
                recordatorios.append(
                    (
                        "recordatorio_sueno",
                        "Por tus últimas %d noches, sueles dejar la computadora cerca de las %s. "
                        "Si ya terminaste por hoy, quizá te convenga empezar a descansar."
                        % (noches, hora),
                        {
                            "noche": noche.isoformat(),
                            "hora_estimada": hora,
                            "noches_observadas": noches,
                        },
                    )
                )
    return recordatorios


def registrar_intento(recordatorio, ahora, configuracion, elegir_intervalo=random.randint):
    tipo, _, datos = recordatorio
    if tipo == "recordatorio_agua":
        _programar_agua(ahora, configuracion["rutinas"]["agua"], elegir_intervalo)
    elif tipo == "recordatorio_sueno":
        _guardar_meta(CLAVE_ULTIMO_SUENO, datos["noche"])


def estado_rutinas(ahora=None):
    from .proactividad import cargar_configuracion

    if ahora is None:
        ahora = datetime.now().astimezone()
    configuracion = cargar_configuracion()
    opciones = configuracion["rutinas"]
    agua = opciones["agua"]
    sueno = opciones["sueno"]
    if agua["habilitada"]:
        proxima = _proxima_agua()
        agua_estado = (
            "agua: avisos aleatorios cada %d-%d min; solo con actividad reciente, "
            "máximo %d al día"
            % (
                agua["intervalo_minutos_min"],
                agua["intervalo_minutos_max"],
                agua["max_avisos_dia"],
            )
        )
        if proxima:
            agua_estado += "; siguiente ventana desde %s" % proxima.strftime("%H:%M")
    else:
        agua_estado = "agua: pausada"

    if sueno["habilitada"]:
        hora, noches = estimar_hora_fin_uso(ahora, configuracion)
        if hora is None:
            sueno_estado = (
                "descanso: aprendiendo; %d de %d noches necesarias"
                % (noches, sueno["noches_minimas"])
            )
        else:
            sueno_estado = "descanso: fin de uso habitual estimado %02d:%02d (%d noches)" % (
                (hora // 60) % 24,
                hora % 60,
                noches,
            )
    else:
        sueno_estado = "descanso: pausado"
    return "Rutinas locales: %s\n%s" % (sueno_estado, agua_estado)
