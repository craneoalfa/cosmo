"""Pruebas de la sección [voice] de config.toml (etapa 2)."""

import pytest

from cosmo.config import (
    DEFAULT_VOICE_HOTKEY,
    EXAMPLE_CONFIG_PATH,
    VoiceConfig,
    load_config,
)

BASE_TOML = """
[brain]
api_key = "llave-de-prueba"
model = "gemini-2.5-flash"
"""


def load_voice(tmp_path, voice_text):
    path = tmp_path / "config.toml"
    path.write_text(BASE_TOML + "\n[voice]\n" + voice_text, encoding="utf-8")
    return load_config(path)


# ---------- Valores por defecto ----------


def test_sin_seccion_voice_usa_valores_por_defecto(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(BASE_TOML, encoding="utf-8")
    cfg = load_config(path)
    assert cfg.warnings == ()
    assert cfg.voice == VoiceConfig()
    assert cfg.voice.enabled is True
    assert cfg.voice.input_enabled is True
    assert cfg.voice.output_enabled is True
    assert cfg.voice.hotkey == DEFAULT_VOICE_HOTKEY == "ctrl+alt+v"
    assert cfg.voice.whisper_model == "base"
    assert cfg.voice.whisper_models_dir == "models/whisper"
    assert cfg.voice.whisper_language == "es"
    assert cfg.voice.whisper_device == "cpu"
    assert cfg.voice.whisper_compute_type == "int8"
    assert cfg.voice.piper_voice == "models/piper/es_MX-claude-high.onnx"
    assert cfg.voice.piper_speed == 1.0


def test_seccion_voice_vacia_usa_valores_por_defecto(tmp_path):
    cfg = load_voice(tmp_path, "")
    assert cfg.voice == VoiceConfig()
    assert cfg.warnings == ()


def test_config_example_trae_voice_valida():
    cfg = load_config(EXAMPLE_CONFIG_PATH)
    assert cfg.warnings == ()
    assert cfg.voice.enabled is True
    assert cfg.voice.hotkey == "ctrl+alt+v"
    assert cfg.voice.whisper_model == "base"
    assert "es_MX-claude-high" in cfg.voice.piper_voice
    assert cfg.voice.piper_speed == 1.0


# ---------- Leer valores personalizados ----------


def test_lee_todos_los_valores_de_voice(tmp_path):
    cfg = load_voice(
        tmp_path,
        """
enabled = false
input_enabled = false
output_enabled = false
hotkey = "f9"
whisper_model = "small"
whisper_models_dir = "/datos/modelos"
whisper_language = "auto"
whisper_device = "cuda"
whisper_compute_type = "float16"
piper_voice = "es_MX-ald-medium"
piper_speed = 1.25
""",
    )
    assert cfg.warnings == ()
    v = cfg.voice
    assert v.enabled is False
    assert v.input_enabled is False
    assert v.output_enabled is False
    assert v.hotkey == "f9"
    assert v.whisper_model == "small"
    assert v.whisper_models_dir == "/datos/modelos"
    assert v.whisper_language == "auto"
    assert v.whisper_device == "cuda"
    assert v.whisper_compute_type == "float16"
    assert v.piper_voice == "es_MX-ald-medium"
    assert v.piper_speed == 1.25


def test_atajo_del_microfono_puede_quedar_vacio(tmp_path):
    cfg = load_voice(tmp_path, 'hotkey = ""\n')
    assert cfg.voice.hotkey == ""
    assert cfg.warnings == ()


@pytest.mark.parametrize("valor, esperado", [("false", False), ('"no"', False), ('"sí"', True), ("0", False), ("1", True)])
def test_booleans_aceptan_textos_faciles(tmp_path, valor, esperado):
    cfg = load_voice(tmp_path, f"enabled = {valor}\n")
    assert cfg.voice.enabled is esperado
    assert cfg.warnings == ()


def test_velocidad_de_voz_con_coma(tmp_path):
    cfg = load_voice(tmp_path, 'piper_speed = "1,5"\n')
    assert cfg.voice.piper_speed == 1.5
    assert cfg.warnings == ()


# ---------- Valores inválidos: aviso y valor por defecto ----------


@pytest.mark.parametrize("valor", ['"quizás"', "2", '"mucho"'])
def test_enabled_invalido_avisa_y_usa_true(tmp_path, valor):
    cfg = load_voice(tmp_path, f"enabled = {valor}\n")
    assert cfg.voice.enabled is True
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert "enabled" in aviso
    assert "true o false" in aviso


def test_texto_invalido_en_whisper_model_avisa(tmp_path):
    cfg = load_voice(tmp_path, "whisper_model = 5\n")
    assert cfg.voice.whisper_model == "base"
    assert len(cfg.warnings) == 1
    assert "whisper_model" in cfg.warnings[0]
    assert "base" in cfg.warnings[0]


def test_whisper_model_vacio_avisa(tmp_path):
    cfg = load_voice(tmp_path, 'whisper_model = "   "\n')
    assert cfg.voice.whisper_model == "base"
    assert len(cfg.warnings) == 1
    assert "whisper_model" in cfg.warnings[0]


def test_piper_voice_vacia_avisa(tmp_path):
    cfg = load_voice(tmp_path, 'piper_voice = ""\n')
    assert cfg.voice.piper_voice == "models/piper/es_MX-claude-high.onnx"
    assert len(cfg.warnings) == 1
    assert "piper_voice" in cfg.warnings[0]


@pytest.mark.parametrize("valor", ["0.1", "3.5", '"rapidísimo"', "true"])
def test_velocidad_invalida_avisa_y_usa_1(tmp_path, valor):
    cfg = load_voice(tmp_path, f"piper_speed = {valor}\n")
    assert cfg.voice.piper_speed == 1.0
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert "piper_speed" in aviso
    assert "0.5" in aviso and "2.0" in aviso


def test_dispositivo_invalido_avisa_y_usa_cpu(tmp_path):
    cfg = load_voice(tmp_path, 'whisper_device = "calculadora"\n')
    assert cfg.voice.whisper_device == "cpu"
    assert len(cfg.warnings) == 1
    assert "whisper_device" in cfg.warnings[0]
    assert "cpu" in cfg.warnings[0]


def test_precision_invalida_avisa_y_usa_int8(tmp_path):
    cfg = load_voice(tmp_path, 'whisper_compute_type = "mágica"\n')
    assert cfg.voice.whisper_compute_type == "int8"
    assert len(cfg.warnings) == 1
    assert "whisper_compute_type" in cfg.warnings[0]
    assert "int8" in cfg.warnings[0]


def test_seccion_voice_con_formato_raro_avisa_sin_caer(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        'voice = "así no"\n' + BASE_TOML,
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert cfg.voice == VoiceConfig()
    assert len(cfg.warnings) == 1
    assert "[voice]" in cfg.warnings[0]


def test_avisos_de_ui_y_voice_se_suman(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        BASE_TOML
        + '\n[ui]\n'
        + 'accent = "azulito"\n'
        + '\n[voice]\n'
        + "piper_speed = 9\n",
        encoding="utf-8",
    )
    cfg = load_config(path)
    assert len(cfg.warnings) == 2
    assert any("accent" in w for w in cfg.warnings)
    assert any("piper_speed" in w for w in cfg.warnings)
    # Lo válido de [ui] sigue funcionando igual que antes.
    assert cfg.ui.accent == "#0b6bcb"
    assert cfg.voice.piper_speed == 1.0
