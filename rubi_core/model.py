"""Ollama chat API client."""

import json
import urllib.request

MODELO = "rubi_agente"
URL = "http://127.0.0.1:11434/api/chat"
FORMATO_RESPUESTA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["chat", "task", "next"]},
        "reply": {"type": "string"},
        "objective": {"type": "string"},
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tool": {"type": "string"},
                    "args": {"type": "object"},
                    "why": {"type": "string"},
                },
                "required": ["tool", "args"],
                "additionalProperties": False,
            },
        },
        "tool": {"type": "string"},
        "args": {"type": "object"},
        "reason": {"type": "string"},
        "review_note": {"type": "string"},
    },
    "required": ["kind"],
    "additionalProperties": False,
}


def llamar(mensajes):
    cuerpo = json.dumps({
        "model": MODELO,
        "stream": False,
        "messages": mensajes,
        "format": FORMATO_RESPUESTA,
        "options": {"num_ctx": 8192},
    }).encode("utf-8")
    req = urllib.request.Request(
        URL,
        data=cuerpo,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=150) as resp:
        respuesta = json.loads(resp.read().decode("utf-8"))
    return respuesta["message"]["content"].strip()
