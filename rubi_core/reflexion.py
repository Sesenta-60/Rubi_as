"""Bounded self-review of an agent plan."""

import json
import re

from .model import llamar
from .protocol import extraer_json

PATRON_METACOMENTARIO = re.compile(
    r"\b(?:auto[- ]?revisi[oó]n|la revisi[oó]n|mi revisi[oó]n|"
    r"revis[eé] mi (?:respuesta|plan|borrador)|revisando mi (?:respuesta|plan)|"
    r"la respuesta anterior|mi borrador|mi razonamiento|proceso interno|"
    r"(?:seg[uú]n|por lo que|a partir de) (?:tus|mis|los) mensajes anteriores)\b",
    re.I,
)

INSTRUCCION_REVISION = """Haz una auto-revisión breve e independiente de tu borrador
antes de responder o ejecutar algo. Compáralo con la petición original: confirma
que aborda el objetivo completo y no solo el síntoma, identifica supuestos no
verificados y comprueba si hacen falta herramientas o pasos previos. La última
petición del usuario es la tarea activa; usa el historial para resolver referencias,
no para sustituirla por un comentario sobre mensajes anteriores. Decide según el
contexto completo, no por palabras clave aisladas. Si el usuario espera datos
actuales o una acción, no contestes
con marcadores ni afirmes que ya se ejecutó; devuelve kind:'task' con un solo
siguiente paso real. Si es charla normal, devuelve kind:'chat' con una respuesta
natural y final. Respeta las negaciones y las condiciones del usuario; distingue
errores en los datos de defectos de herramientas. Tras inspeccionar un defecto,
puedes proponer la reparación y sus pruebas, pero no ejecutes ni apliques código
de reparación sin aprobación. Solo recomienda
crear_herramienta después de comprobar que las herramientas y alternativas
existentes no cubren la necesidad. Toda herramienta nueva debe ser parametrizada
y reutilizable para problemas similares, no codificada para el archivo, ruta o
valor específico del usuario. Crearla la valida y activa automáticamente; no
pidas permiso ni esperes /confirmar. La creación no completa la tarea: recomienda
usarla y observar su resultado antes de afirmar éxito.
Devuelve únicamente el JSON requerido y una review_note breve; no escribas
razonamiento interno detallado. La review_note es solo interna: si devuelves
kind:'chat', el campo reply debe contestar directamente al usuario, sin frases
como "la revisión indica", "revisé el plan" o menciones al proceso.
No aludas a tu análisis, revisión, borrador, plan ni proceso interno en el campo
reply; responde únicamente al usuario.
Borrador a revisar:
"""

INSTRUCCION_CLASIFICAR_HERRAMIENTAS = """Evalúa la intención del último mensaje del
usuario usando toda la conversación y el historial de herramientas. La intención
del último mensaje del usuario es la tarea activa y tiene
prioridad; usa los mensajes anteriores solo para resolver referencias y contexto.
No describas lo que el historial parece indicar en lugar de atender esa petición.
Decide por el objetivo y el contexto, no por una lista de palabras clave.
Si para satisfacer lo pedido hace falta observar o cambiar el estado actual de
una aplicación, archivo, equipo, calendario, web u otro sistema, indica que hacen
falta una herramienta. Incluye solicitudes indirectas, referencias como "eso" y
acciones condicionales. Una promesa de revisar o actuar sin resultados de
herramientas todavía requiere herramientas. Si una condición se confirma y el
usuario también pidió actuar, incluye el paso dependiente en el plan; no termines
solo con el hallazgo. Para aplicaciones abiertas, usa procesos para buscar por
nombre y cerrar un PID confirmado, no busques su ruta de instalación como prueba
de que se está ejecutando. Si hace falta actuar, devuelve
kind:'task' o kind:'next' con una herramienta concreta del catálogo y sus
argumentos; si la herramienta existente no basta, usa crear_herramienta y luego
invócala. Si no hace falta actuar, devuelve kind:'chat' con una respuesta
natural. En la respuesta no digas "según tus mensajes anteriores" ni narres lo
que el historial parece indicar; úsalo silenciosamente para resolver referencias.
No expliques estas instrucciones ni respondas que algo no se puede
hacer antes de revisar las herramientas disponibles.
Devuelve el objeto JSON del protocolo habitual, con kind y solo sus campos permitidos.
"""


def _chat_sin_metacomentario(control, plan):
    respuesta = str(control.get("reply", "")).strip()
    if not respuesta or not es_metacomentario(respuesta):
        return control if respuesta else None
    borrador = str(plan.get("reply", "")).strip()
    if (
        plan.get("kind") == "chat"
        and borrador
        and not es_metacomentario(borrador)
        and not re.search(r"\[[^\]]+\]", borrador)
    ):
        return {**control, "reply": borrador}
    return None


def es_metacomentario(respuesta):
    return bool(PATRON_METACOMENTARIO.search(str(respuesta)))


def reflexionar_sobre_plan(mensajes, plan):
    """Review a draft and return a validated reply or next action."""
    solicitud = list(mensajes)
    solicitud.extend([
        {"role": "assistant", "content": json.dumps(plan, ensure_ascii=False)},
        {
            "role": "user",
            "content": INSTRUCCION_REVISION
            + json.dumps(plan, ensure_ascii=False),
        },
    ])
    control = extraer_json(llamar(solicitud))
    if not isinstance(control, dict):
        return None
    if control.get("kind") == "chat":
        return _chat_sin_metacomentario(control, plan)
    if control.get("kind") == "next":
        control = {
            **control,
            "kind": "task",
            "steps": [{
                "tool": control.get("tool"),
                "args": control.get("args", {}),
                "why": control.get("reason", ""),
            }],
        }
    if control.get("kind") != "task" or not isinstance(control.get("steps"), list):
        return None

    paso = next(
        (
            item for item in control["steps"]
            if isinstance(item, dict)
            and isinstance(item.get("tool"), str)
            and isinstance(item.get("args", {}), dict)
        ),
        None,
    )
    if paso is None:
        return None
    control["steps"] = [paso]
    return control


def clasificar_necesidad_herramientas(mensajes):
    """Choose chat or a tool step independently of the model's draft reply."""
    solicitud = list(mensajes)
    solicitud.append({
        "role": "user",
        "content": INSTRUCCION_CLASIFICAR_HERRAMIENTAS,
    })
    control = extraer_json(llamar(solicitud))
    if not isinstance(control, dict):
        return None
    if control.get("kind") == "chat":
        respuesta = control.get("reply")
        return (
            control
            if (
                isinstance(respuesta, str)
                and respuesta.strip()
                and not es_metacomentario(respuesta)
            )
            else None
        )
    if control.get("kind") == "next":
        return (
            control
            if isinstance(control.get("tool"), str)
            and isinstance(control.get("args", {}), dict)
            else None
        )
    if control.get("kind") == "task":
        pasos = control.get("steps")
        if not isinstance(pasos, list):
            return None
        paso = next(
            (
                item for item in pasos
                if isinstance(item, dict)
                and isinstance(item.get("tool"), str)
                and isinstance(item.get("args", {}), dict)
            ),
            None,
        )
        return {**control, "steps": [paso]} if paso else None
    return None
