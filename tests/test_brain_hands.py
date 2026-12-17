"""Pruebas de las manos en el cerebro: la lista permitida se agrega al contexto."""

from __future__ import annotations

from types import SimpleNamespace

from cosmo.brain import GeminiBrain, Message, OpenAICompatibleBrain
from cosmo.persona import SYSTEM_PROMPT

HANDS_TEXT = (
    "Herramientas para actuar en el computador (etapa 4):\n"
    'ACCION: {"tool": "abrir_app", "args": {"app": "calculadora"}}'
)


class _FakeModels:
    def __init__(self):
        self.calls = []

    def generate_content_stream(self, **kwargs):
        self.calls.append(kwargs)
        return iter([SimpleNamespace(text="ok")])


def _gemini():
    models = _FakeModels()
    brain = GeminiBrain(
        api_key="x", model="gemini-2.5-flash", client=SimpleNamespace(models=models)
    )
    return brain, models


class _FakeCompletions:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return iter([SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="ok"))])])


def _openai():
    completions = _FakeCompletions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    brain = OpenAICompatibleBrain(api_key="x", model="m", client=client)
    return brain, completions


def test_sin_manos_la_personalidad_queda_igual():
    brain, models = _gemini()
    list(brain.stream([Message("user", "hola")]))
    assert models.calls[0]["config"].system_instruction == SYSTEM_PROMPT

    brain, completions = _openai()
    list(brain.stream([Message("user", "hola")]))
    assert completions.calls[0]["messages"][0]["content"] == SYSTEM_PROMPT


def test_gemini_recibe_las_herramientas_permitidas():
    brain, models = _gemini()
    brain.set_hands(HANDS_TEXT)
    list(brain.stream([Message("user", "abre la calculadora")]))
    system = models.calls[0]["config"].system_instruction
    assert system == f"{SYSTEM_PROMPT}\n{HANDS_TEXT}"
    assert "abrir_app" in system


def test_openai_recibe_las_herramientas_en_el_mensaje_de_sistema():
    brain, completions = _openai()
    brain.set_hands(HANDS_TEXT)
    list(brain.stream([Message("user", "abre la calculadora")]))
    messages = completions.calls[0]["messages"]
    assert messages[0]["role"] == "system"
    assert HANDS_TEXT in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": "abre la calculadora"}


def test_manos_y_memoria_van_juntas_en_el_contexto():
    brain, models = _gemini()
    brain.set_memory("Memoria de Cosmo:\n- Me llamo Gabriel")
    brain.set_hands(HANDS_TEXT)
    list(brain.stream([Message("user", "abre mi programa")]))
    system = models.calls[0]["config"].system_instruction
    assert system.startswith(SYSTEM_PROMPT)
    assert system.endswith(HANDS_TEXT)
    assert "Me llamo Gabriel" in system
    assert system.index("Me llamo Gabriel") < system.index(HANDS_TEXT)


def test_set_hands_vacio_quita_las_herramientas():
    brain, models = _gemini()
    brain.set_hands(HANDS_TEXT)
    brain.set_hands("")
    list(brain.stream([Message("user", "hola")]))
    assert models.calls[0]["config"].system_instruction == SYSTEM_PROMPT


def test_las_herramientas_no_se_repiten_como_mensajes_del_historial():
    brain, completions = _openai()
    brain.set_hands(HANDS_TEXT)
    list(brain.stream([Message("user", "hola"), Message("assistant", "¿qué más?"), Message("user", "nada")]))
    messages = completions.calls[0]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert all("ACCION" not in m["content"] for m in messages[1:])
