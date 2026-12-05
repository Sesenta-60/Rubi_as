"""Editable offline calendar stored as a human-readable JSON file."""

import json
import os
import tempfile
import time
import uuid
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from rubi_state import CALENDAR_PATH, conectar

MAX_RECORDATORIO_MINUTOS = 10080


def _fecha_local(valor):
    try:
        fecha = datetime.fromisoformat(str(valor).strip())
    except ValueError as error:
        raise ValueError("Usa fecha y hora ISO, por ejemplo 2026-12-01T09:30.") from error
    if fecha.tzinfo is None:
        fecha = fecha.astimezone()
    return fecha.astimezone().isoformat(timespec="seconds")


def _validar_evento(evento):
    if not isinstance(evento, dict):
        raise ValueError("Cada evento del calendario debe ser un objeto.")
    identificador = str(evento.get("id", "")).strip()
    titulo = str(evento.get("titulo", "")).strip()
    if not identificador or not titulo:
        raise ValueError("Cada evento necesita ID y título.")
    inicio = _fecha_local(evento.get("inicio", ""))
    fin = _fecha_local(evento.get("fin", ""))
    if datetime.fromisoformat(fin) <= datetime.fromisoformat(inicio):
        raise ValueError("El fin del evento debe ser posterior al inicio.")
    try:
        recordatorio = int(evento.get("recordatorio_minutos", 10))
    except (TypeError, ValueError) as error:
        raise ValueError("El recordatorio debe ser un número entero de minutos.") from error
    if not 0 <= recordatorio <= MAX_RECORDATORIO_MINUTOS:
        raise ValueError(
            "El recordatorio debe estar entre 0 y %d minutos."
            % MAX_RECORDATORIO_MINUTOS
        )
    return {
        "id": identificador,
        "titulo": titulo,
        "inicio": inicio,
        "fin": fin,
        "descripcion": str(evento.get("descripcion", "")).strip(),
        "recordatorio_minutos": recordatorio,
    }


def _leer_eventos():
    if not CALENDAR_PATH.exists():
        return []
    try:
        contenido = json.loads(CALENDAR_PATH.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("No pude leer calendario.json: %s" % error) from error
    if not isinstance(contenido, dict) or contenido.get("version") != 1:
        raise ValueError("calendario.json debe tener version: 1.")
    eventos = contenido.get("eventos")
    if not isinstance(eventos, list):
        raise ValueError("calendario.json debe contener una lista 'eventos'.")
    validados = [_validar_evento(evento) for evento in eventos]
    ids = [evento["id"] for evento in validados]
    if len(ids) != len(set(ids)):
        raise ValueError("calendario.json contiene IDs de evento repetidos.")
    return validados


def eventos_futuros(ahora=None, limite=50):
    """Return upcoming mobile reminders that have not passed yet."""
    if ahora is None:
        ahora = datetime.now().astimezone()
    elif ahora.tzinfo is None:
        ahora = ahora.astimezone()
    horizonte = ahora + timedelta(days=30)
    proximos = []
    for evento in _leer_eventos():
        inicio = datetime.fromisoformat(evento["inicio"])
        aviso = inicio - timedelta(minutes=evento["recordatorio_minutos"])
        if ahora < aviso <= horizonte:
            proximos.append({
                "id": evento["id"],
                "titulo": evento["titulo"],
                "recordatorio_en": aviso.isoformat(timespec="seconds"),
            })
    proximos.sort(
        key=lambda evento: datetime.fromisoformat(evento["recordatorio_en"])
    )
    return proximos[:max(1, min(int(limite), 50))]


def _guardar_eventos(eventos):
    CALENDAR_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporal = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=CALENDAR_PATH.parent,
            prefix=".calendario-",
            suffix=".tmp",
            delete=False,
        ) as archivo:
            temporal = Path(archivo.name)
            json.dump(
                {"version": 1, "eventos": eventos},
                archivo,
                ensure_ascii=False,
                indent=2,
            )
            archivo.write("\n")
            archivo.flush()
            os.fsync(archivo.fileno())
        os.replace(str(temporal), str(CALENDAR_PATH))
    finally:
        if temporal and temporal.exists():
            temporal.unlink()


def asegurar_archivo_calendario():
    if not CALENDAR_PATH.exists():
        _guardar_eventos([])
    return str(CALENDAR_PATH)


def _serializar(eventos):
    if not eventos:
        return "(No hay eventos en el calendario.)"
    return "\n\n".join(
        "%s | %s\nID: %s\n%s\nRecordatorio: %d min antes"
        % (
            datetime.fromisoformat(evento["inicio"]).strftime("%Y-%m-%d %H:%M %Z"),
            evento["titulo"],
            evento["id"],
            evento["descripcion"] or "(sin descripción)",
            evento["recordatorio_minutos"],
        )
        for evento in eventos
    )


