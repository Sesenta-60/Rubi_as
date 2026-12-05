"""Central tool registry and dispatcher."""

import inspect
import keyword
import logging
import re
from pathlib import Path

from .archivo import archivo, buscar_archivos, leer_pdf
from .calendario import calendario
from .herramientas import (
    abrir,
    calcular,
    crear_herramienta,
    cargar_herramientas_usuario,
    hora,
    metodos,
    terminal,
)
from .memoria import memoria
from .procesos import procesos
from .rutas import buscar_ejecutable, rutas
from .web import buscar_web

BASE = Path(__file__).resolve().parent.parent
USER_TOOLS = BASE / "herramientas_usuario"

REGISTRO = {
    "archivo": (archivo, ["accion", "ruta", "contenido"], "leer | escribir | listar archivos"),
    "rutas": (rutas, ["nombre"], "encontrar ruta absoluta de archivo o carpeta"),
    "memoria": (
        memoria,
        ["accion", "dato", "identificador", "categoria", "confirmar"],
        "guardar, buscar, actualizar o borrar notas locales por ID",
    ),
    "hora": (hora, [], "fecha y hora actual"),
    "calcular": (calcular, ["expresion"], "operaciones aritméticas"),
    "terminal": (
        terminal,
        ["comando"],
        "ejecutar un comando de sistema solo si no existe una herramienta especializada",
    ),
    "abrir": (
        abrir,
        ["objetivo"],
        "abrir aplicación, carpeta o archivo con la aplicación predeterminada",
    ),
    "buscar_web": (buscar_web, ["consulta"], "buscar en internet"),
    "calendario": (
        calendario,
        [
            "accion", "identificador", "titulo", "inicio", "fin",
            "descripcion", "recordatorio_minutos",
        ],
        "consultar y editar el calendario local sin internet",
    ),
    "crear_herramienta": (
        crear_herramienta,
        ["nombre", "descripcion", "codigo"],
        "crear, validar y activar una herramienta general reutilizable",
    ),
    "buscar_ejecutable": (buscar_ejecutable, ["nombre"], "buscar ejecutable por nombre"),
    "procesos": (
        procesos,
        ["accion", "consulta", "pid"],
        "buscar procesos por nombre y solicitar el cierre normal de un PID confirmado",
    ),
    "buscar_archivos": (
        buscar_archivos,
        ["consulta", "ubicacion", "tipo", "alcance", "limite"],
        "buscar archivos por nombre o tipo, ordenados por fecha; alcance usuario o equipo",
    ),
    "leer_pdf": (leer_pdf, ["accion", "ruta", "paginas"], "leer/resumir archivo PDF"),
    "metodos": (
        metodos, ["nombre", "datos", "contexto"],
        "ejecutar método numérico: nombre del catálogo y datos como objeto; "
        "por ejemplo simpson con datos f, a, b y n",
    ),
}


def inspeccionar_herramienta(nombre, metodo=None):
    """Muestra el código de una herramienta registrada sin ejecutarlo ni editarlo."""
    objetivo = resolver(nombre)
    if objetivo not in REGISTRO:
        return "Error: herramienta desconocida '%s'." % nombre
    funcion = REGISTRO[objetivo][0]
    if metodo is not None:
        if objetivo != "metodos":
            return "Error: metodo solo se admite al inspeccionar metodos."
        import metodos as M
        clave = str(metodo).lower().strip()
        if clave not in M.REGISTRO_METODOS:
            return "Error: método desconocido '%s'." % metodo
        atributo = {"rk4": "RK4", "bisection": "biseccion"}.get(
            clave, clave.replace("-", "_")
        )
        funcion = getattr(M, atributo, None)
        if not callable(funcion):
            return "Error: el método '%s' no expone una función individual." % metodo
    try:
        fuente = inspect.getsource(funcion)
        archivo = inspect.getsourcefile(funcion)
    except (OSError, TypeError) as error:
        return "Error: no pude inspeccionar %s: %s" % (objetivo, error)
    etiqueta = "%s/%s" % (objetivo, metodo) if metodo is not None else objetivo
    return "Fuente de %s (%s):\n%s" % (etiqueta, archivo, fuente)


REGISTRO["inspeccionar_herramienta"] = (
    inspeccionar_herramienta,
    ["nombre", "metodo"],
    "leer el código de una herramienta registrada o un método numérico "
    "(nombre='metodos', metodo=nombre); no repara ni ejecuta código",
)


