"""Local time and conversation-presence context for Rubi."""

from contextlib import closing
from datetime import datetime, timedelta

from rubi_state import conectar

_SESIONES = {}
_ULTIMA_INTERACCION = None
_AUSENCIA_ANTES_DEL_MENSAJE = None
PRESENCIA_MOVIL_MAX_EDAD = timedelta(minutes=15)
PRESENCIA_GEOFENCE_MAX_EDAD = timedelta(hours=24)


def _ahora():
    return datetime.now().astimezone()


def _leer_meta(conexion, clave):
    fila = conexion.execute(
        "SELECT valor FROM app_meta WHERE clave = ?", (clave,)
    ).fetchone()
    return fila["valor"] if fila else None


def _escribir_meta(conexion, clave, valor):
    conexion.execute(
        """
        INSERT INTO app_meta (clave, valor) VALUES (?, ?)
        ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor
        """,
        (clave, valor),
    )


def leer_presencia_movil():
    with closing(conectar()) as conexion:
        estado = _leer_meta(conexion, "mobile_presence")
        actualizado = _leer_meta(conexion, "mobile_presence_updated_at")
        origen = _leer_meta(conexion, "mobile_presence_source") or "manual"
    if estado is None or actualizado is None:
        return {"status": "desconocido", "updated_at": None, "source": origen}
    if estado not in ("casa", "fuera", "desconocido"):
        raise ValueError("El estado de presencia móvil guardado no es válido.")
    if origen not in ("manual", "geofence"):
        raise ValueError("El origen de presencia móvil guardado no es válido.")
    try:
        momento = datetime.fromisoformat(actualizado)
    except ValueError as error:
        raise ValueError("La fecha de presencia móvil guardada no es válida.") from error
    if momento.tzinfo is None:
        momento = momento.astimezone()
    ahora = datetime.now().astimezone()
    edad_maxima = (
        PRESENCIA_GEOFENCE_MAX_EDAD
        if origen == "geofence"
        else PRESENCIA_MOVIL_MAX_EDAD
    )
    if (ahora - momento).total_seconds() > edad_maxima.total_seconds():
        estado = "desconocido"
    return {"status": estado, "updated_at": actualizado, "source": origen}


def _duracion(segundos):
    segundos = max(0, int(segundos))
    dias, restante = divmod(segundos, 86400)
    horas, restante = divmod(restante, 3600)
    minutos, _ = divmod(restante, 60)
    partes = []
    if dias:
        partes.append("%d d" % dias)
    if horas:
        partes.append("%d h" % horas)
    if minutos or not partes:
        partes.append("%d min" % minutos)
    return " ".join(partes)


def iniciar_sesion(tipo="chat"):
    tipo = str(tipo).strip().lower()
    if tipo not in ("chat", "tarea", "servicio"):
        raise ValueError("Tipo de sesión no válido.")
    ahora = _ahora()
    clave_inicio = "inicio_" + tipo
    clave_cierre = "cierre_" + tipo
    with closing(conectar()) as conexion:
        with conexion:
            anterior_inicio = _leer_meta(conexion, clave_inicio)
            anterior_cierre = _leer_meta(conexion, clave_cierre)
            candidatos = [
                datetime.fromisoformat(valor)
                for valor in (anterior_inicio, anterior_cierre)
                if valor
            ]
            ultimo_estado = max(candidatos) if candidatos else None
            apagada = (ahora - ultimo_estado).total_seconds() if ultimo_estado else None
            _escribir_meta(conexion, clave_inicio, ahora.isoformat(timespec="seconds"))
    _SESIONES[tipo] = {
        "inicio": ahora,
        "apagada_previa": apagada,
    }


def cerrar_sesion(tipo="chat"):
    tipo = str(tipo).strip().lower()
    if tipo not in ("chat", "tarea", "servicio"):
        raise ValueError("Tipo de sesión no válido.")
    ahora = _ahora()
    with closing(conectar()) as conexion:
        with conexion:
            _escribir_meta(
                conexion,
                "cierre_" + tipo,
                ahora.isoformat(timespec="seconds"),
            )
    _SESIONES.pop(tipo, None)


def registrar_interaccion():
    global _ULTIMA_INTERACCION, _AUSENCIA_ANTES_DEL_MENSAJE
    ahora = _ahora()
    with closing(conectar()) as conexion:
        with conexion:
            anterior = _leer_meta(conexion, "ultima_interaccion")
            anterior = datetime.fromisoformat(anterior) if anterior else None
            _AUSENCIA_ANTES_DEL_MENSAJE = (
                (ahora - anterior).total_seconds() if anterior else None
            )
            _escribir_meta(
                conexion,
                "ultima_interaccion",
                ahora.isoformat(timespec="seconds"),
            )
    _ULTIMA_INTERACCION = ahora
    return contexto_temporal()


def contexto_temporal():
    ahora = _ahora()
    lineas = [
        "Hora local actual: %s." % ahora.strftime("%Y-%m-%d %H:%M:%S %Z"),
    ]
    estado_movil = leer_presencia_movil()
    presencia_movil = estado_movil["status"]
    presencia_actualizada = estado_movil["updated_at"]
    if presencia_movil in ("casa", "fuera"):
        origen = (
            "La geocerca local del teléfono detectó"
            if estado_movil.get("source") == "geofence"
            else "El usuario indicó manualmente desde su teléfono que está"
        )
        lineas.append(
            "%s %s%s. No se comparten coordenadas con Rubi."
            % (
                origen,
                "en casa" if presencia_movil == "casa" else "fuera de casa",
                " (actualizado %s)" % presencia_actualizada
                if presencia_actualizada
                else "",
            )
        )
    sesion = _SESIONES.get("chat") or _SESIONES.get("tarea")
    if sesion:
        lineas.append(
            "Rubi está encendida en esta sesión desde hace %s."
            % _duracion((ahora - sesion["inicio"]).total_seconds())
        )
        if sesion["apagada_previa"] is not None:
            lineas.append(
                "Tiempo desde el último cierre o inicio interactivo registrado: %s."
                % _duracion(sesion["apagada_previa"])
            )
    if _ULTIMA_INTERACCION:
        lineas.append(
            "Tiempo desde el último mensaje recibido: %s."
            % _duracion((ahora - _ULTIMA_INTERACCION).total_seconds())
        )
    if _AUSENCIA_ANTES_DEL_MENSAJE is not None:
        lineas.append(
            "Tiempo que el usuario estuvo sin hablar antes del mensaje actual: %s."
            % _duracion(_AUSENCIA_ANTES_DEL_MENSAJE)
        )
    return "\n".join(lineas)
