"""Find and gracefully close matching Windows processes."""

import os
import re
import subprocess


_COMANDO_PROCESOS = r"""
$ErrorActionPreference = 'Stop'
$accion = $env:RUBI_PROCESS_ACTION
$consulta = $env:RUBI_PROCESS_QUERY
$objetivo = ($consulta -replace '[^a-zA-Z0-9]', '').ToLowerInvariant()
if ($accion -eq 'buscar') {
    $coincidencias = @(Get-Process | Where-Object {
        $nombre = ($_.ProcessName -replace '[^a-zA-Z0-9]', '').ToLowerInvariant()
        $nombre.Contains($objetivo)
    })
    if ($coincidencias.Count -eq 0) {
        Write-Output 'No se encontró un proceso coincidente.'
        exit 0
    }
    $lista = @($coincidencias | ForEach-Object {
        '{0} (PID {1})' -f $_.ProcessName, $_.Id
    })
    Write-Output ('Procesos encontrados: ' + ($lista -join '; '))
    exit 0
}

$id = [int]$env:RUBI_PROCESS_ID
$proceso = Get-Process -Id $id
$nombre = ($proceso.ProcessName -replace '[^a-zA-Z0-9]', '').ToLowerInvariant()
if (-not $nombre.Contains($objetivo)) {
    Write-Error 'El proceso ya no coincide con la aplicación solicitada.'
    exit 1
}
if (-not $proceso.CloseMainWindow()) {
    Write-Error 'El proceso no aceptó una solicitud de cierre normal.'
    exit 1
}
if ($proceso.WaitForExit(10000)) {
    Write-Output ('Proceso cerrado: {0} (PID {1}).' -f $proceso.ProcessName, $id)
    exit 0
}
Write-Error 'El proceso continúa abierto después de solicitar el cierre normal.'
exit 1
"""


def procesos(accion, consulta, pid=None):
    """Find matching processes or close one after confirming its name."""
    accion = str(accion).strip().lower()
    consulta = str(consulta).strip()
    if accion not in {"buscar", "cerrar"}:
        return "Error: accion debe ser buscar o cerrar."
    if not consulta or not re.search(r"[a-zA-Z0-9]", consulta):
        return "Error: consulta debe incluir el nombre de la aplicación."
    if accion == "cerrar":
        if isinstance(pid, bool):
            return "Error: pid debe ser un identificador de proceso válido."
        try:
            pid = int(pid)
        except (TypeError, ValueError):
            return "Error: para cerrar, proporciona el PID devuelto por la búsqueda."
        if pid < 1:
            return "Error: pid debe ser un identificador de proceso válido."
    elif pid is not None:
        return "Error: pid solo se usa con accion cerrar."
    if os.name != "nt":
        return "Error: la gestión de procesos solo está disponible en Windows."

    entorno = os.environ.copy()
    entorno.update({
        "RUBI_PROCESS_ACTION": accion,
        "RUBI_PROCESS_QUERY": consulta,
        "RUBI_PROCESS_ID": str(pid or ""),
    })
    try:
        resultado = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _COMANDO_PROCESOS],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            env=entorno,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "Error: la operación de procesos superó el límite de 15 segundos."
    except OSError as error:
        return "Error: no pude iniciar PowerShell: %s" % error
    salida = "\n".join(
        parte.strip()
        for parte in (resultado.stdout, resultado.stderr)
        if parte and parte.strip()
    )
    if resultado.returncode:
        return "Error al %s el proceso: %s" % (
            "cerrar" if accion == "cerrar" else "buscar",
            salida or "PowerShell devolvió código %d." % resultado.returncode,
        )
    return salida or "Error: PowerShell no devolvió un resultado."
