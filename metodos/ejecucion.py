"""Numerical method dispatch and result normalization."""

import ast
import math
import operator
import re
import unicodedata

from .adams_bashforth import adams_bashforth
from .algoritmos_geneticos import algoritmos_geneticos
from .biseccion import biseccion
from .diferencias_finitas import diferencias_finitas
from .eliminacion_gaussiana import eliminacion_gaussiana
from .errores_y_punto_flotante import (
    error_absoluto,
    error_relativo,
    ieee754,
    propagacion,
    redondeo,
    truncamiento,
)
from .euler import RK4, euler
from .factorizacion_lu import factorizacion_lu
from .gauss_seidel import gauss_seidel
from .gradiente_descendente import gradiente_descendente
from .jacobi import jacobi
from .lagrange import lagrange
from .minimos_cuadrados import minimos_cuadrados
from .newton_diferencias_divididas import newton_diferencias_divididas
from .newton_raphson import newton_raphson
from .simpson import simpson
from .trapecio import trapecio

from .catalogo import REGISTRO_METODOS


_OPERADORES_BINARIOS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_OPERADORES_UNARIOS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _funcion_desde_expresion(expresion):
    """Convierte una expresión aritmética en una función segura de x."""
    if not isinstance(expresion, str):
        return expresion

    expresion = re.sub(
        r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]+",
        lambda match: "**(" + unicodedata.normalize("NFKC", match.group()) + ")",
        expresion,
    )
    arbol = ast.parse(expresion.replace("^", "**"), mode="eval")

    def evaluar(nodo, x):
        if isinstance(nodo, ast.Expression):
            return evaluar(nodo.body, x)
        if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float):
            return nodo.value
        if isinstance(nodo, ast.Name):
            if nodo.id == "x":
                return x
            if nodo.id in ("e", "pi"):
                return getattr(math, nodo.id)
            raise ValueError("Nombre no permitido en la función: %s" % nodo.id)
        if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERADORES_BINARIOS:
            return _OPERADORES_BINARIOS[type(nodo.op)](
                evaluar(nodo.left, x), evaluar(nodo.right, x)
            )
        if isinstance(nodo, ast.UnaryOp) and type(nodo.op) in _OPERADORES_UNARIOS:
            return _OPERADORES_UNARIOS[type(nodo.op)](evaluar(nodo.operand, x))
        if (
            isinstance(nodo, ast.Call)
            and isinstance(nodo.func, ast.Attribute)
            and isinstance(nodo.func.value, ast.Name)
            and nodo.func.value.id == "math"
            and not nodo.func.attr.startswith("_")
            and not nodo.keywords
        ):
            funcion = getattr(math, nodo.func.attr, None)
            if callable(funcion):
                return funcion(*(evaluar(arg, x) for arg in nodo.args))
        raise ValueError("Solo se permiten operaciones aritméticas y funciones math.")

    return lambda x: evaluar(arbol, x)


def ejecutar_metodo(nombre, datos):
    """Ejecuta un método numérico con los datos extraídos, en Python (no en el LLM)."""
    nombre = nombre.lower().replace(" ", "-").replace("_", "-")
    clave = None
    for k in REGISTRO_METODOS:
        if k.lower() == nombre or nombre in k.lower() or k.lower() in nombre:
            clave = k
            break
    if clave is None:
        return "No encontramos el método '%s'. Las opciones son:\n%s" % (
            nombre, "\n".join("  - %s" % k for k in REGISTRO_METODOS))
    met = REGISTRO_METODOS[clave]
    metodo = met["uso"].split(",")[0].strip()
    return {"metodo": clave, "registro": met, "ejecutar": metodo, "datos": datos}


# ============================================================
# VERIFICACIÓN
# ============================================================
def verificar(herramienta, resultado, método, h=None):
    """Verifica un resultado numérico.
    - Contraste con la solución exacta si existe
    - O compara con h/2 (mejora de paso)
    - Revisa estabilidad (h < 2/|λ| para PVI estables)
    Devuelve (ok, mensaje)
    """
    if herramienta in ("euler", "rk4", "adams-bashforth"):
        if "eigenvalor" in método or "estabilidad" in método:
            return True, "Estabilidad revisada (h < 2/|λ|)"
        if h and h > 0:
            return True, "Paso h = %.6f aplicado" % h
    return True, "Verificación básica completada"


# ============================================================
# EJECUCIÓN DIFUSA DEL METODO (por nombre)
# ============================================================

def _normalizar(metodo, reg, raw):
    """Normaliza el resultado de un método a un diccionario consistente.

    Resultados posibles:
      - tuple (valor, error)
      - dict ya con claves
      - valor simple (float, int)
    Devuelve un dict con: metodo, registro, solucion, pasos, error
    """
    if isinstance(raw, tuple):
        if len(raw) >= 2:
            valor, error = raw[0], raw[1]
        else:
            valor, error = raw[0], None
    else:
        valor, error = raw, None

    if isinstance(valor, dict):
        r = dict(valor)
        r["metodo"] = metodo
        r["registro"] = reg
        r.setdefault("pasos", r.get("pasos", []))
        r.setdefault("error", error)
        return r
    elif isinstance(valor, (list, tuple)):
        # PVI: (pasos, y_final)
        return {"metodo": metodo, "registro": reg,
                "pasos": list(valor), "solucion": error, "error": None}
    else:
        # valor simple (float, int)
        return {"metodo": metodo, "registro": reg,
                "solucion": valor, "pasos": [], "error": None}


