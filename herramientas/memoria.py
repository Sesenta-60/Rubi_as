# Familia MEMORIA: guardar, buscar, actualizar y borrar notas personales

import uuid
import unicodedata
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from rubi_state import conectar

BASE = Path(__file__).resolve().parent.parent
LEGACY_MEMORIA = BASE / "memoria.txt"
MAX_NOTA_CARACTERES = 2000
MAX_NOTAS = 1000
MAX_CONTEXTO_CARACTERES = 4000


def _ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _normalizar_busqueda(texto):
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(
        caracter
        for caracter in descompuesto
        if not unicodedata.combining(caracter)
    )


def _importar_memoria_antigua(conexion):
    migrada = conexion.execute(
        "SELECT valor FROM app_meta WHERE clave = 'memoria_txt_importada'"
    ).fetchone()
    if migrada:
        return

    conexion.execute("BEGIN IMMEDIATE")
    migrada = conexion.execute(
        "SELECT valor FROM app_meta WHERE clave = 'memoria_txt_importada'"
    ).fetchone()
    if migrada:
        return

    if LEGACY_MEMORIA.is_file():
        texto = LEGACY_MEMORIA.read_text(encoding="utf-8", errors="replace")
        for linea in texto.splitlines():
            linea = linea.strip()
            if not linea:
                continue
            sello, separador, contenido = linea.partition(" | ")
            if not separador:
                sello, contenido = _ahora(), linea
            contenido = contenido.strip()
            if contenido:
                conexion.execute(
                    """
                    INSERT INTO memorias (id, contenido, categoria, creada_en, actualizada_en)
                    VALUES (?, ?, 'general', ?, ?)
                    """,
                    (uuid.uuid4().hex, contenido, sello, sello),
                )

    conexion.execute(
        "INSERT INTO app_meta (clave, valor) VALUES ('memoria_txt_importada', '1')"
    )


def _formatear_notas(filas, limite=MAX_CONTEXTO_CARACTERES):
    lineas = []
    for fila in filas:
        bloque = "ID: %s | %s | %s\n%s" % (
            fila["id"],
            fila["actualizada_en"],
            fila["categoria"],
            fila["contenido"],
        )
        candidato = "\n\n".join(lineas + [bloque])
        if len(candidato) > limite:
            restante = limite - len("\n\n".join(lineas))
            if not lineas and restante > 0:
                lineas.append(bloque[:restante])
            break
        lineas.append(bloque)
    return "\n\n".join(lineas)


def memoria(
    accion="leer",
    dato="",
    identificador="",
    categoria="general",
    confirmar="",
):
    """Manage local, searchable user memories."""
    accion = str(accion).strip().lower()
    dato = str(dato).strip()
    identificador = str(identificador).strip()
    categoria = str(categoria).strip() or "general"

    with closing(conectar()) as conexion:
        with conexion:
            _importar_memoria_antigua(conexion)

            if accion in ("guardar", "guarda", "anotar", "recordar", "add", "set"):
                if not dato:
                    return "Error: no puedo guardar una nota vacía."
                if len(dato) > MAX_NOTA_CARACTERES:
                    return "Error: cada nota puede tener hasta %d caracteres." % MAX_NOTA_CARACTERES
                if len(categoria) > 40:
                    return "Error: la categoría puede tener hasta 40 caracteres."

                existentes = conexion.execute(
                    "SELECT id, contenido FROM memorias WHERE categoria = ?",
                    (categoria,),
                ).fetchall()
                for fila in existentes:
                    if fila["contenido"].casefold() == dato.casefold():
                        return "La nota ya estaba guardada (ID: %s)." % fila["id"]

                total = conexion.execute(
                    "SELECT COUNT(*) AS cantidad FROM memorias"
                ).fetchone()["cantidad"]
                if total >= MAX_NOTAS:
                    return "Error: la memoria alcanzó su límite de %d notas." % MAX_NOTAS

                ahora = _ahora()
                nuevo_id = uuid.uuid4().hex
                conexion.execute(
                    """
                    INSERT INTO memorias (id, contenido, categoria, creada_en, actualizada_en)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (nuevo_id, dato, categoria, ahora, ahora),
                )
                return "Nota guardada (ID: %s, categoría: %s)." % (nuevo_id, categoria)

            if accion in ("leer", "lee", "ver", "get", "consultar", "listar"):
                filas = conexion.execute(
                    """
                    SELECT id, contenido, categoria, actualizada_en
                    FROM memorias
                    ORDER BY actualizada_en DESC, id
                    LIMIT 100
                    """
                ).fetchall()
                salida = _formatear_notas(filas)
                return salida or "(La memoria está vacía.)"

            if accion in ("buscar", "busca", "search"):
                if not dato:
                    return "Error: indica qué texto buscar en la memoria."
                consulta = _normalizar_busqueda(dato)
                filas = conexion.execute(
                    """
                    SELECT id, contenido, categoria, actualizada_en
                    FROM memorias
                    ORDER BY actualizada_en DESC, id
                    """
                ).fetchall()
                coincidencias = [
                    fila for fila in filas
                    if consulta in _normalizar_busqueda(fila["contenido"])
                    or consulta in _normalizar_busqueda(fila["categoria"])
                ][:20]
                salida = _formatear_notas(coincidencias)
                return salida or "No encontré notas que coincidan."

            if accion in ("actualizar", "editar", "update"):
                if not identificador:
                    return "Error: indica el ID exacto de la nota que quieres actualizar."
                if not dato:
                    return "Error: el contenido nuevo no puede estar vacío."
                if len(dato) > MAX_NOTA_CARACTERES:
                    return "Error: cada nota puede tener hasta %d caracteres." % MAX_NOTA_CARACTERES
                ahora = _ahora()
                cursor = conexion.execute(
                    "UPDATE memorias SET contenido = ?, actualizada_en = ? WHERE id = ?",
                    (dato, ahora, identificador),
                )
                if cursor.rowcount == 0:
                    return "Error: no encontré una nota con ese ID."
                return "Nota actualizada (ID: %s)." % identificador

            if accion in ("borrar", "borra", "delete", "forget"):
                if not identificador:
                    return "Error: indica el ID exacto; para borrar todo usa borrar_todo."
                cursor = conexion.execute(
                    "DELETE FROM memorias WHERE id = ?", (identificador,)
                )
                if cursor.rowcount == 0:
                    return "Error: no encontré una nota con ese ID."
                return "Nota borrada (ID: %s)." % identificador

            if accion in ("borrar_todo", "limpiar", "clear", "vaciar"):
                if str(confirmar).strip().casefold() not in ("si", "sí", "true"):
                    return (
                        "Error: para borrar toda la memoria, repite la acción con "
                        "confirmar='si'."
                    )
                cursor = conexion.execute("DELETE FROM memorias")
                return "Memoria borrada (%d notas)." % cursor.rowcount

    return "Error: acción de memoria desconocida. Usa leer | buscar | guardar | actualizar | borrar."