def calendario(
    accion="listar",
    identificador="",
    titulo="",
    inicio="",
    fin="",
    descripcion=None,
    recordatorio_minutos=None,
):
    """Create, edit, list, search, or delete events in the local calendar."""
    accion = str(accion).strip().lower()
    identificador = str(identificador).strip()
    titulo = str(titulo).strip()

    with closing(conectar()) as conexion:
        with conexion:
            conexion.execute("BEGIN IMMEDIATE")
            if accion in ("ruta", "archivo"):
                return "Calendario local: %s" % asegurar_archivo_calendario()
            eventos = _leer_eventos()

            if accion in ("listar", "leer", "ver"):
                return _serializar(
                    sorted(eventos, key=lambda evento: evento["inicio"])
                )

            if accion in ("buscar", "busca"):
                if not titulo:
                    return "Error: indica una palabra del título que quieres buscar."
                coincidencias = [
                    evento for evento in eventos
                    if titulo.casefold() in evento["titulo"].casefold()
                ]
                return _serializar(
                    sorted(coincidencias, key=lambda evento: evento["inicio"])
                )

            if accion in ("agregar", "crear", "add"):
                if not titulo or not inicio:
                    return "Error: para crear un evento indica título e inicio."
                inicio_normalizado = _fecha_local(inicio)
                fin_normalizado = (
                    _fecha_local(fin)
                    if str(fin).strip()
                    else (
                        datetime.fromisoformat(inicio_normalizado) + timedelta(hours=1)
                    ).isoformat(timespec="seconds")
                )
                evento = _validar_evento({
                    "id": uuid.uuid4().hex,
                    "titulo": titulo,
                    "inicio": inicio_normalizado,
                    "fin": fin_normalizado,
                    "descripcion": descripcion or "",
                    "recordatorio_minutos": (
                        10 if recordatorio_minutos is None else recordatorio_minutos
                    ),
                })
                eventos.append(evento)
                _guardar_eventos(eventos)
                return "Evento agregado:\n" + _serializar([evento])

            if accion in ("actualizar", "editar", "update"):
                if not identificador:
                    return "Error: indica el ID exacto del evento que quieres editar."
                indice = next(
                    (i for i, evento in enumerate(eventos) if evento["id"] == identificador),
                    None,
                )
                if indice is None:
                    return "Error: no encontré un evento con ese ID."
                evento = dict(eventos[indice])
                if titulo:
                    evento["titulo"] = titulo
                if str(inicio).strip():
                    evento["inicio"] = _fecha_local(inicio)
                if str(fin).strip():
                    evento["fin"] = _fecha_local(fin)
                if descripcion is not None:
                    evento["descripcion"] = str(descripcion).strip()
                if recordatorio_minutos is not None:
                    evento["recordatorio_minutos"] = recordatorio_minutos
                eventos[indice] = _validar_evento(evento)
                _guardar_eventos(eventos)
                return "Evento actualizado:\n" + _serializar([eventos[indice]])

            if accion in ("borrar", "eliminar", "delete"):
                if not identificador:
                    return "Error: indica el ID exacto del evento que quieres borrar."
                actualizados = [
                    evento for evento in eventos if evento["id"] != identificador
                ]
                if len(actualizados) == len(eventos):
                    return "Error: no encontré un evento con ese ID."
                _guardar_eventos(actualizados)
                return "Evento borrado (ID: %s)." % identificador

    return "Error: usa listar | buscar | agregar | actualizar | borrar."


def eventos_para_recordar(ahora=None):
    """Return events whose reminder window is open and not yet delivered."""
    if ahora is None:
        ahora = datetime.now().astimezone()
    eventos = _leer_eventos()
    proximos = []
    for evento in eventos:
        inicio = datetime.fromisoformat(evento["inicio"])
        recordatorio = inicio - timedelta(minutes=evento["recordatorio_minutos"])
        margen = timedelta(minutes=1) if evento["recordatorio_minutos"] == 0 else timedelta()
        if recordatorio <= ahora <= inicio + margen:
            proximos.append(evento)
    return sorted(proximos, key=lambda evento: evento["inicio"])


def reservar_recordatorio(evento, ahora=None):
    """Atomically claim a reminder so multiple service instances do not duplicate it."""
    if ahora is None:
        ahora = time.time()
    inicio = evento["inicio"]
    minutos = evento["recordatorio_minutos"]
    with closing(conectar()) as conexion:
        with conexion:
            conexion.execute("BEGIN IMMEDIATE")
            fila = conexion.execute(
                """
                SELECT estado, siguiente_intento, actualizado_en
                FROM calendar_reminders
                WHERE evento_id = ? AND inicio = ? AND minutos_antes = ?
                """,
                (evento["id"], inicio, minutos),
            ).fetchone()
            if fila:
                if fila["estado"] == "enviado":
                    return False
                if fila["estado"] == "enviando" and ahora - fila["actualizado_en"] < 300:
                    return False
                if fila["siguiente_intento"] and ahora < fila["siguiente_intento"]:
                    return False
            conexion.execute(
                """
                INSERT INTO calendar_reminders
                    (evento_id, inicio, minutos_antes, estado, intentos,
                     siguiente_intento, ultimo_error, actualizado_en)
                VALUES (?, ?, ?, 'enviando', 1, NULL, NULL, ?)
                ON CONFLICT(evento_id, inicio, minutos_antes) DO UPDATE SET
                    estado = 'enviando',
                    intentos = calendar_reminders.intentos + 1,
                    siguiente_intento = NULL,
                    ultimo_error = NULL,
                    actualizado_en = excluded.actualizado_en
                """,
                (evento["id"], inicio, minutos, ahora),
            )
    return True


def completar_recordatorio(evento, error=None, ahora=None):
    if ahora is None:
        ahora = time.time()
    if error:
        estado = "pendiente"
        siguiente_intento = ahora + 300
        error_texto = str(error)[:1000]
        notificado = None
    else:
        estado = "enviado"
        siguiente_intento = None
        error_texto = None
        notificado = datetime.now().astimezone().isoformat(timespec="seconds")
    with closing(conectar()) as conexion:
        with conexion:
            conexion.execute(
                """
                UPDATE calendar_reminders
                SET estado = ?, siguiente_intento = ?, ultimo_error = ?,
                    notificado_en = ?, actualizado_en = ?
                WHERE evento_id = ? AND inicio = ? AND minutos_antes = ?
                """,
                (
                    estado,
                    siguiente_intento,
                    error_texto,
                    notificado,
                    ahora,
                    evento["id"],
                    evento["inicio"],
                    evento["recordatorio_minutos"],
                ),
            )
