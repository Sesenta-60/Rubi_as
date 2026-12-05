"""Registro de herramientas generales para Rubi.

Principio: pocas herramientas, cada una resuelve una FAMILIA de problemas
mediante un argumento 'accion'. No hay una herramienta por síntoma.
"""

import ast
import difflib
import importlib.util
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
MEMORIA = BASE / "memoria.txt"
USER_TOOLS = BASE / "herramientas_usuario"
PELIGROSO = re.compile(
    r"\b(rm\s+-rf|del\s+/[fs]|format\s|diskpart|shutdown|taskkill|"
    r"reg\s+delete|curl[^\n]*\|\s*(sh|bash)|iwr[^\n]*\|\s*iex)\b",
    re.I,
)
CONFIRMAR = None  # callback opcional: fn(comando) -> bool


def _ruta(ruta):
    try:
        p = Path(ruta).expanduser()
        if not p.is_absolute():
            p = BASE / p
        p = p.resolve()
        if p == BASE or BASE in p.parents:
            return p
    except Exception:
        pass
    return None


# ---------- familia ARCHIVO: leer / escribir / listar ----------

def archivo(accion="leer", ruta=".", contenido=""):
    a = str(accion).lower()
    if a in ("listar", "lista", "ls", "ver", "ver_carpeta"):
        p = _ruta(ruta)
        if p is None or not p.is_dir():
            return "Error: carpeta no válida: %s" % ruta
        try:
            items = []
            for x in sorted(p.iterdir()):
                if x.name != "__pycache__":
                    items.append("%s (%s)" % (x.name, "carpeta" if x.is_dir() else "%d B" % x.stat().st_size))
            return "Ruta absoluta: %s\nContenido de %s: %s" % (p, p.name, ", ".join(items))
        except Exception as e:
            return "Error al listar: %s" % e
    if a in ("leer", "lee", "cat", "abrir", "ver_archivo"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: archivo fuera de la carpeta o no existe: %s" % ruta
        try:
            texto = p.read_text(encoding="utf-8", errors="replace")
            return "Contenido de %s:\n%s%s" % (p.name, texto[:6000],
                                               "\n...(recortado)" if len(texto) > 6000 else "")
        except Exception as e:
            return "Error al leer: %s" % e
    if a in ("escribir", "escribe", "crear", "crea", "guardar_archivo"):
        p = _ruta(ruta)
        if p is None:
            return "Error: solo puedo escribir dentro de %s" % BASE
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(str(contenido), encoding="utf-8")
            return "Archivo escrito: %s (%d caracteres)" % (p.name, len(str(contenido)))
        except Exception as e:
            return "Error al escribir: %s" % e
    return "Error: acción de archivo desconocida. Usa leer | escribir | listar."

# ---------- familia RUTAS: buscar cualquier ruta absoluta ----------

def rutas(nombre="", limite=8):
    """Busca un archivo/carpeta por nombre. Sin nombre o nombre genérico -> BASE."""
    nombre = str(nombre).strip().strip('"\'')
    genericas = ("direccion", "dirección", "ruta", "ubicacion", "ubicación",
                 "carpeta", "directorio")
    if not nombre:
        return "Ruta absoluta: %s" % BASE
    n = nombre.lower()
    if "." in n and n.rsplit(".", 1)[0] in genericas:
        n = n.rsplit(".", 1)[0]
    if n in genericas:
        return "Ruta absoluta: %s" % BASE
    directo = Path(nombre)
    if directo.is_absolute() and directo.exists():
        return "Ruta absoluta: %s" % directo.resolve()
    raices = [BASE, Path("D:/proyectos hermes")]
    encontrados, todo = [], []
    for raiz in raices:
        if not raiz.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(raiz):
            dirnames[:] = [d for d in dirnames
                           if d not in ("__pycache__", ".git", "node_modules", ".venv", "venv")]
            if len(Path(dirpath).relative_to(raiz).parts) >= 4:
                dirnames[:] = []
            for x in filenames + dirnames:
                todo.append((x.lower(), str((Path(dirpath) / x).resolve())))
                if x.lower() == n or n in x.lower():
                    encontrados.append(str((Path(dirpath) / x).resolve()))
                    if len(encontrados) >= limite:
                        break
            if len(encontrados) >= limite:
                break
        if len(encontrados) >= limite:
            break
    if not encontrados:
        cercanos = difflib.get_close_matches(n, [name for name, _ in todo], n=3, cutoff=0.75)
        if cercanos:
            paths = [path for name, path in todo if name in cercanos][:limite]
            return ("No encontré exactamente '%s'. Quizás quisiste decir: %s\nRuta absoluta: %s"
                    % (nombre, ", ".join(cercanos), paths[0]))
        return "No encontré '%s' en las carpetas que puedo revisar." % nombre
    if len(encontrados) == 1:
        return "Ruta absoluta: " + encontrados[0]
    return "Ruta absoluta: " + encontrados[0] + "\nCoincidencias: " + ", ".join(encontrados[:limite])

# ---------- familia MEMORIA: guardar / leer / borrar ----------

def memoria(accion="leer", dato=""):
    a = str(accion).lower()
    if a in ("guardar", "guarda", "anotar", "recordar", "add", "set"):
        MEMORIA.parent.mkdir(parents=True, exist_ok=True)
        sello = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with MEMORIA.open("a", encoding="utf-8") as f:
            f.write("%s | %s\n" % (sello, str(dato).strip()))
        return "Anotado en la libreta: %s" % str(dato).strip()
    if a in ("leer", "lee", "ver", "get", "consultar"):
        if not MEMORIA.exists():
            return "(La libreta está vacía.)"
        return MEMORIA.read_text(encoding="utf-8").strip()[-4000:] or "(vacía)"
    if a in ("borrar", "borra", "limpiar", "clear", "vaciar"):
        MEMORIA.write_text("", encoding="utf-8")
        return "Libreta borrada."
    return "Error: acción de memoria desconocida. Usa guardar | leer | borrar."

def leer_pdf(accion="leer", ruta="", paginas=None):
    """Extrae texto de un archivo PDF. accion=leer|listar|resumen, ruta=..., paginas=...(opcional)."""
    import pypdf
    a = str(accion).lower()
    if a in ("leer", "lee", "contenido"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: PDF no válido: %s" % ruta
        try:
            lector = pypdf.PdfReader(str(p))
            total = len(lector.pages)
            if paginas:
                try:
                    paginas = int(paginas)
                except:
                    pass
                paginas = max(1, min(paginas, total))
                texto = ""
                for i in range(min(paginas, total)):
                    texto += lector.pages[i].extract_text() or ""
            else:
                texto = "\n".join(lector.pages[i].extract_text() or "" for i in range(total))
            return "PDF: %d paginas, %d bytes leidos\n%s" % (total, len(texto), texto[:4000])
        except Exception as e:
            return "Error al leer PDF: %s" % e
    if a in ("resumen", "resumir"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: PDF no válido: %s" % ruta
        try:
            lector = pypdf.PdfReader(str(p))
            total = len(lector.pages)
            texto = "\n".join(lector.pages[i].extract_text() or "" for i in range(min(3, total)))
            return "Resumen parcial (3 primeras paginas de %d): %s..." % (total, texto[:800])
        except Exception as e:
            return "Error al resumir PDF: %s" % e
    if a in ("listar", "lista", "paginas"):
        p = _ruta(ruta)
        if p is None or not p.is_file():
            return "Error: PDF no válido: %s" % ruta
        try:
            lector = pypdf.PdfReader(str(p))
            return "PDF: %d paginas" % len(lector.pages)
        except Exception as e:
            return "Error: %s" % e
    return "Error: accion de PDF desconocida. Usa leer | resumen | listar."

# ---------- herramientas independientes ----------

def hora():
    return datetime.now().strftime("Hoy es %A %d de %B de %Y, %H:%M:%S.")

def calcular(expresion):
    try:
        nodo = ast.parse(str(expresion), mode="eval")
        permitidos = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Num,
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
        return "Terminal (código %d):\n%s" % (r.returncode, salida[:5000] or "(sin salida)")
    except subprocess.TimeoutExpired:
        return "Error: el comando tardó más de %ds y se canceló." % timeout
    except Exception as e:
        return "Error al ejecutar: %s" % e

def abrir(objetivo):
    import os
    if not os.path.exists(objetivo):
        return "Error: la ruta no existe: %s" % objetivo
    if os.path.isdir(objetivo):
        os.startfile(objetivo)
        return "Carpeta abierta: %s" % objetivo
    else:
        os.startfile(objetivo)
        return "Aplicación/directorio abierto: %s" % objetivo

def buscar_web(consulta, limite=5, profundidad=1):
    import html as htmplib
    import urllib.request, urllib.parse, base64, re
    q = urllib.parse.quote(str(consulta))

    def limpio(s):
        return re.sub(r"\\s+", " ", htmplib.unescape(re.sub(r"<[^>]+>", "", s))).strip()

    def contenido_pagina(url, maximo=3000):
        hdr = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=25) as resp:
                html = resp.read().decode("utf-8", "replace")
        except Exception:
            return None
        # Quitar scripts, estilos, CSS imports, navegación, footer, etc.
        html = re.sub(r"<script[\s\S]*?</script>", " ", html, flags=re.I)
        html = re.sub(r"<style[\s\S]*?</style>", " ", html, flags=re.I)
        html = re.sub(r"<link[^>]*>", " ", html, flags=re.I)
        html = re.sub(r"<nav[\s\S]*?</nav>", " ", html, flags=re.I)
        html = re.sub(r"<footer[\s\S]*?</footer>", " ", html, flags=re.I)
        html = re.sub(r"<aside[\s\S]*?</aside>", " ", html, flags=re.I)
        html = re.sub(r"<header[\s\S]*?</header>", " ", html, flags=re.I)
        # Quitar estilos inline
        html = re.sub(r"<[^>]+\s+style=[\"']?[^>]*[\"']?", " ", html, flags=re.I)
        # Quitar anuncios
        html = re.sub(r"<div[^>]*class=[\x27\x22][^\x27\x22]*(?:ad|banner|related)[^\x27\x22]*[\x27\x22][^>]*>", " ", html, flags=re.I)
        # Elegir zona principal: <main> o <article>
        zona = None
        m = re.search(r"<main[\s\S]*?</main>", html, flags=re.S)
        if m:
            zona = m.group(0)
        else:
            m = re.search(r"<article[\s\S]*?</article>", html, flags=re.S)
            if m:
                zona = m.group(0)
        if zona:
            html = zona
        else:
            # Si no hay main/article, quedarnos con el <div> que más texto real tenga
            divs = re.findall(r"<div[^>]*>(.*?)</div>", html, flags=re.S)
            if divs:
                mejor = max(divs, key=len)
                html = "<div>" + mejor + "</div>"
        # Quitar etiquetas de diseño restantes
        html = re.sub(r"<(script|style|nav|footer|aside|header|svg|canvas|noscript)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
        # Remover etiquetas vacías
        html = re.sub(r"<br\s*/?>", "\n", html, flags=re.I)
        html = re.sub(r"</(p|div|li|h[1-6]|blockquote)>", "\n", html, flags=re.I)
        html = re.sub(r"<[^>]+>", " ", html)
        texto = htmplib.unescape(html)
        texto = re.sub(r"\s+", " ", texto)
        texto = re.sub(r" {2,}", " ", texto)
        texto = texto.strip()
        return texto[:maximo] if texto else None

    def extraer_url(card):
        import base64
        # Prioridad 1: URL real del parámetro u=a1 (base64, sin &ntb)
        m = re.search(r'href="https://www.bing.com/ck/a\?[^"]*u=a1([a-zA-Z0-9+/=]+)', card)
        if m:
            try:
                u = urllib.parse.unquote(base64.urlsafe_b64decode(m.group(1) + '==').decode('utf-8', 'replace'))
                if u:
                    return u.rstrip('/')
            except Exception:
                pass
        # Prioridad 2: cite del resultado
        url = re.findall(r'<cite>([^<]+)</cite>', card)
        if url:
            u = url[0].strip()
            if '://' not in u:
                u = 'https://' + u
            return u.split('›')[0].strip()
        # Prioridad 3: aria-label (solo dominio)
        url = re.findall(r'aria-label="([^"]+)"', card)
        if url:
            return 'https://' + url[0].strip()
        return ''

    res = []
    try:
        req = urllib.request.Request(
            "https://www.bing.com/search?q=" + q,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            html = resp.read().decode("utf-8", "replace")
        cards = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', html, re.S)
        for c in cards[:limite]:
            tit = re.findall(r'<h2><a[^>]*>(.*?)</a></h2>', c, re.S)
            if not tit:
                continue
            t = limpio(tit[0])
            url = extraer_url(c)
            desc = re.findall(r'<p class="b_lineclamp[^"]*"[^>]*>(.*?)</p>', c, re.S)
            desc = limpio(desc[0])[:300] if desc else ''
            partes = ['[enlace] ' + url, t]
            if desc:
                partes.append('    ' + desc)
            if profundidad > 0:
                cont = contenido_pagina(url, maximo=2500)
                if cont:
                    partes.append('[contenido]')
                    partes.append(cont)
            res.append('\n'.join(partes))
    except Exception:
        pass

    # If the query mentions Marvel, keep only the results that also mention Marvel
    if "marvel" in consulta.lower():
        res = [r for r in res if "marvel" in r.lower()]

    if res:
        salida = ["Resultados reales para '%s':" % consulta]
        salida.extend(res)
        return "\n".join(salida)

    try:
        req = urllib.request.Request(
            "https://lite.duckduckgo.com/lite/?q=" + q,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            html = resp.read().decode("utf-8", "replace")
        titulos = re.findall(r"class=['\"]result-link['\"][^>]*>(.*?)</a>", html, re.S)
        snippets = re.findall(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", html, re.S)
        urls = re.findall(r'uddg=([^"&]+)', html)
        if titulos:
            salida = ["Resultados reales para '%s':" % consulta]
            for i, t in enumerate(titulos[:limite]):
                u = urllib.parse.unquote(urls[i]) if i < len(urls) else ''
                salida.append("%d. %s" % (i + 1, limpio(t)))
                if u:
                    salida.append("    [enlace] " + u)
                if i < len(snippets):
                    salida.append("    " + limpio(snippets[i])[:300])
            return "\n".join(salida)
    except Exception:
        pass

    return "FALLO: no obtuve resultados de internet para '%s'." % consulta


def crear_herramienta(nombre, descripcion, codigo):
    nombre = re.sub(r"\W", "_", str(nombre)).strip("_").lower()
    if not nombre or not str(codigo).strip():
        return "Error: hacen falta nombre y código."
    USER_TOOLS.mkdir(parents=True, exist_ok=True)
    archivo_destino = USER_TOOLS / ("tool_" + nombre + ".py")
    cabecera = '# Herramienta creada por Rubi. Requiere /confirmar.\n# %s\n\n' % str(descripcion)[:150]
    archivo_destino.write_text(cabecera + str(codigo), encoding="utf-8")
    return "Propuesta guardada en %s. Escribe /confirmar para activarla." % archivo_destino.name

def cargar_herramientas_usuario():
    activadas = []
    if not USER_TOOLS.exists():
        return activadas
    for f in sorted(USER_TOOLS.glob("tool_*.py")):
        nombre = f.stem[5:]
        try:
            spec = importlib.util.spec_from_file_location("tool_" + nombre, f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fn = getattr(mod, nombre, None)
            if callable(fn):
                activadas.append((nombre, fn))
        except Exception as e:
            activadas.append((nombre, lambda *a, _e=e, **k: "Error al cargar herramienta: %s" % _e))
    return activadas

def buscar_ejecutable(nombre):
    """Busca ejecutable o carpeta por nombre. Más inteligente:
    1. Si encuentra una carpeta con el nombre, busca ejecutables dentro.
    2. Prefiere el ejecutable que coincide con el nombre del juego (ej: SNAP.exe).
    3. Devuelve la ruta del ejecutable.
    """
    nombre_lower = str(nombre).lower().strip()
    archivos = []
    directorios = [
        Path("C:/Users/Jonyt"),
        Path("D:/"),
    ]
    for raiz in directorios:
        if not raiz.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(raiz):
            dirnames[:] = [d for d in dirnames if d not in ("Windows", "System32", "System32\\w64", "__pycache__")]
            rel = Path(dirpath).relative_to(raiz)
            if len(rel.parts) >= 5:
                dirnames[:] = []
            # 1. Buscar carpetas cuyo nombre contenga el juego
            for d in dirnames:
                if nombre_lower in d.lower():
                    carpeta = str((Path(dirpath) / d).resolve())
                    archivos.append(carpeta)
                    # Buscar ejecutable dentro de la carpeta
                    for x in os.listdir(carpeta):
                        if x.lower().endswith((".exe", ".lnk")):
                            # Excluir archivos de sistema
                            if x.lower() in ("crashpad_handler.exe", "unitycrashhandler64.exe", "sentry.dll"):
                                continue
                            ejecutable = str((Path(carpeta) / x).resolve())
                            archivos.append(ejecutable)
                            break
            # 2. Buscar ejecutables con nombre similar
            for x in filenames:
                if x.lower().endswith((".exe", ".lnk")) and nombre_lower in x.lower():
                    archivos.append(str((Path(dirpath) / x).resolve()))
    archivos = list(dict.fromkeys(archivos))
    if not archivos:
        return "No encontré '%s' en las carpetas que puedo revisar." % nombre
    # Preferir el ejecutable que coincide con el nombre del juego
    for p in archivos:
        p_lower = p.lower()
        if p_lower.endswith((".exe", ".lnk")):
            nombre_archivo = p_lower.split("\\")[-1]
            if nombre_lower in nombre_archivo:
                return "Ruta encontrada: %s" % p
    # Si no hay coincidencia exacta, devolver el primero que sea un ejecutable
    for p in archivos:
        if p.lower().endswith((".exe", ".lnk")):
            return "Ruta encontrada: %s" % p
    return "\n".join(["Ruta encontrada: %s" % p for p in archivos[:5]])

# ============================================================
# MÉTODOS NUMÉRICOS (según manual de ordenes.txt)
# Clasificación: PVI, raíces, integral, sistema lineal,
#                interpolación, optimización.
# ============================================================

def metodos(nombre=None, datos=None, contexto=None):
    """Herramienta de métodos numéricos."""
    import metodos as M

    # Si no se especifica método, listar el registro completo
    if nombre is None:
        output = []
        for clave, reg in M.REGISTRO_METODOS.items():
            output.append("=== " + clave + " ===")
            output.append("  Clase: " + reg["clase"])
            output.append("  Firma: " + reg["firma"])
            output.append("  Cuándo aplica: " + reg["cuándo_aplica"])
            output.append("  Condiciones: " + reg["condiciones"])
            output.append("  Modos de fallo: " + reg["modos_fallo"])
            output.append("  Uso: " + reg["uso"])
        return chr(10).join(output)

    # Si no se pasaron datos de entrada, tratar de extraer de contexto
    if not datos or not any(k in datos for k in ("f", "a", "b")):
        if contexto:
            print("DEBUG contexto:", contexto)
            clas, datos_ext = M.clasificar(contexto)
            print("DEBUG clas:", clas)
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

    # Ejecutar método
    resultado = M.ejecutar_metodo_flex(nombre, datos if datos else {})

    # Si es un mensaje de error (string)
    if isinstance(resultado, str):
        return resultado

    # Resultado estructurado
    metodo = resultado.get("metodo", nombre)
    reg = M.REGISTRO_METODOS.get(metodo, {})
    output = [
        "MÉTODO: " + metodo,
        "Clase: " + reg.get("clase", ""),
        "Firma: " + reg.get("firma", ""),
        "Cuándo aplica: " + reg.get("cuándo_aplica", ""),
        "Condiciones: " + reg.get("condiciones", ""),
        "Modos de fallo: " + reg.get("modos_fallo", ""),
        "Datos ingresados: " + str(datos),
        "",
    ]

    # Tabla de pasos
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


def registrar_metodos_usuario():
    """Carga herramientas de la carpeta herramientas_usuario/ como métodos personalizados."""
    import importlib.util
    USER_TOOLS = BASE / "herramientas_usuario"
    if not USER_TOOLS.exists():
        return []
    activadas = []
    for f in sorted(USER_TOOLS.glob("tool_*.py")):
        nombre = f.stem[5:]
        try:
            spec = importlib.util.spec_from_file_location("tool_" + nombre, f)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            fn = getattr(mod, nombre, None)
            if callable(fn):
                activadas.append((nombre, fn))
        except Exception as e:
            activadas.append((nombre, lambda *a, _e=e, **k: "Error al cargar método: %s" % _e))
    return activadas


REGISTRO = {
    "archivo": (archivo, ["accion", "ruta", "contenido"], "leer | escribir | listar archivos"),
    "rutas": (rutas, ["nombre"], "encontrar ruta absoluta de archivo o carpeta"),
    "memoria": (memoria, ["accion", "dato"], "guardar | leer | borrar la libreta"),
    "hora": (hora, [], "fecha y hora actual"),
    "calcular": (calcular, ["expresion"], "operaciones aritméticas"),
    "terminal": (terminal, ["comando"], "ejecutar comandos"),
    "abrir": (abrir, ["objetivo"], "abrir aplicación o carpeta con el gestor de windows"),
    "buscar_web": (buscar_web, ["consulta"], "buscar en internet"),
    "crear_herramienta": (crear_herramienta, ["nombre", "descripcion", "codigo"], "proponer herramienta nueva"),
    "buscar_ejecutable": (buscar_ejecutable, ["nombre"], "buscar ejecutable por nombre"),
    "leer_pdf": (leer_pdf, ["accion", "ruta", "paginas"], "leer/resumar archivo PDF"),
    "metodos": (metodos, ["nombre", "datos", "contexto"], "registro y ejecución de métodos numéricos"),
}

# Alias: nombre viejo -> (herramienta general, argumentos fijos)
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
}


def resolver(nombre):
    v = ALIAS.get(str(nombre).lower(), str(nombre).lower())
    return v[0] if isinstance(v, tuple) else v


def ejecutar(nombre, args):
    objetivo = ALIAS.get(str(nombre).lower(), str(nombre).lower())
    fijos = {}
    if isinstance(objetivo, tuple):
        objetivo, fijos = objetivo
    if objetivo not in REGISTRO:
        return "Error: herramienta desconocida '%s'." % nombre
    fn, params, _ = REGISTRO[objetivo]
    if isinstance(args, dict):
        recibidos = dict(args)
    elif isinstance(args, (list, tuple)):
        libres = [p for p in params if p not in fijos]
        recibidos = {p: args[i] for i, p in enumerate(libres[:len(args)])}
    else:
        recibidos = {params[0]: args} if params and params[0] not in fijos else {}
    kwargs = dict(fijos)
    kwargs.update({k: v for k, v in recibidos.items() if k in params})
    try:
        return str(fn(**kwargs))
    except Exception as e:
        return "Error al ejecutar %s: %s: %s" % (objetivo, type(e).__name__, e)