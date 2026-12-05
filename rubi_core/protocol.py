"""Parsers for structured plans and the legacy text-tool protocol."""

import ast
import json
import re

TOOL_RE = re.compile(r"\[(?:usa|crea)\s+(\w+)\s*(?:\((.*?)\))?\]", re.I | re.S)


def extraer_json(texto):
    """Extract the first JSON object from a model response."""
    texto = str(texto).strip()
    bloque = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", texto, re.I | re.S)
    candidatos = [bloque.group(1)] if bloque else []
    inicio = texto.find("{")
    if inicio >= 0:
        candidatos.append(texto[inicio:])
    for candidato in candidatos:
        try:
            valor, _ = json.JSONDecoder().raw_decode(candidato.strip())
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(valor, dict):
            return valor
    return None


def parse_tool_args(args_str):
    """Parse keyword arguments while respecting nested containers and strings."""
    args = {}
    current = []
    depth = 0
    quote = None
    escaped = False

    def guardar(segmento):
        if "=" not in segmento:
            return
        key, value = segmento.split("=", 1)
        key = key.strip()
        if not key:
            return
        try:
            args[key] = ast.literal_eval(value.strip())
        except (SyntaxError, ValueError):
            args[key] = value.strip().strip("\"'")

    for char in args_str:
        if quote:
            current.append(char)
            if char == quote and not escaped:
                quote = None
            escaped = char == "\\" and not escaped
            if char != "\\":
                escaped = False
            continue
        if char in ("'", '"'):
            quote = char
        elif char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
        if char == "," and depth == 0:
            guardar("".join(current).strip())
            current = []
        else:
            current.append(char)
    guardar("".join(current).strip())
    return args
