"""Explicit per-user Windows login startup for Rubi's resident service."""

import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
NOMBRE_INICIO = "RubiServicio.vbs"


def _es_windows():
    return os.name == "nt"


def _directorio_inicio():
    appdata = os.environ.get("APPDATA")
    if not appdata:
        raise OSError("Windows no proporcionó la carpeta APPDATA del usuario.")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def _escapar_vbs(valor):
    return str(valor).replace('"', '""')


def instalar_inicio():
    if not _es_windows():
        return "Error: el inicio automático solo está disponible en Windows."
    try:
        directorio = _directorio_inicio()
        directorio.mkdir(parents=True, exist_ok=True)
        archivo = directorio / NOMBRE_INICIO
        carpeta = _escapar_vbs(BASE)
        datos = _escapar_vbs(BASE / "estado")
        lanzador = _escapar_vbs(BASE / "Rubi.bat")
        comando = _escapar_vbs('cmd.exe /c ""%s" --servicio"' % lanzador)
        archivo.write_text(
            'Set shell = CreateObject("WScript.Shell")\r\n'
            'shell.CurrentDirectory = "%s"\r\n'
            'If shell.Environment("Process")("RUBI_DATA_DIR") = "" Then\r\n'
            '  shell.Environment("Process")("RUBI_DATA_DIR") = "%s"\r\n'
            "End If\r\n"
            'shell.Run "%s", 1, False\r\n' % (carpeta, datos, comando),
            encoding="utf-8",
        )
    except OSError as error:
        return "Error: no pude configurar el inicio automático: %s" % error
    return "Inicio automático configurado para este usuario: %s" % archivo


def quitar_inicio():
    if not _es_windows():
        return "Error: el inicio automático solo está disponible en Windows."
    try:
        archivo = _directorio_inicio() / NOMBRE_INICIO
        if not archivo.exists():
            return "No encontré una configuración de inicio automático de Rubi."
        archivo.unlink()
    except OSError as error:
        return "Error: no pude quitar el inicio automático: %s" % error
    return "Inicio automático de Rubi eliminado."
