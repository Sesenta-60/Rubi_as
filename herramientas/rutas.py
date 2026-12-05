# Familia RUTAS: buscar cualquier ruta absoluta

import difflib
import os
import shutil
from pathlib import Path

from .archivo import _unidades_locales

BASE = Path(__file__).resolve().parent.parent

def rutas(nombre="", limite=8):
    """Busca un archivo/carpeta por nombre. Sin nombre o nombre genérico -> BASE."""
    nombre = str(nombre).strip().strip('"\'')
    genericas = ("direccion", "dirección", "ruta", "ubicacion", "ubicación",
                 "carpeta", "directorio")
    if not nombre:
        return "Ruta absoluta: %s" % BASE
    n = nombre.lower()
    if "." in n and n.rsplit(".", 1)[0] in genericas:
        n = n.rsplit(".", 1)[0]
    if n in genericas:
        return "Ruta absoluta: %s" % BASE
    directo = Path(nombre)
    if directo.is_absolute() and directo.exists():
        return "Ruta absoluta: %s" % directo.resolve()
    raices = list(dict.fromkeys((BASE, Path.home())))
    encontrados, todo = [], []
    for raiz in raices:
        if not raiz.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(raiz):
            dirnames[:] = [d for d in dirnames
                           if d not in ("__pycache__", ".git", "node_modules", ".venv", "venv")]
            if len(Path(dirpath).relative_to(raiz).parts) >= 4:
                dirnames[:] = []
            for x in filenames + dirnames:
                todo.append((x.lower(), str((Path(dirpath) / x).resolve())))
                if x.lower() == n or n in x.lower():
                    encontrados.append(str((Path(dirpath) / x).resolve()))
                    if len(encontrados) >= limite:
                        break
            if len(encontrados) >= limite:
                break
        if len(encontrados) >= limite:
            break
    if not encontrados:
        cercanos = difflib.get_close_matches(n, [name for name, _ in todo], n=3, cutoff=0.75)
        if cercanos:
            paths = [path for name, path in todo if name in cercanos][:limite]
            return ("No encontré exactamente '%s'. Quizás quisiste decir: %s\nRuta absoluta: %s"
                    % (nombre, ", ".join(cercanos), paths[0]))
        return "No encontré '%s' en las carpetas que puedo revisar." % nombre
    if len(encontrados) == 1:
        return "Ruta absoluta: " + encontrados[0]
    return "Ruta absoluta: " + encontrados[0] + "\nCoincidencias: " + ", ".join(encontrados[:limite])


def buscar_ejecutable(nombre):
    """Busca un ejecutable o acceso directo; nunca devuelve carpetas como apps."""
    nombre = str(nombre).strip().strip('"\'')
    nombre_lower = nombre.casefold()
    en_path = shutil.which(nombre)
    if en_path and Path(en_path).suffix.casefold() == ".exe":
        return "Ruta encontrada: %s" % str(Path(en_path).resolve())

    raices_menu = []
    for variable in ("APPDATA", "PROGRAMDATA"):
        perfil = os.environ.get(variable)
        if perfil:
            raices_menu.append(
                Path(perfil) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            )
    accesos = []
    for raiz in raices_menu:
        if not raiz.is_dir():
            continue
        for dirpath, _, filenames in os.walk(raiz):
            for filename in filenames:
                if not filename.casefold().endswith((".exe", ".lnk")):
                    continue
                stem = Path(filename).stem.casefold()
                ratio = difflib.SequenceMatcher(None, nombre_lower, stem).ratio()
                if nombre_lower in stem or ratio >= 0.72:
                    accesos.append(
                        (
                            stem != nombre_lower,
                            nombre_lower not in stem,
                            -ratio,
                            str((Path(dirpath) / filename).resolve()),
                        )
                    )
    if accesos:
        accesos.sort()
        return "Ruta encontrada: %s" % accesos[0][3]

    archivos = []
    coincidencias_fuzzy = []
    directorios = _unidades_locales()
    if not directorios:
        directorios = [Path.home()]
    for raiz in directorios:
        if not raiz.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(raiz):
            dirnames[:] = [d for d in dirnames if d not in ("Windows", "System32", "System32\\w64", "__pycache__")]
            rel = Path(dirpath).relative_to(raiz)
            if len(rel.parts) >= 5:
                dirnames[:] = []
            for d in dirnames:
                if nombre_lower in d.lower():
                    carpeta = str((Path(dirpath) / d).resolve())
                    try:
                        contenidos = os.listdir(carpeta)
                    except OSError:
                        contenidos = []
                    ejecutables = [
                        x for x in contenidos
                        if x.lower().endswith((".exe", ".lnk"))
                        and os.path.isfile(os.path.join(carpeta, x))
                        and x.lower() not in (
                            "crashpad_handler.exe",
                            "unitycrashhandler64.exe",
                            "sentry.dll",
                        )
                    ]
                    ejecutables.sort(
                        key=lambda x: (
                            nombre_lower not in Path(x).stem.casefold(),
                            x.casefold(),
                        )
                    )
                    archivos.extend(
                        str((Path(carpeta) / x).resolve())
                        for x in ejecutables
                    )
                ratio = difflib.SequenceMatcher(None, nombre_lower, d.lower()).ratio()
                if ratio >= 0.72:
                    carpeta = str((Path(dirpath) / d).resolve())
                    try:
                        for x in os.listdir(carpeta):
                            if x.lower().endswith((".exe", ".lnk")):
                                if (
                                    x.lower() not in (
                                        "crashpad_handler.exe",
                                        "unitycrashhandler64.exe",
                                        "sentry.dll",
                                    )
                                    and os.path.isfile(os.path.join(carpeta, x))
                                ):
                                    coincidencias_fuzzy.append(str((Path(carpeta) / x).resolve()))
                                    break
                    except OSError:
                        pass
            # 2. Buscar ejecutables con nombre similar
            for x in filenames:
                if x.lower().endswith((".exe", ".lnk")) and nombre_lower in x.lower():
                    archivos.append(str((Path(dirpath) / x).resolve()))
                if x.lower().endswith((".exe", ".lnk")):
                    ratio = difflib.SequenceMatcher(None, nombre_lower, x.lower()).ratio()
                    if ratio >= 0.72:
                        coincidencias_fuzzy.append(str((Path(dirpath) / x).resolve()))
    archivos = list(dict.fromkeys(archivos))
    for candidato in coincidencias_fuzzy:
        if candidato not in archivos:
            archivos.append(candidato)
    if not archivos:
        return "No encontré '%s' en las carpetas que puedo revisar." % nombre
    # Preferir el ejecutable que coincide con el nombre solicitado.
    for p in archivos:
        p_lower = p.lower()
        if p_lower.endswith((".exe", ".lnk")):
            nombre_archivo = p_lower.split("\\")[-1]
            if nombre_lower in nombre_archivo:
                return "Ruta encontrada: %s" % p
    # Si no hay coincidencia exacta, devolver el primero que sea un ejecutable
    for p in archivos:
        if p.lower().endswith((".exe", ".lnk")):
            return "Ruta encontrada: %s" % p
    return "\n".join(["Ruta encontrada: %s" % p for p in archivos[:5]])
