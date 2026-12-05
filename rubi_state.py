"""Local persistent state shared by Rubi's tools and background services."""

import os
import sqlite3
from pathlib import Path


def _directorio_datos():
    configurado = os.environ.get("RUBI_DATA_DIR")
    if configurado:
        return Path(configurado).expanduser()
    return Path(__file__).resolve().parent / "estado"


DATA_DIR = _directorio_datos()
DB_PATH = DATA_DIR / "rubi.sqlite3"
CALENDAR_PATH = DATA_DIR / "calendario.json"
PROACTIVITY_PATH = DATA_DIR / "proactividad.json"


def conectar():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conexion = sqlite3.connect(str(DB_PATH), timeout=10)
    conexion.row_factory = sqlite3.Row
    try:
        conexion.execute("PRAGMA foreign_keys = ON")
        conexion.execute("PRAGMA journal_mode = WAL")
        conexion.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memorias (
                id TEXT PRIMARY KEY,
                contenido TEXT NOT NULL,
                categoria TEXT NOT NULL,
                creada_en TEXT NOT NULL,
                actualizada_en TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memorias_actualizada
                ON memorias(actualizada_en DESC);
            CREATE TABLE IF NOT EXISTS monitor_jobs (
                id TEXT PRIMARY KEY,
                nombre TEXT NOT NULL UNIQUE,
                intervalo_segundos INTEGER NOT NULL CHECK(intervalo_segundos > 0),
                habilitado INTEGER NOT NULL DEFAULT 0,
                estado TEXT NOT NULL DEFAULT 'detenido',
                iniciado_en TEXT,
                finalizado_en TEXT,
                siguiente_ejecucion REAL,
                ultimo_error TEXT,
                actualizado_en TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS monitor_events (
                id TEXT PRIMARY KEY,
                monitor_id TEXT NOT NULL,
                observado_en TEXT NOT NULL,
                tipo TEXT NOT NULL,
                resumen TEXT NOT NULL,
                datos_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_monitor_events_observado
                ON monitor_events(observado_en DESC);
            CREATE TABLE IF NOT EXISTS calendar_reminders (
                evento_id TEXT NOT NULL,
                inicio TEXT NOT NULL,
                minutos_antes INTEGER NOT NULL,
                estado TEXT NOT NULL,
                intentos INTEGER NOT NULL DEFAULT 0,
                notificado_en TEXT,
                siguiente_intento REAL,
                ultimo_error TEXT,
                actualizado_en REAL NOT NULL,
                PRIMARY KEY (evento_id, inicio, minutos_antes)
            );
            CREATE TABLE IF NOT EXISTS pc_activity (
                ultimo_input_utc TEXT PRIMARY KEY
            );
            CREATE TABLE IF NOT EXISTS mobile_conversations (
                id TEXT PRIMARY KEY,
                history_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
    except Exception:
        conexion.close()
        raise
    return conexion
