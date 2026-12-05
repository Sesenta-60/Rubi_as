"""Problem classification and input extraction."""

import re


_NUMERO = r"(?:\d+(?:\.\d*)?|\.\d+)"
_TERMINO_LINEAL = re.compile(
    r"([+-]?)(?:(%s)?([a-z])|(%s))" % (_NUMERO, _NUMERO)
)


def _parsear_lado_lineal(expresion):
    expresion = re.sub(r"\s+", "", expresion).replace("*", "")
    coeficientes = {}
    constante = 0.0
    posicion = 0
    primer_termino = True

    while posicion < len(expresion):
        coincidencia = _TERMINO_LINEAL.match(expresion, posicion)
        if coincidencia is None:
            return None
        signo, coeficiente_variable, variable, valor_constante = coincidencia.groups()
        if not primer_termino and signo not in ("+", "-"):
            return None

        factor = -1.0 if signo == "-" else 1.0
        if variable:
            valor = float(coeficiente_variable) if coeficiente_variable else 1.0
            coeficientes[variable] = coeficientes.get(variable, 0.0) + factor * valor
        elif valor_constante:
            constante += factor * float(valor_constante)
        else:
            return None

        posicion = coincidencia.end()
        primer_termino = False

    return coeficientes, constante


def _extraer_ecuaciones_lineales(texto):
    ecuaciones = [
        parte.strip()
        for parte in re.split(r"[,;\n]", texto)
        if parte.strip()
    ]
    if len(ecuaciones) < 2:
        return {}

    filas = []
    terminos_independientes = []
    variables = []
    for ecuacion in ecuaciones:
        if ecuacion.count("=") != 1:
            return {}
        lado_izquierdo, lado_derecho = ecuacion.split("=", 1)
        izquierda = _parsear_lado_lineal(lado_izquierdo)
        derecha = _parsear_lado_lineal(lado_derecho)
        if izquierda is None or derecha is None:
            return {}

        coef_izquierda, constante_izquierda = izquierda
        coef_derecha, constante_derecha = derecha
        for variable in (*coef_izquierda, *coef_derecha):
            if variable not in variables:
                variables.append(variable)

        coeficientes = dict(coef_izquierda)
        for variable, coeficiente in coef_derecha.items():
            coeficientes[variable] = coeficientes.get(variable, 0.0) - coeficiente
        filas.append(coeficientes)
        terminos_independientes.append(constante_derecha - constante_izquierda)

    if not variables or len(filas) != len(variables):
        return {}

    return {
        "A": [[fila.get(variable, 0.0) for variable in variables] for fila in filas],
        "b": terminos_independientes,
        "variables": variables,
    }


def clasificar(problema):
    """Clasifica un problema de matemáticas numéricas.
    Devuelve (clase, datos_extraidos) donde datos_extraidos es un dict.
    """
    t = str(problema).lower()

    # Extraer tokens clave
    tokens = re.findall(r'[a-z0-9λ]+', t)

    # PVI: ecuaciones diferenciales
    if any(k in t for k in ("valor inicial", "ecuación diferencial", "pvi", "y'", "derivada de y",
                             "dy/dx", "euler", "runge", "rk4", "adams", "metodo de euler")):
        if "y'" in t or "dy/dx" in t or "ecuación diferencial" in t or "valor inicial" in t:
            return "pvi", extraer_pvi(t)

    # Integrales
    if any(k in t for k in ("integrar", "∫", "integral", "trapecio", "simpson", "diferencias-finitas")):
        return "integral", extraer_integral(t)

    if t.count("=") >= 2:
        datos_sistema = _extraer_ecuaciones_lineales(t)
        if datos_sistema:
            return "sistema_lineal", datos_sistema

    # Sistemas lineales
    if any(k in t for k in ("sistema de ecuaciones", "sistema lineal", "ax=b", "matrices", "jacobi",
                             "gauss-seidel", "eliminación gaussiana", "factorización lu", "pivoteo")):
        return "sistema_lineal", extraer_sistema(t)

    # Raíces
    if any(k in t for k in ("raíz", "raiz", "cero", "biseccion", "newton-raphson", "newton raphson",
                             "encontrar x tal que")):
        return "raices", extraer_raices(t)

    # Interpolación
    if any(k in t for k in ("interpolación", "interpolacion", "lagrange", "newton diferencias",
                             "diferencias divididas", "diferencias-divididas", "puntos", "ajuste")):
        return "interpolacion", extraer_interpolacion(t)

    # Optimización
    if any(k in t for k in ("optimizar", "mínimo", "máximo", "mínimo", "gradiente", "descenso",
                             "genéticos", "geneticos", "algoritmo genético")):
        return "optimizacion", extraer_optimizacion(t)

    # Errores
    if any(k in t for k in ("error absoluto", "error relativo", "redondeo", "truncamiento",
                             "propagación de errores", "ieee 754", "propagación de errores")):
        return "errores", extraer_errores(t)

    return None, {}


def extraer_pvi(t):
    """Extrae datos de un problema PVI."""
    datos = {}
    # y' = f(t,y)
    m = re.search(r"y'?\s*=\s*([^,\n]+)", t)
    if m:
        datos["f"] = m.group(1).strip()
    # condición inicial
    m = re.search(r"y\s*\(\s*([^)]+)\s*\)\s*=\s*([^,\n]+)", t)
    if m:
        datos["y0"] = m.group(2).strip()
        datos["t0"] = m.group(1).strip()
    # intervalo o paso
    m = re.search(r"h\s*=\s*([^,\n]+)", t)
    if m:
        datos["h"] = m.group(1).strip()
    m = re.search(r"t\s*=\s*([^,\n]+)", t)
    if m:
        datos["t_final"] = m.group(1).strip()
    return datos