def activar_herramientas_usuario(nombre=None, automaticas=False):
    """Register validated generated tools or manually added user tools."""
    activadas = []
    errores = []
    if nombre is not None and (
        not str(nombre).isidentifier() or keyword.iskeyword(str(nombre))
    ):
        return "No se pudo activar: nombre de herramienta no válido."

    try:
        herramientas_usuario = cargar_herramientas_usuario(
            nombre=nombre,
            automaticas=automaticas,
        )
    except (OSError, RuntimeError) as error:
        return "No se pudo activar la herramienta: %s" % error

    for nombre_cargado, funcion in herramientas_usuario:
        if nombre_cargado in REGISTRO:
            errores.append(
                "%s: ya existe una herramienta con ese nombre" % nombre_cargado
            )
            continue
        try:
            firma = inspect.signature(funcion)
        except (TypeError, ValueError) as error:
            errores.append(
                "%s: no pude leer su firma: %s" % (nombre_cargado, error)
            )
            continue
        if any(
            parametro.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            )
            for parametro in firma.parameters.values()
        ):
            errores.append(
                "%s: usa parámetros explícitos, no *args/**kwargs"
                % nombre_cargado
            )
            continue
        parametros = list(firma.parameters)
        REGISTRO[nombre_cargado] = (
            funcion,
            parametros,
            (
                "herramienta reutilizable creada por Rubi"
                if automaticas
                else "herramienta personal aprobada por el usuario"
            ),
        )
        activadas.append(nombre_cargado)

    mensajes = []
    if activadas:
        mensajes.append("Herramientas activadas: " + ", ".join(activadas))
    if errores:
        mensajes.append("No se pudieron activar: " + "; ".join(errores))
    if not mensajes:
        mensajes.append("No hay herramientas nuevas pendientes de activar.")
    return "\n".join(mensajes)


ALIAS = {
    "leer_archivo": ("archivo", {"accion": "leer"}),
    "escribir_archivo": ("archivo", {"accion": "escribir"}),
    "listar": ("archivo", {"accion": "listar"}),
    "archivos": ("archivo", {"accion": "listar"}),
    "ruta": "rutas",
    "ruta_de": "rutas",
    "recordar": ("memoria", {"accion": "guardar"}),
    "memoria_guardar": ("memoria", {"accion": "guardar"}),
    "memoria_leer": ("memoria", {"accion": "leer"}),
    "memoria_borrar": ("memoria", {"accion": "borrar"}),
    "buscar_archivo_reciente": (
        "buscar_archivos",
        {"consulta": "", "limite": 1},
    ),
}


def resolver(nombre):
    objetivo = ALIAS.get(str(nombre).lower(), str(nombre).lower())
    return objetivo[0] if isinstance(objetivo, tuple) else objetivo


def ejecutar(nombre, args):
    objetivo = ALIAS.get(str(nombre).lower(), str(nombre).lower())
    fijos = {}
    if isinstance(objetivo, tuple):
        objetivo, fijos = objetivo
    if objetivo not in REGISTRO:
        return "Error: herramienta desconocida '%s'." % nombre

    funcion, parametros, _ = REGISTRO[objetivo]
    if isinstance(args, dict):
        recibidos = dict(args)
    elif isinstance(args, (list, tuple)):
        libres = [param for param in parametros if param not in fijos]
        if len(args) > len(libres):
            return "Error: demasiados argumentos para %s. Parámetros: %s." % (
                objetivo, ", ".join(libres)
            )
        recibidos = {
            param: args[index]
            for index, param in enumerate(libres[:len(args)])
        }
    else:
        recibidos = {parametros[0]: args} if parametros and parametros[0] not in fijos else {}

    desconocidos = [key for key in recibidos if key not in parametros]
    if desconocidos:
        return "Error: argumentos desconocidos para %s: %s. Parámetros: %s." % (
            objetivo, ", ".join(map(str, desconocidos)), ", ".join(parametros)
        )
    kwargs = dict(fijos)
    kwargs.update(recibidos)
    if objetivo == "crear_herramienta":
        nombre_nuevo = re.sub(
            r"\W", "_", str(kwargs.get("nombre", ""))
        ).strip("_").lower()
        if nombre_nuevo in REGISTRO:
            return "Error: ya existe una herramienta llamada %s." % nombre_nuevo
    try:
        resultado = str(funcion(**kwargs))
        if (
            objetivo == "crear_herramienta"
            and resultado.startswith("Herramienta lista para activación automática: ")
        ):
            nombre_nuevo = resultado.rsplit(":", 1)[-1].strip()
            activacion = activar_herramientas_usuario(
                nombre=nombre_nuevo,
                automaticas=True,
            )
            if not activacion.startswith("Herramientas activadas: "):
                return "Error: no pude activar la herramienta creada. %s" % activacion
            parametros_nuevos = REGISTRO[nombre_nuevo][1]
            firma_nueva = ", ".join(parametros_nuevos)
            return (
                "Herramienta creada y activada: %s(%s). "
                "Su código pasó validación sintáctica y de interfaz. "
                "Úsala ahora para completar y verificar la petición."
                % (nombre_nuevo, firma_nueva)
            )
        return resultado
    except Exception as exc:
        return "Error al ejecutar %s: %s: %s" % (
            objetivo, type(exc).__name__, exc
        )


_resultado_autocarga = activar_herramientas_usuario(automaticas=True)
if (
    "No se pudo activar" in _resultado_autocarga
    or "No se pudieron activar:" in _resultado_autocarga
):
    logging.getLogger(__name__).warning(_resultado_autocarga)
