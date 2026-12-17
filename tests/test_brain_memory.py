"""Pruebas de la memoria en el cerebro: se inyecta en el contexto con límite de tamaño."""

from __future__ import annotations

from types import SimpleNamespace

from cosmo.brain import GeminiBrain, Message, OpenAICompatibleBrain
from cosmo.persona import SYSTEM_PROMPT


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


def test_sin_memoria_la_personalidad_queda_igual():
    brain, models = _gemini()
    list(brain.stream([Message("user", "hola")]))
    system = models.calls[0]["config"].system_instruction
    assert system == SYSTEM_PROMPT

    brain, completions = _openai()
    list(brain.stream([Message("user", "hola")]))
    assert completions.calls[0]["messages"][0]["content"] == SYSTEM_PROMPT


def test_gemini_usa_los_recuerdos_al_responder():
    brain, models = _gemini()
    brain.set_memory("Memoria de Cosmo: datos que Gabriel te contó antes:\n- Me llamo Gabriel")
    list(brain.stream([Message("user", "¿cómo me llamo?")]))
    system = models.calls[0]["config"].system_instruction
    assert "Gabriel" in system
    assert "Me llamo Gabriel" in system
    assert "español de Colombia" in system  # no se pierde la personalidad
    assert system.startswith(SYSTEM_PROMPT)


def test_openai_usa_los_recuerdos_en_el_mensaje_de_sistema():
    brain, completions = _openai()
    brain.set_memory("Memoria de Cosmo:\n- Vivo en Bogotá")
    list(brain.stream([Message("user", "¿dónde vivo?")]))
    messages = completions.calls[0]["messages"]
    assert messages[0]["role"] == "system"
    assert "Vivo en Bogotá" in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": "¿dónde vivo?"}


def test_set_memory_vacio_quita_los_recuerdos():
    brain, models = _gemini()
    brain.set_memory("Memoria de Cosmo:\n- Me llamo Gabriel")
    brain.set_memory("")
    list(brain.stream([Message("user", "hola")]))
    assert models.calls[0]["config"].system_instruction == SYSTEM_PROMPT


def test_la_memoria_no_se_repite_en_el_historial():
    """Los recuerdos van en la personalidad, no como mensajes inventados."""
    brain, completions = _openai()
    brain.set_memory("Memoria de Cosmo:\n- Me gusta el café")
    list(brain.stream([Message("user", "hola"), Message("assistant", "¿qué más?"), Message("user", "nada")]))
    messages = completions.calls[0]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]
    assert all("café" not in m["content"] for m in messages[1:])


def test_la_memoria_respeta_el_limite_de_la_config(tmp_path):
    from cosmo.config import MemoryConfig
    from cosmo.memory import MemoryEngine

    engine = MemoryEngine(
        MemoryConfig(path=str(tmp_path / "memory.json"), max_context_chars=150)
    )
    for i in range(10):
        engine.remember_user_text(f"me gusta la comida número {i} con salsa")
    brain, models = _gemini()
    brain.set_memory(engine.context())
    list(brain.stream([Message("user", "hola")]))
    system = models.calls[0]["config"].system_instruction
    bloque = system[len(SYSTEM_PROMPT):].strip()
    assert len(bloque) <= 150
    assert "Memoria de Cosmo" in bloque
