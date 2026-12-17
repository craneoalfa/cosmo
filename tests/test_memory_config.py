"""Pruebas de la sección [memory] de config.toml."""

from __future__ import annotations

import pytest

from cosmo.config import DEFAULT_MEMORY_PATH, MemoryConfig, load_config

VALID_TOML = """
[app]
hotkey = "ctrl+space"

[brain]
provider = "gemini"
api_key = "AIza-llave-de-prueba"
model = "gemini-2.5-flash"
"""


def write_config(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_sin_seccion_memory_usa_valores_por_defecto(tmp_path):
    cfg = load_config(write_config(tmp_path, VALID_TOML))
    assert cfg.memory == MemoryConfig()
    assert cfg.memory.enabled is True
    assert cfg.memory.path == DEFAULT_MEMORY_PATH
    assert cfg.memory.path == "~/.local/share/cosmo/memory.json"
    assert cfg.memory.max_facts == 40
    assert cfg.memory.max_context_chars == 1200
    assert cfg.memory.conversation_messages == 20
    assert cfg.warnings == ()


def test_lee_todas_las_opciones_de_memory(tmp_path):
    toml = VALID_TOML + """
[memory]
enabled = false
path = "/tmp/mi-memoria.json"
max_facts = 10
max_context_chars = 500
conversation_messages = 0
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.memory.enabled is False
    assert cfg.memory.path == "/tmp/mi-memoria.json"
    assert cfg.memory.max_facts == 10
    assert cfg.memory.max_context_chars == 500
    assert cfg.memory.conversation_messages == 0
    assert cfg.warnings == ()


def test_enabled_acepta_textos_faciles_y_numeros(tmp_path):
    for raw, expected in (('"sí"', True), ('"no"', False), ('"true"', True), ("0", False), ("1", True)):
        toml = VALID_TOML + f"\n[memory]\nenabled = {raw}\n"
        cfg = load_config(write_config(tmp_path, toml))
        assert cfg.memory.enabled is expected, raw
        assert cfg.warnings == ()


def test_enabled_invalido_avisa_y_usa_true(tmp_path):
    toml = VALID_TOML + '\n[memory]\nenabled = "quizás"\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.memory.enabled is True
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert "enabled" in aviso
    assert "[memory]" in aviso
    assert "true o false" in aviso


def test_path_vacio_o_invalido_avisa_y_usa_el_por_defecto(tmp_path):
    toml = VALID_TOML + '\n[memory]\npath = ""\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.memory.path == DEFAULT_MEMORY_PATH
    assert len(cfg.warnings) == 1
    assert "path" in cfg.warnings[0]
    assert DEFAULT_MEMORY_PATH in cfg.warnings[0]

    toml = VALID_TOML + "\n[memory]\npath = 123\n"
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.memory.path == DEFAULT_MEMORY_PATH
    assert len(cfg.warnings) == 1
    assert "path" in cfg.warnings[0]


@pytest.mark.parametrize(
    "key, raw, default, minimo, maximo",
    [
        ("max_facts", "0", 40, 1, 500),
        ("max_facts", "501", 40, 1, 500),
        ("max_facts", '"muchos"', 40, 1, 500),
        ("max_context_chars", "99", 1200, 100, 8000),
        ("max_context_chars", "8001", 1200, 100, 8000),
        ("max_context_chars", "1.5", 1200, 100, 8000),
        ("conversation_messages", "-1", 20, 0, 200),
        ("conversation_messages", "201", 20, 0, 200),
        ("conversation_messages", '"todas"', 20, 0, 200),
    ],
)
def test_numeros_invalidos_avisan_y_usan_el_valor_por_defecto(
    tmp_path, key, raw, default, minimo, maximo
):
    toml = VALID_TOML + f"\n[memory]\n{key} = {raw}\n"
    cfg = load_config(write_config(tmp_path, toml))
    assert getattr(cfg.memory, key) == default
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert key in aviso
    assert str(minimo) in aviso and str(maximo) in aviso
    assert str(default) in aviso


def test_limites_validos_en_los_extremos(tmp_path):
    toml = VALID_TOML + """
[memory]
max_facts = 500
max_context_chars = 100
conversation_messages = 200
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.memory.max_facts == 500
    assert cfg.memory.max_context_chars == 100
    assert cfg.memory.conversation_messages == 200
    assert cfg.warnings == ()


def test_seccion_memory_con_formato_raro_avisa(tmp_path):
    toml = 'memory = "hola"\n' + VALID_TOML
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.memory == MemoryConfig()
    assert len(cfg.warnings) == 1
    assert "[memory]" in cfg.warnings[0]
    assert "formato esperado" in cfg.warnings[0]


def test_los_avisos_de_ui_voz_y_memoria_se_suman(tmp_path):
    toml = VALID_TOML + """
[ui]
theme = "neon-rosa"

[voice]
piper_speed = 9

[memory]
max_facts = 0
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert len(cfg.warnings) == 3
    assert any("[ui]" in w or "tema" in w for w in cfg.warnings)
    assert any("piper_speed" in w for w in cfg.warnings)
    assert any("max_facts" in w for w in cfg.warnings)
    # La app sigue funcionando con los valores por defecto de cada sección.
    assert cfg.memory.max_facts == 40
    assert cfg.ui.theme == "claro"
    assert cfg.voice.piper_speed == 1.0


def test_config_example_trae_memory_valida():
    from cosmo.config import EXAMPLE_CONFIG_PATH

    cfg = load_config(EXAMPLE_CONFIG_PATH)
    assert cfg.memory == MemoryConfig()
