"""Pruebas de la lectura de config.toml."""

import pytest

from cosmo.config import (
    MSG_NO_CONFIG,
    ConfigError,
    key_is_missing,
    load_config,
)

VALID_TOML = """
[app]
hotkey = "ctrl+alt+c"

[brain]
provider = "gemini"
api_key = "AIza-llave-de-prueba"
model = "gemini-2.5-flash"
"""


def write_config(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_lee_config_valida(tmp_path):
    cfg = load_config(write_config(tmp_path, VALID_TOML))
    assert cfg.hotkey == "ctrl+alt+c"
    assert cfg.brain.provider == "gemini"
    assert cfg.brain.api_key == "AIza-llave-de-prueba"
    assert cfg.brain.model == "gemini-2.5-flash"
    assert not key_is_missing(cfg.brain.api_key)


def test_archivo_inexistente_avisa_claro(tmp_path):
    with pytest.raises(ConfigError) as excinfo:
        load_config(tmp_path / "no-existe.toml")
    assert str(excinfo.value) == MSG_NO_CONFIG
    assert "config.toml" in str(excinfo.value)
    assert "api_key" in str(excinfo.value)


def test_valores_por_defecto(tmp_path):
    cfg = load_config(write_config(tmp_path, '[brain]\napi_key = "x"\n'))
    assert cfg.brain.provider == "gemini"
    assert cfg.brain.model == "gemini-2.5-flash"
    assert cfg.hotkey == "ctrl+space"


def test_llave_de_ejemplo_cuenta_como_faltante(tmp_path):
    cfg = load_config(write_config(tmp_path, '[brain]\napi_key = "PON_TU_LLAVE_AQUI"\n'))
    assert key_is_missing(cfg.brain.api_key)
    assert key_is_missing("   ")
    assert key_is_missing("")


def test_proveedor_desconocido(tmp_path):
    path = write_config(tmp_path, '[brain]\nprovider = "otro"\napi_key = "x"\n')
    with pytest.raises(ConfigError) as excinfo:
        load_config(path)
    assert "otro" in str(excinfo.value)
    assert "gemini" in str(excinfo.value)


def test_error_de_formato_toml(tmp_path):
    with pytest.raises(ConfigError) as excinfo:
        load_config(write_config(tmp_path, "[brain\napi_key = 'x'"))
    assert "error de formato" in str(excinfo.value)


def test_openai_sin_modelo_avisa(tmp_path):
    path = write_config(
        tmp_path,
        '[brain]\nprovider = "openai"\napi_key = "sk-x"\nbase_url = "http://localhost:1/v1"\n',
    )
    with pytest.raises(ConfigError) as excinfo:
        load_config(path)
    assert "modelo" in str(excinfo.value)


def test_config_example_es_valida():
    """config.example.toml debe cargar sin errores (con la llave de ejemplo)."""
    from cosmo.config import EXAMPLE_CONFIG_PATH

    cfg = load_config(EXAMPLE_CONFIG_PATH)
    assert cfg.brain.provider == "gemini"
    assert cfg.hotkey == "ctrl+space"
    assert key_is_missing(cfg.brain.api_key)
