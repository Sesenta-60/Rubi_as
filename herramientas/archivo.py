# Familia ARCHIVO: leer / escribir / listar archivos y PDFs

import ast
import difflib
import importlib.util
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
import time

BASE = Path(__file__).resolve().parent.parent
USER_TOOLS = BASE / "herramientas_usuario"
EXTENSIONES_POR_TIPO = {
    "audio": {
        ".aac", ".aiff", ".alac", ".flac", ".m4a", ".mp3",
        ".ogg", ".opus", ".wav", ".wma",
    },
    "video": {".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".webm", ".wmv"},
    "imagen": {".bmp", ".gif", ".heic", ".jpeg", ".jpg", ".png", ".svg", ".webp"},
    "documento": {
        ".csv", ".doc", ".docx", ".odt", ".pdf", ".ppt", ".pptx",
        ".rtf", ".txt", ".xls", ".xlsx",
    },
}
PELIGROSO = re.compile(
    r"\b(rm\s+-rf|del\s+/fs|format\s|diskpart|shutdown|taskkill|"
    r"reg\s+delete|curl[^\n]*\|\s*(sh|bash)|iwr[^\n]*\|\s*iex)\b",
    re.I,
)
CONFIRMAR = None  # callback opcional


def _ruta(ruta):
    try:
        p = Path(ruta).expanduser()
        if not p.is_absolute():
            p = BASE / p
        p = p.resolve()
        if p == BASE or BASE in p.parents:
            return p
    except Exception:
        pass
    return None


# ---------- familia ARCHIVO: leer / escribir / listar ----------

def archivo(accion="leer", ruta=".", contenido=""):
    a = str(accion).lower()
    if a in ("listar", "lista", "ls", "ver", "ver_carpeta"):
        p = _ruta(ruta)
        if p is None or not p.is_dir():
            return "Error: carpeta no válida: %s" % ruta
        try:
            items = []
            for x in sorted(p.iterdir()):
                if x.name != "__pycache__":
                    items.append("%s (%s)" % (x.name, "carpeta" if x.is_dir() else "%d B" % x.stat().st_size))
            return "Ruta absoluta: %s\nContenido de %s: %s" % (p, p.name, ", ".join(items))
        except Exception as e:
            return "Error al listar: %s" % e
    if a in ("leer", "lee", "cat", "abrir", "ver_archivo"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: archivo fuera de la carpeta o no existe: %s" % ruta
        try:
            texto = p.read_text(encoding="utf-8", errors="replace")
            return "Contenido de %s:\n%s%s" % (p.name, texto[:6000],
                                               "\n...(recortado)" if len(texto) > 6000 else "")
        except Exception as e:
            return "Error al leer: %s" % e
    if a in ("escribir", "escribe", "crear", "crea", "guardar_archivo"):
        p = _ruta(ruta)
        if p is None:
            return "Error: solo puedo escribir dentro de %s" % BASE
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(contenido), encoding="utf-8")
            return "Archivo escrito: %s (%d caracteres)" % (p.name, len(str(contenido)))
        except Exception as e:
            return "Error al escribir: %s" % e
    return "Error: acción de archivo desconocida. Usa leer | escribir | listar."


def _unidades_locales():
    if os.name != "nt":
        return [Path("/")]
    import ctypes

    mascara = ctypes.windll.kernel32.GetLogicalDrives()
    unidades = []
    for indice in range(26):
        if not mascara & (1 << indice):
            continue
        unidad = Path("%s:\\" % chr(ord("A") + indice))
        if ctypes.windll.kernel32.GetDriveTypeW(str(unidad)) in (2, 3):
            unidades.append(unidad)
    return unidades


def buscar_archivos(
    consulta="", ubicacion="Descargas", tipo="todos", alcance="usuario", limite=10
):
    """Find matching files in a user folder or across local/removable drives."""
    home = Path.home().resolve()
    ubicacion = str(ubicacion).strip()
    alcance = str(alcance).strip().casefold()
    if alcance in ("usuario", "perfil"):
        clave = ubicacion.casefold()
        if clave in ("descargas", "downloads"):
            nombres = (
                ("Descargas", "Downloads")
                if clave == "descargas"
                else ("Downloads", "Descargas")
            )
            root = next(
                (home / nombre for nombre in nombres if (home / nombre).is_dir()),
                None,
            )
            if root is None:
                return "Error: no encontré la carpeta de Descargas del usuario."
        else:
            root = Path(ubicacion).expanduser()
            if not root.is_absolute():
                root = home / root
            root = root.resolve()
            if root != home and home not in root.parents:
                return "Error: solo puedo buscar dentro de las carpetas del usuario."
            if not root.is_dir():
                return "Error: la carpeta no existe o no es accesible: %s" % root
        raices = [root]
    elif alcance in ("equipo", "computadora", "global"):
        raices = [raiz for raiz in _unidades_locales() if raiz.is_dir()]
        if not raices:
            return "Error: no encontré unidades locales accesibles para buscar."
    else:
        return "Error: alcance no válido. Usa usuario o equipo."

    tipo = str(tipo).strip().casefold()
    if tipo in ("", "todos", "todo", "archivo", "archivos"):
        extensiones = None
    elif tipo in EXTENSIONES_POR_TIPO:
        extensiones = EXTENSIONES_POR_TIPO[tipo]
    else:
        return "Error: tipo no válido. Usa audio, video, imagen, documento o todos."

    consulta = str(consulta).strip().casefold()
    if consulta in ("*", "todos", "todo", "all"):
        consulta = ""
    try:
        limite = max(1, min(int(limite), 50))
    except (TypeError, ValueError):
        return "Error: el límite debe ser un número entre 1 y 50."

    errores = []
    encontrados = []
    limite_tiempo = time.monotonic() + 45 if alcance not in ("usuario", "perfil") else None
    tiempo_agotado = False

    def registrar_error(error):
        errores.append(str(error))

    carpetas_sistema = {
        "$recycle.bin", "$winreagent", "program files", "program files (x86)",
        "programdata", "recovery", "system volume information", "windows",
        "windowsapps",
    }
    carpetas_cache = {".git", ".venv", "__pycache__", "node_modules", "venv"}
    for raiz in raices:
        for carpeta, subcarpetas, archivos in os.walk(
            raiz, topdown=True, onerror=registrar_error
        ):
            if limite_tiempo is not None and time.monotonic() >= limite_tiempo:
                tiempo_agotado = True
                break
            subcarpetas[:] = [
                nombre for nombre in subcarpetas
                if not (Path(carpeta) / nombre).is_symlink()
                and nombre.casefold() not in carpetas_cache
                and (
                    alcance in ("usuario", "perfil")
                    or nombre.casefold() not in carpetas_sistema
                )
            ]
            for nombre in archivos:
                archivo_path = Path(carpeta) / nombre
                if archivo_path.is_symlink():
                    continue
                if consulta and consulta not in nombre.casefold():
                    continue
                if extensiones is not None and archivo_path.suffix.casefold() not in extensiones:
                    continue
                try:
                    estado = archivo_path.stat()
                    encontrados.append((estado.st_mtime, archivo_path.resolve()))
                except OSError as error:
                    registrar_error(error)
        if tiempo_agotado:
            break

    encontrados.sort(
        key=lambda elemento: (elemento[0], str(elemento[1]).casefold()),
        reverse=True,
    )
    encontrados = encontrados[:limite]
    etiqueta_ubicacion = (
        "todo el equipo" if alcance not in ("usuario", "perfil") else str(raices[0])
    )
    if not encontrados:
        if tiempo_agotado or errores:
            causa = "; ".join(errores[:3]) or "se agotó el límite de 45 segundos"
            return "Error: búsqueda incompleta en %s; %s." % (etiqueta_ubicacion, causa)
        return "Error: no encontré archivos que coincidan en %s." % etiqueta_ubicacion

    lineas = [
        "Búsqueda en %s; resultados ordenados por fecha de modificación:" % etiqueta_ubicacion
    ]
    for modificado, archivo_path in encontrados:
        fecha = datetime.fromtimestamp(modificado).strftime("%Y-%m-%d %H:%M:%S")
        lineas.extend([
            "Ruta encontrada: %s" % archivo_path,
            "Modificado: %s" % fecha,
        ])
    if tiempo_agotado or errores:
        causa = "; ".join(errores[:3]) or "se agotó el límite de 45 segundos"
        lineas = [
            "Búsqueda parcial en %s; los resultados son candidatos, no una "
            "confirmación del archivo más reciente:" % etiqueta_ubicacion
        ] + [
            linea.replace("Ruta encontrada:", "Candidato provisional:", 1)
            if linea.startswith("Ruta encontrada:")
            else linea
            for linea in lineas[1:]
        ]
        lineas.append(
            "Advertencia: puede haber archivos más recientes en ubicaciones no "
            "revisadas (%s)." % causa
        )
    return "\n".join(lineas)


def buscar_archivo_reciente(ubicacion="Descargas", tipo="todos", alcance="usuario"):
    """Compatibility wrapper returning only the newest matching file."""
    return buscar_archivos(
        consulta="", ubicacion=ubicacion, tipo=tipo, alcance=alcance, limite=1
    )


def leer_pdf(accion="leer", ruta="", paginas=None):
    """Extrae texto de un archivo PDF. accion=leer|listar|resumen, ruta=..., paginas=...(opcional)."""
    import pypdf
    a = str(accion).lower()
    if a in ("leer", "lee", "contenido"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: PDF no válido: %s" % ruta
        try:
            lector = pypdf.PdfReader(str(p))
            total = len(lector.pages)
            if paginas:
                try:
                    paginas = int(paginas)
                except:
                    pass
                paginas = max(1, min(paginas, total))
                texto = ""
                for i in range(min(paginas, total)):
                    texto += lector.pages[i].extract_text() or ""
            else:
                texto = "\n".join(lector.pages[i].extract_text() or "" for i in range(total))
            return "PDF: %d paginas, %d bytes leidos\n%s" % (total, len(texto), texto[:4000])
        except Exception as e:
            return "Error al leer PDF: %s" % e
    if a in ("resumen", "resumir"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: PDF no válido: %s" % ruta
        try:
            lector = pypdf.PdfReader(str(p))
            total = len(lector.pages)
            texto = "\n".join(lector.pages[i].extract_text() or "" for i in range(min(3, total)))
            return "Resumen parcial (3 primeras paginas de %d): %s..." % (total, texto[:800])
        except Exception as e:
            return "Error al resumir PDF: %s" % e
    if a in ("listar", "lista", "paginas"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: PDF no válido: %s" % ruta
        try:
            lector = pypdf.PdfReader(str(p))
            return "PDF: %d paginas" % len(lector.pages)
        except Exception as e:
            return "Error: %s" % e
    return "Error: accion de PDF desconocida. Usa leer | resumen | listar."
