"""Read-only, local Windows telemetry without window titles or keystrokes."""

import ctypes
import os
import shutil
import subprocess
import threading
from ctypes import wintypes

_CPU_LOCK = threading.Lock()
_CPU_PREVIO = None
_PROCESO_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259


class _LastInputInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("dwTime", wintypes.DWORD),
    ]


class _FileTime(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _exigir_windows():
    if os.name != "nt":
        raise OSError("La observación del equipo requiere Windows.")


def _nombre_proceso(pid):
    if not pid:
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    proceso = kernel32.OpenProcess(
        _PROCESO_QUERY_LIMITED_INFORMATION, False, int(pid)
    )
    if not proceso:
        return None
    try:
        ruta = ctypes.create_unicode_buffer(32768)
        longitud = wintypes.DWORD(len(ruta))
        if not kernel32.QueryFullProcessImageNameW(
            proceso, 0, ruta, ctypes.byref(longitud)
        ):
            return None
        return os.path.splitext(os.path.basename(ruta.value))[0]
    finally:
        kernel32.CloseHandle(proceso)


def leer_actividad_windows():
    _exigir_windows()
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.GetLastInputInfo.argtypes = [ctypes.POINTER(_LastInputInfo)]
    user32.GetLastInputInfo.restype = wintypes.BOOL
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    ]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    kernel32.GetTickCount.restype = wintypes.DWORD

    ultima_entrada = _LastInputInfo()
    ultima_entrada.cbSize = ctypes.sizeof(ultima_entrada)
    if not user32.GetLastInputInfo(ctypes.byref(ultima_entrada)):
        raise ctypes.WinError(ctypes.get_last_error())
    inactividad_ms = (
        int(kernel32.GetTickCount()) - int(ultima_entrada.dwTime)
    ) & 0xFFFFFFFF

    pid = wintypes.DWORD()
    ventana = user32.GetForegroundWindow()
    if ventana:
        user32.GetWindowThreadProcessId(ventana, ctypes.byref(pid))
    return {
        "aplicacion": _nombre_proceso(pid.value),
        "pid": int(pid.value) or None,
        "inactividad_segundos": inactividad_ms // 1000,
    }


def proceso_sigue_abierto(pid, nombre_esperado=None):
    _exigir_windows()
    if not pid:
        return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetExitCodeProcess.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    proceso = kernel32.OpenProcess(
        _PROCESO_QUERY_LIMITED_INFORMATION, False, int(pid)
    )
    if not proceso:
        return False
    try:
        codigo_salida = wintypes.DWORD()
        sigue = bool(
            kernel32.GetExitCodeProcess(proceso, ctypes.byref(codigo_salida))
            and codigo_salida.value == _STILL_ACTIVE
        )
        if not sigue or not nombre_esperado:
            return sigue
        nombre_actual = _nombre_proceso(pid)
        return bool(
            nombre_actual
            and nombre_actual.casefold() == str(nombre_esperado).casefold()
        )
    finally:
        kernel32.CloseHandle(proceso)


def _valor_filetime(valor):
    return (int(valor.dwHighDateTime) << 32) | int(valor.dwLowDateTime)


def leer_recursos_windows():
    global _CPU_PREVIO
    _exigir_windows()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetSystemTimes.argtypes = [
        ctypes.POINTER(_FileTime),
        ctypes.POINTER(_FileTime),
        ctypes.POINTER(_FileTime),
    ]
    kernel32.GetSystemTimes.restype = wintypes.BOOL
    kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MemoryStatusEx)]
    kernel32.GlobalMemoryStatusEx.restype = wintypes.BOOL

    idle, kernel, usuario = _FileTime(), _FileTime(), _FileTime()
    if not kernel32.GetSystemTimes(
        ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(usuario)
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    actual = (
        _valor_filetime(idle),
        _valor_filetime(kernel) + _valor_filetime(usuario),
    )
    with _CPU_LOCK:
        previo = _CPU_PREVIO
        _CPU_PREVIO = actual
    cpu_pct = None
    if previo:
        inactivo = actual[0] - previo[0]
        total = actual[1] - previo[1]
        if total > 0:
            cpu_pct = round(max(0.0, min(100.0, 100.0 * (total - inactivo) / total)), 1)

    memoria = _MemoryStatusEx()
    memoria.dwLength = ctypes.sizeof(memoria)
    if not kernel32.GlobalMemoryStatusEx(ctypes.byref(memoria)):
        raise ctypes.WinError(ctypes.get_last_error())
    return {
        "cpu_pct": cpu_pct,
        "memoria_pct": int(memoria.dwMemoryLoad),
        "memoria_total_bytes": int(memoria.ullTotalPhys),
    }


def _temperatura_acpi_powershell():
    powershell = shutil.which("powershell.exe")
    if not powershell:
        return None
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "Get-CimInstance -Namespace root/wmi "
        "-ClassName MSAcpi_ThermalZoneTemperature | "
        "ForEach-Object { [math]::Round($_.CurrentTemperature / 10 - 273.15, 1) }"
    )
    try:
        resultado = subprocess.run(
            [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if resultado.returncode:
        return None
    temperaturas = []
    for linea in resultado.stdout.splitlines():
        try:
            valor = float(linea.strip())
        except ValueError:
            continue
        if 0 < valor < 150:
            temperaturas.append(valor)
    return max(temperaturas) if temperaturas else None


def _temperatura_gpu_nvidia():
    nvidia_smi = shutil.which("nvidia-smi.exe") or shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None
    try:
        resultado = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if resultado.returncode:
        return None
    temperaturas = []
    for linea in resultado.stdout.splitlines():
        try:
            valor = float(linea.strip())
        except ValueError:
            continue
        if 0 < valor < 150:
            temperaturas.append(valor)
    return max(temperaturas) if temperaturas else None


def leer_observacion_pc():
    """Return foreground app, idle time, CPU/RAM, and available temperatures."""
    actividad = leer_actividad_windows()
    recursos = leer_recursos_windows()
    temperatura_acpi = _temperatura_acpi_powershell()
    temperatura_gpu = _temperatura_gpu_nvidia()
    return {
        **actividad,
        **recursos,
        "temperatura_acpi_c": temperatura_acpi,
        "temperatura_gpu_c": temperatura_gpu,
        "temperaturas_disponibles": (
            temperatura_acpi is not None or temperatura_gpu is not None
        ),
    }
