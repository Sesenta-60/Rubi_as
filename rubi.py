"""CLI entry point for the Rubi assistant."""

import sys

import herramientas as H
from rubi_core import autonomo, llamar, parse_tool_args, procesar_mensaje
from rubi_core import presencia, proactividad, rutinas
from rubi_core.agent import (
    _objetivo_apertura as _extraer_objetivo_apertura,
    PATRON_APERTURA,
    semilla,
)
from rubi_core.model import MODELO, URL
from rubi_core.protocol import TOOL_RE, extraer_json as _extraer_json

BASE = H.BASE
MAX_ITERS = 8
ACTIVADAS = set()


def _objetivo_es_apertura(mensaje):
    return bool(PATRON_APERTURA.match(str(mensaje).strip()))


def chat_loop():
    """Run continuous conversational mode with persistent in-session history."""
    presencia.iniciar_sesion("chat")
    try:
        historial = semilla()
        print("Rubi | agente local - chat continuo")
        print("Escribe tu mensaje. Escribe '/salir' para terminar.")
        print("-" * 40)

        while True:
            try:
                mensaje = input("\nseñor> ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\nAdiós, señor.")
                return
            if not mensaje:
                continue
            presencia.registrar_interaccion()
            if mensaje.lower() in {"/salir", "salir", "exit", "quit"}:
                print("Adiós, señor.")
                return
            if mensaje.lower() == "/confirmar":
                print("\n" + H.activar_herramientas_usuario())
                continue
            if mensaje.lower() == "/memoria":
                print("\n" + H.memoria(accion="leer"))
                continue
            if mensaje.lower() == "/calendario":
                print("\n" + H.calendario(accion="listar"))
                print(H.calendario(accion="ruta"))
                continue
            if mensaje.lower() == "/proactividad":
                try:
                    estado = proactividad.mostrar_configuracion()
                except ValueError as error:
                    print("\nNo pude cargar la configuración de proactividad: %s" % error)
                else:
                    print("\n" + estado)
                continue
            if mensaje.lower() == "/avisos":
                print("\n" + proactividad.historial_avisos())
                continue
            if mensaje.lower() == "/actividad":
                print("\n" + proactividad.historial_actividad())
                continue
            if mensaje.lower() == "/rutinas":
                try:
                    estado = rutinas.estado_rutinas()
                except ValueError as error:
                    print("\nNo pude cargar las rutinas: %s" % error)
                else:
                    print("\n" + estado)
                continue
            if mensaje.lower() == "/borrar":
                print(
                    "\nNo se borró nada. Para borrar todas las notas, "
                    "escribe /borrar todo."
                )
                continue
            if mensaje.lower() == "/borrar todo":
                print("\n" + H.memoria(accion="borrar_todo", confirmar="si"))
                continue

            respuesta, usadas = procesar_mensaje(mensaje, historial)
            historial.extend([
                {"role": "user", "content": mensaje},
                {"role": "assistant", "content": respuesta},
            ])
            print("\n" + respuesta)
            for herramienta in usadas:
                print("  [herramienta] " + herramienta)
    finally:
        presencia.cerrar_sesion("chat")


def main(argv=None):
    argumentos = sys.argv[1:] if argv is None else argv
    if argumentos:
        if argumentos in (["--servicio"], ["/servicio"]):
            from rubi_core.servicio import ejecutar_servicio

            return ejecutar_servicio()
        if argumentos in (["--movil"], ["/movil"]):
            from rubi_core.app_movil import ejecutar_servidor

            return ejecutar_servidor()
        if argumentos == ["--instalar-inicio"]:
            from rubi_core.inicio import instalar_inicio

            resultado = instalar_inicio()
            print(resultado)
            return 1 if resultado.startswith("Error:") else 0
        if argumentos == ["--quitar-inicio"]:
            from rubi_core.inicio import quitar_inicio

            resultado = quitar_inicio()
            print(resultado)
            return 1 if resultado.startswith("Error:") else 0
        tarea = " ".join(argumentos).strip()
        presencia.iniciar_sesion("tarea")
        try:
            presencia.registrar_interaccion()
            respuesta, usadas = autonomo(tarea)
            print(respuesta)
            for herramienta in usadas:
                print("  [herramienta] " + herramienta)
            return 0
        finally:
            presencia.cerrar_sesion("tarea")
    chat_loop()
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass
    raise SystemExit(main())
