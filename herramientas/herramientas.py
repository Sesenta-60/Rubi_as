# Herramientas independientes: hora, calcular, terminal, abrir, herramientas de usuario y métodos

import ast
import keyword
import re
import subprocess
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
USER_TOOLS = BASE / "herramientas_usuario"
MARCA_HERRAMIENTA_AUTOACTIVADA = "# Rubi: autoactivada tras validación"

PELIGROSO = re.compile(
    r"\b(rm\s+-rf|del\s+/fs|format\s|diskpart|shutdown|taskkill|"
    r"reg\s+delete|curl[^\n]*\|\s*(sh|bash)|iwr[^\n]*\|\s*iex)\b",
    re.I,
)
CONFIRMAR = None  # callback opcional


def hora():
    return datetime.now().strftime("Hoy es %A %d de %B de %Y, %H:%M:%S.")


def calcular(expresion):
    try:
        nodo = ast.parse(str(expresion), mode="eval")
        permitidos = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
                      ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod,
                      ast.Pow, ast.USub, ast.UAdd)
        if any(not isinstance(n, permitidos) for n in ast.walk(nodo)):
            return "Error: solo operaciones aritméticas simples."
        return "Resultado: %s" % eval(compile(nodo, "<calc>", "eval"), {"__builtins__": {}}, {})
    except Exception as e:
        return "No pude calcularlo: %s" % e


def terminal(comando, timeout=30):
    comando = str(comando).strip()
    if not comando:
        return "Error: comando vacío."
    if PELIGROSO.search(comando):
        if CONFIRMAR is None or not CONFIRMAR(comando):
            return "Comando peligroso: requiere confirmación del señor. No se ejecutó."
    try:
        r = subprocess.run(comando, shell=True, cwd=str(BASE), capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=timeout)
        salida = (r.stdout or "") + (r.stderr or "")
        return "Terminal (código %d):%s%s" % (r.returncode, "\n" + salida[:5000] if salida else "", "")
    except subprocess.TimeoutExpired:
        return "Error: el comando tardó más de %ds y se canceló." % timeout
    except Exception as e:
        return "Error al ejecutar: %s" % e