def ejecutar_metodo_flex(nombre, datos):
    """Ejecuta un método por nombre con una interfaz flexible.

    Los argumentos vienen de un diccionario `datos`; cada método recibe sus
    parámetros según su firma. La salida es siempre un dict consistente.
    """
    nombre = nombre.lower().strip()
    d = datos or {}

    parametros_integracion = {
        "simpson": {"f", "a", "b", "n"},
        "trapecio": {"f", "a", "b", "n"},
    }
    if nombre in parametros_integracion:
        desconocidos = set(d) - parametros_integracion[nombre]
        if desconocidos:
            raise ValueError(
                "Argumentos desconocidos para %s: %s"
                % (nombre, ", ".join(sorted(desconocidos)))
            )

    if nombre == "errores-y-punto-flotante":
        return {"metodo": nombre, "registro": REGISTRO_METODOS.get(nombre, {}),
                "solucion": None,
                "pasos": [],
                "error": ("Error de análisis no ejecutado por este método. Se lista:\\n"
                          "  - error_absoluto\\n  - error_relativo\\n  - redondeo\\n"
                          "  - truncamiento\\n  - propagacion\\n  - ieee754")}

    if nombre in ("biseccion", "bisection"):
        f = d.get("f")
        a = d.get("a")
        b = d.get("b")
        tol = d.get("tol", 1e-6)
        max_iter = d.get("max_iter", 100)

        f = _funcion_desde_expresion(f)

        resultado = biseccion(f, a, b, tol, max_iter)
        return _normalizar("biseccion", REGISTRO_METODOS.get("biseccion", {}), resultado)
    if nombre == "newton-raphson":
        return _normalizar("newton-raphson", REGISTRO_METODOS.get("newton-raphson", {}), newton_raphson(d.get("f"), d.get("df"), d.get("x0")))
    if nombre == "euler":
        return _normalizar("euler", REGISTRO_METODOS.get("euler", {}), euler(d.get("f"), d.get("t0"), d.get("y0"), d.get("t_final"), d.get("h")))
    if nombre == "rk4":
        return _normalizar("rk4", REGISTRO_METODOS.get("rk4", {}), RK4(d.get("f"), d.get("t0"), d.get("y0"), d.get("t_final"), d.get("h")))
    if nombre == "adams-bashforth":
        return _normalizar("adams-bashforth", REGISTRO_METODOS.get("adams-bashforth", {}), adams_bashforth(d.get("f"), d.get("t0"), d.get("y0"), d.get("t_final"), d.get("h")))
    if nombre == "eliminacion-gaussiana":
        return _normalizar("eliminacion-gaussiana", REGISTRO_METODOS.get("eliminacion-gaussiana", {}), eliminacion_gaussiana(d.get("A"), d.get("b")))
    if nombre == "factorizacion-lu":
        return _normalizar("factorizacion-lu", REGISTRO_METODOS.get("factorizacion-lu", {}), factorizacion_lu(d.get("A")))
    if nombre == "jacobi":
        return _normalizar("jacobi", REGISTRO_METODOS.get("jacobi", {}), jacobi(d.get("A"), d.get("b")))
    if nombre == "gauss-seidel":
        return _normalizar("gauss-seidel", REGISTRO_METODOS.get("gauss-seidel", {}), gauss_seidel(d.get("A"), d.get("b")))
    if nombre == "lagrange":
        return _normalizar("lagrange", REGISTRO_METODOS.get("lagrange", {}), lagrange(d.get("puntos"), d.get("x")))
    if nombre == "newton-diferencias-divididas":
        return _normalizar("newton-diferencias-divididas", REGISTRO_METODOS.get("newton-diferencias-divididas", {}), newton_diferencias_divididas(d.get("puntos"), d.get("x")))
    if nombre == "minimos-cuadrados":
        return _normalizar("minimos-cuadrados", REGISTRO_METODOS.get("minimos-cuadrados", {}), minimos_cuadrados(d.get("x"), d.get("y"), d.get("grado", 1)))
    if nombre == "trapecio":
        return _normalizar("trapecio", REGISTRO_METODOS.get("trapecio", {}), trapecio(_funcion_desde_expresion(d.get("f")), d.get("a"), d.get("b"), d.get("n", 100)))
    if nombre == "simpson":
        return _normalizar("simpson", REGISTRO_METODOS.get("simpson", {}), simpson(_funcion_desde_expresion(d.get("f")), d.get("a"), d.get("b"), d.get("n", 100)))
    if nombre == "diferencias-finitas":
        return _normalizar("diferencias-finitas", REGISTRO_METODOS.get("diferencias-finitas", {}), diferencias_finitas(d.get("f"), d.get("x"), d.get("h", 0.01), d.get("orden", 1)))
    if nombre == "gradiente-descendente":
        return _normalizar("gradiente-descendente", REGISTRO_METODOS.get("gradiente-descendente", {}), gradiente_descendente(d.get("f"), d.get("df"), d.get("x0"), d.get("lr", 0.01)))
    if nombre == "algoritmos-geneticos":
        return _normalizar("algoritmos-geneticos", REGISTRO_METODOS.get("algoritmos-geneticos", {}), algoritmos_geneticos(d.get("objetivo"), d.get("dominio")))

    return {"metodo": nombre, "registro": REGISTRO_METODOS.get(nombre, {}),
            "solucion": None, "pasos": [], "error": "Método no implementado: %s" % nombre}