def extraer_integral(t):
    """Extrae datos de un problema de integral."""
    datos = {}
    numero = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
    m = re.search(
        r"f\s*\(\s*x\s*\)\s*=\s*(.+?)(?=\s+(?:desde|de)\s+"
        + numero
        + r"\b|[,;\n]|$)",
        t,
    )
    if m:
        datos["f"] = m.group(1).strip().replace("^", "**")

    m = re.search(
        r"\bintegral\s+de\s+(.+?)\s+(?:desde|de)\s+("
        + numero
        + r")\s+(?:hasta|a|to)\s+("
        + numero
        + r")\b",
        t,
    )
    if m:
        datos.setdefault("f", m.group(1).strip().replace("^", "**"))
        datos["a"] = float(m.group(2))
        datos["b"] = float(m.group(3))
    else:
        m = re.search(
            r"\b(?:desde|de)\s+("
            + numero
            + r")\s+(?:hasta|a|to)\s+("
            + numero
            + r")\b",
            t,
        )
        if m:
            datos["a"] = float(m.group(1))
            datos["b"] = float(m.group(2))

    m = re.search(r"\bn\s*=\s*(\d+)\b", t)
    if not m:
        m = re.search(r"\b(\d+)\s+subintervalos?\b", t)
    if m:
        datos["n"] = int(m.group(1))

    m = re.search(r"h\s*=\s*([0-9.-]+)", t)
    if m:
        datos["h"] = m.group(1)
    return datos


def extraer_sistema(t):
    """Extrae datos de un sistema lineal."""
    datos_ecuaciones = _extraer_ecuaciones_lineales(t)
    if datos_ecuaciones:
        return datos_ecuaciones

    datos = {}
    m = re.search(r"matriz\s+A\s*=\s*([^,\n]+)", t)
    if m:
        datos["A"] = m.group(1)
    m = re.search(r"b\s*=\s*([^,\n]+)", t)
    if m:
        datos["b"] = m.group(1)
    # puntos
    m = re.search(r"puntos?\s*=\s*\[([^\]]*)\]", t)
    if m:
        datos["puntos"] = m.group(1)
    return datos


def extraer_raices(t):
    """Extrae datos de un problema de raíces."""
    datos = {}
    # f(x) = ...
    m = re.search(r"f\s*\(\s*x\s*\)\s*=\s*([^,\n]+)", t)
    if m:
        datos["f"] = m.group(1).strip()
    # f = ...
    m = re.search(r"f\s*=\s*([^,\n]+)", t)
    if m:
        datos["f"] = m.group(1).strip()
    # x0
    m = re.search(r"x\s*0\s*=\s*([^,\n]+)", t)
    if m:
        datos["x0"] = m.group(1).strip()
    # intervalo: [-3,0] o (a,b) etc.
    m = re.search(r"\[\s*([^,\s]+)\s*,\s*([^,\s]+)\s*\]", t)
    if m:
        try:
            datos["a"] = float(m.group(1))
        except ValueError:
            pass
        try:
            datos["b"] = float(m.group(2))
        except ValueError:
            pass
    # alternativa: a = x, b = y (si no se pudo extraer por corchetes)
    if "a" not in datos:
        m = re.search(r"a\s*=\s*([^,\n]+)", t)
        if m:
            datos["a"] = m.group(1).strip()
    if "b" not in datos:
        m = re.search(r"b\s*=\s*([^,\n]+)", t)
        if m:
            datos["b"] = m.group(1).strip()
    # f(x) = 0 -> extraer expresion a partir de x y = 0
    m = re.search(r"x[^\n]*?=\s*0", t)
    if m:
        expr = m.group(0).split("=")[0].strip()
        expr = expr.replace("^", "**")
        datos["f"] = expr
    return datos


def extraer_interpolacion(t):
    """Extrae datos de un problema de interpolación."""
    datos = {}
    m = re.search(r"puntos?\s*=\s*\[([^\]]*)\]", t)
    if m:
        datos["puntos"] = m.group(1)
    m = re.search(r"x\s*=\s*([^,\n]+)", t)
    if m:
        datos["x"] = m.group(1)
    return datos


def extraer_optimizacion(t):
    """Extrae datos de un problema de optimización."""
    datos = {}
    m = re.search(r"función\s+([a-z0-9_+\-*/\\s^()]+)", t)
    if m:
        datos["f"] = m.group(1)
    m = re.search(r"gradiente\s*=\s*([^,\n]+)", t)
    if m:
        datos["df"] = m.group(1)
    m = re.search(r"x0\s*=\s*([^,\n]+)", t)
    if m:
        datos["x0"] = m.group(1)
    m = re.search(r"lr\s*=\s*([^,\n]+)", t)
    if m:
        datos["lr"] = m.group(1)
    return datos


def extraer_errores(t):
    """Extrae datos de un problema de errores."""
    datos = {}
    m = re.search(r"valor\s*(exacto|aprox)\s*=\s*([^,\n]+)", t)
    if m:
        datos[m.group(1)] = m.group(2)
    m = re.search(r"redondeo\s*=\s*([^,\n]+)", t)
    if m:
        datos["valor"] = m.group(1)
    return datos


# ============================================================
# EJECUCIÓN EN PYTHON
# ============================================================