def abrir(objetivo):
    import os
    ruta = Path(str(objetivo).strip().strip('"')).expanduser()
    if not ruta.exists():
        return "Error: la ruta no existe: %s" % ruta
    ruta = ruta.resolve()
    if ruta.is_file() and ruta.suffix.casefold() == ".exe":
        try:
            proceso = subprocess.Popen(
                [str(ruta)],
                cwd=str(ruta.parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            return "Error: no pude iniciar %s: %s" % (ruta, error)
        return "Proceso iniciado (PID %s): %s" % (proceso.pid, ruta)
    try:
        os.startfile(str(ruta))
    except OSError as error:
        return "Error: Windows no pudo abrir %s: %s" % (ruta, error)
    if ruta.suffix.casefold() == ".lnk":
        return (
            "Windows aceptó la solicitud para iniciar el acceso directo: %s. "
            "Rubi no puede confirmar que la ventana de la aplicación esté visible."
            % ruta
        )
    if ruta.is_dir():
        return "Windows aceptó la solicitud para abrir la carpeta: %s" % ruta
    return "Windows aceptó la solicitud para abrir el archivo: %s" % ruta


def crear_herramienta(nombre, descripcion, codigo):
    nombre = re.sub(r"\W", "_", str(nombre)).strip("_").lower()
    codigo = str(codigo).strip()
    if not nombre or not nombre.isidentifier() or keyword.iskeyword(nombre):
        return "Error: el nombre debe ser un identificador válido de Python."
    if not codigo:
        return "Error: hace falta el código de la herramienta."
    try:
        arbol = ast.parse(codigo)
    except SyntaxError as error:
        return "Error: el código tiene sintaxis inválida: %s" % error
    funciones = [
        nodo for nodo in arbol.body if isinstance(nodo, ast.FunctionDef)
    ]
    if not any(funcion.name == nombre for funcion in funciones):
        return "Error: el código debe definir una función reutilizable llamada %s." % nombre
    if len(funciones) != len(arbol.body):
        return "Error: el módulo solo puede contener definiciones de funciones."
    for funcion in funciones:
        argumentos = funcion.args
        if (
            funcion.decorator_list
            or funcion.returns is not None
            or any(
                arg.annotation is not None
                for arg in argumentos.posonlyargs + argumentos.args
            )
            or any(arg.annotation is not None for arg in argumentos.kwonlyargs)
            or argumentos.vararg is not None
            or argumentos.kwarg is not None
            or any(not isinstance(valor, ast.Constant) for valor in argumentos.defaults)
            or any(
                valor is not None and not isinstance(valor, ast.Constant)
                for valor in argumentos.kw_defaults
            )
        ):
            return (
                "Error: las herramientas nuevas requieren funciones con "
                "parámetros explícitos y sin decoradores ni expresiones ejecutables "
                "al cargarse."
            )
    USER_TOOLS.mkdir(parents=True, exist_ok=True)
    archivo_destino = USER_TOOLS / ("tool_" + nombre + ".py")
    if archivo_destino.exists():
        return "Error: ya existe una herramienta llamada %s; no la sobrescribí." % nombre
    texto_descripcion = "".join(
        caracter for caracter in str(descripcion) if caracter.isprintable()
    )
    descripcion = " ".join(texto_descripcion.split())[:150]
    cabecera = (
        MARCA_HERRAMIENTA_AUTOACTIVADA + "\n"
        "# %s\n\n" % descripcion
    )
    archivo_destino.write_text(cabecera + codigo + "\n", encoding="utf-8")
    return "Herramienta lista para activación automática: %s" % nombre


def cargar_herramientas_usuario(nombre=None, automaticas=False):
    import importlib.util
    if not USER_TOOLS.exists():
        return []
    if nombre is not None:
        archivos = [USER_TOOLS / ("tool_" + str(nombre) + ".py")]
    else:
        archivos = sorted(USER_TOOLS.glob("tool_*.py"))
    ACTIVADAS = []
    for f in archivos:
        if not f.is_file():
            continue
        cabecera = f.read_text(encoding="utf-8").splitlines()[:1]
        es_automatica = bool(
            cabecera and cabecera[0] == MARCA_HERRAMIENTA_AUTOACTIVADA
        )
        if es_automatica != automaticas:
            continue
        nombre = f.stem[5:]
        try:
            spec = importlib.util.spec_from_file_location("tool_" + nombre, f)
            if spec is None or spec.loader is None:
                raise ImportError("no se pudo crear el cargador del módulo")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fn = getattr(mod, nombre, None)
            if callable(fn):
                ACTIVADAS.append((nombre, fn))
            else:
                raise AttributeError(
                    "el módulo no define una función llamada %s" % nombre
                )
        except Exception as error:
            raise RuntimeError(
                "No pude cargar %s: %s: %s"
                % (f.name, type(error).__name__, error)
            ) from error
    return ACTIVADAS


def metodos(nombre=None, datos=None, contexto=None):
    """Herramienta de métodos numéricos."""
    import metodos as M

    if nombre is None:
        output = []
        for clave, reg in M.REGISTRO_METODOS.items():
            output.append("=== " + clave + " ===")
            output.append("  Clase: " + reg["clase"])
            output.append("  Firma: " + reg["firma"])
            output.append("  Cuándo aplica: " + reg["cuando_aplica"])
            output.append("  Condiciones: " + reg["condiciones"])
            output.append("  Modos de fallo: " + reg["modos_fallo"])
            output.append("  Uso: " + reg["uso"])
        return chr(10).join(output)

    if not datos or not any(k in datos for k in ("f", "a", "b")):
        if contexto:
            clas, datos_ext = M.clasificar(contexto)
            if clas == "raices":
                datos_ext = M.extraer_raices(contexto)
                for k in ("f", "a", "b"):
                    if k in datos_ext:
                        if k in ("a", "b"):
                            try:
                                datos_ext[k] = float(datos_ext[k])
                            except (ValueError, TypeError):
                                pass
                        datos = {**datos, **datos_ext}
            elif clas == "sistema_lineal":
                datos = {**datos_ext, **(datos or {})}
            elif clas == "integral":
                datos = {**datos_ext, **(datos or {})}

    resultado = M.ejecutar_metodo_flex(nombre, datos if datos else {})

    if isinstance(resultado, str):
        return resultado

    metodo = resultado.get("metodo", nombre)
    reg = M.REGISTRO_METODOS.get(metodo, {})
    output = [
        "MÉTODO: " + metodo,
        "Clase: " + reg.get("clase", ""),
        "Firma: " + reg.get("firma", ""),
        "Cuándo aplica: " + reg.get("cuando_aplica", ""),
        "Condiciones: " + reg.get("condiciones", ""),
        "Modos de fallo: " + reg.get("modos_fallo", ""),
        "Datos ingresados: " + str(datos),
        "",
    ]

    pasos = resultado.get("pasos", [])
    if pasos:
        output.append("TABLA DE PASOS:")
        if isinstance(pasos[0], dict):
            claves = list(pasos[0].keys())
            output.append(" | ".join(str(k) for k in claves))
            for p in pasos:
                output.append(" | ".join(str(v) for v in p.values()))
        else:
            output.append("Pasos: " + str(pasos))

    solucion = resultado.get("solucion")
    if solucion is not None:
        output.append("")
        output.append("== SOLUCIÓN ==")
        output.append(str(solucion))

    err = resultado.get("error")
    if err:
        output.append("")
        output.append("== ERROR/NOTA ==")
        output.append(str(err))

    return chr(10).join(output)
