"""Local Windows notifications for Rubi's calendar reminders."""

import base64
import os
import shutil
import subprocess


def notificar(titulo, mensaje):
    if os.name != "nt":
        return "Error: las notificaciones de Rubi requieren Windows."
    titulo = str(titulo).strip()[:120]
    mensaje = str(mensaje).strip()[:1000]
    if not titulo or not mensaje:
        return "Error: la notificación necesita título y mensaje."
    ejecutable = shutil.which("powershell.exe")
    if not ejecutable:
        return "Error: no encontré PowerShell para mostrar la notificación."

    titulo_b64 = base64.b64encode(titulo.encode("utf-8")).decode("ascii")
    mensaje_b64 = base64.b64encode(mensaje.encode("utf-8")).decode("ascii")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "Add-Type -AssemblyName System.Drawing; "
        "$t=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('%s')); "
        "$m=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('%s')); "
        "$n=New-Object System.Windows.Forms.NotifyIcon; "
        "$n.Icon=[System.Drawing.SystemIcons]::Information; "
        "$n.BalloonTipTitle=$t; $n.BalloonTipText=$m; $n.Visible=$true; "
        "$n.ShowBalloonTip(5000); Start-Sleep -Seconds 6; $n.Dispose()"
    ) % (titulo_b64, mensaje_b64)
    try:
        resultado = subprocess.run(
            [ejecutable, "-NoProfile", "-NonInteractive", "-STA", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return "Error: PowerShell tardó demasiado al mostrar la notificación."
    except OSError as error:
        return "Error: no pude iniciar PowerShell: %s" % error
    if resultado.returncode:
        detalle = (resultado.stderr or resultado.stdout or "").strip()[:1000]
        return "Error: Windows no mostró la notificación%s" % (
            ": " + detalle if detalle else "."
        )
    return "Notificación enviada."
