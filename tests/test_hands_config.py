"""Pruebas de la sección [hands] de config.toml (etapa 4)."""

from __future__ import annotations

import pytest

from cosmo.config import (
    DEFAULT_HANDS_APPS,
    DEFAULT_HANDS_SEARCH_DIRS,
    HandsConfig,
    load_config,
)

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


def test_sin_seccion_hands_usa_valores_por_defecto(tmp_path):
    cfg = load_config(write_config(tmp_path, VALID_TOML))
    assert cfg.hands == HandsConfig()
    assert cfg.hands.enabled is True
    assert cfg.hands.confirm is True
    assert cfg.hands.apps == {
        "calculadora": "gnome-calculator",
        "navegador": "firefox",
        "musica": "rhythmbox",
        "editor": "xed",
    }
    assert cfg.hands.search_dirs == ("~",)
    assert cfg.hands.max_results == 10
    assert cfg.hands.search_timeout == 4.0
    assert cfg.warnings == ()


def test_lee_todas_las_opciones_de_hands(tmp_path):
    toml = VALID_TOML + """
[hands]
enabled = false
confirm = false
search_dirs = ["~", "~/Descargas", "~/Documentos"]
max_results = 5
search_timeout = 2.5

[hands.apps]
calculadora = "gnome-calculator"
navegador = "google-chrome"
musica = "vlc"
editor = "gedit"
terminal = "gnome-terminal"
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.enabled is False
    assert cfg.hands.confirm is False
    assert cfg.hands.search_dirs == ("~", "~/Descargas", "~/Documentos")
    assert cfg.hands.max_results == 5
    assert cfg.hands.search_timeout == 2.5
    assert cfg.hands.apps == {
        "calculadora": "gnome-calculator",
        "navegador": "google-chrome",
        "musica": "vlc",
        "editor": "gedit",
        "terminal": "gnome-terminal",
    }
    assert cfg.warnings == ()


def test_apps_personalizados_reemplazan_a_los_por_defecto(tmp_path):
    toml = VALID_TOML + """
[hands.apps]
calculadora = "galculator"
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.apps == {"calculadora": "galculator"}


def test_booleanos_faciles_en_hands(tmp_path):
    for raw, expected in (('"sí"', True), ('"no"', False), ('"true"', True), ("0", False), ("1", True)):
        toml = VALID_TOML + f"\n[hands]\nenabled = {raw}\nconfirm = {raw}\n"
        cfg = load_config(write_config(tmp_path, toml))
        assert cfg.hands.enabled is expected, raw
        assert cfg.hands.confirm is expected, raw
        assert cfg.warnings == ()


@pytest.mark.parametrize("key", ["enabled", "confirm"])
def test_boolean_invalido_avisa_y_usa_true(tmp_path, key):
    toml = VALID_TOML + f'\n[hands]\n{key} = "quizás"\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert getattr(cfg.hands, key) is True
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert key in aviso
    assert "[hands]" in aviso
    assert "true o false" in aviso


def test_apps_debe_ser_una_tabla(tmp_path):
    toml = VALID_TOML + '\n[hands]\napps = "firefox"\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.apps == DEFAULT_HANDS_APPS
    assert len(cfg.warnings) == 1
    assert "[hands.apps]" in cfg.warnings[0]
    assert "por defecto" in cfg.warnings[0]


def test_apps_vacio_avisa_y_usa_los_por_defecto(tmp_path):
    toml = VALID_TOML + '\n[hands]\n[hands.apps]\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.apps == DEFAULT_HANDS_APPS
    assert len(cfg.warnings) == 1
    assert "[hands.apps]" in cfg.warnings[0]
    assert "vacía" in cfg.warnings[0]


@pytest.mark.parametrize(
    "comando",
    [
        '""',
        '"   "',
        '"firefox; rm -rf ~"',
        '"firefox && ls"',
        '"firefox | cat"',
        '"firefox > /tmp/x"',
        '"firefox < /tmp/x"',
        '"`id`"',
        '"$HOME/firefox"',
        '"gedit \\"sin cerrar"',
    ],
)
def test_comando_invalido_en_apps_avisa_y_se_ignora(tmp_path, comando):
    toml = VALID_TOML + f"""
[hands.apps]
navegador = "firefox"
calculadora = {comando}
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.apps == {"navegador": "firefox"}
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert "calculadora" in aviso
    assert "no es válido" in aviso
    assert "Se ignorará" in aviso


def test_valor_que_no_es_texto_en_apps_avisa(tmp_path):
    toml = VALID_TOML + "\n[hands.apps]\ncalculadora = 123\nnavegador = \"firefox\"\n"
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.apps == {"navegador": "firefox"}
    assert len(cfg.warnings) == 1
    assert "calculadora" in cfg.warnings[0]


def test_si_todos_los_apps_son_invalidos_usa_los_por_defecto(tmp_path):
    toml = VALID_TOML + '\n[hands.apps]\ncalculadora = "x; y"\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.apps == DEFAULT_HANDS_APPS
    assert len(cfg.warnings) == 2
    assert any("Se ignorará" in w for w in cfg.warnings)
    assert any("No hay ningún programa válido" in w for w in cfg.warnings)


def test_search_dirs_como_texto_avisa_y_usa_home(tmp_path):
    toml = VALID_TOML + '\n[hands]\nsearch_dirs = "~"\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.search_dirs == DEFAULT_HANDS_SEARCH_DIRS
    assert len(cfg.warnings) == 1
    assert "search_dirs" in cfg.warnings[0]
    assert "corchetes" in cfg.warnings[0]


def test_search_dirs_con_entradas_invalidas_avisa(tmp_path):
    toml = VALID_TOML + '\n[hands]\nsearch_dirs = ["~/Documentos", "", 5]\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.search_dirs == ("~/Documentos",)
    assert len(cfg.warnings) == 2
    assert all("search_dirs" in w for w in cfg.warnings)


def test_search_dirs_sin_entradas_validas_usa_home(tmp_path):
    toml = VALID_TOML + '\n[hands]\nsearch_dirs = ["", 5]\n'
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.search_dirs == DEFAULT_HANDS_SEARCH_DIRS
    assert any("No hay carpetas válidas" in w for w in cfg.warnings)


@pytest.mark.parametrize(
    "key, raw, default",
    [
        ("max_results", "0", 10),
        ("max_results", "51", 10),
        ("max_results", '"muchos"', 10),
        ("search_timeout", "0.1", 4.0),
        ("search_timeout", "31", 4.0),
        ("search_timeout", '"lento"', 4.0),
    ],
)
def test_numeros_invalidos_en_hands_avisan_y_usan_el_valor_por_defecto(tmp_path, key, raw, default):
    toml = VALID_TOML + f"\n[hands]\n{key} = {raw}\n"
    cfg = load_config(write_config(tmp_path, toml))
    assert getattr(cfg.hands, key) == default
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert key in aviso
    assert "[hands]" in aviso
    assert "no es válido" in aviso


def test_limites_validos_en_los_extremos(tmp_path):
    toml = VALID_TOML + """
[hands]
max_results = 50
search_timeout = 30
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.max_results == 50
    assert cfg.hands.search_timeout == 30.0
    assert cfg.warnings == ()

    toml = VALID_TOML + """
[hands]
max_results = 1
search_timeout = 0.5
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands.max_results == 1
    assert cfg.hands.search_timeout == 0.5
    assert cfg.warnings == ()


def test_seccion_hands_con_formato_raro_avisa(tmp_path):
    toml = 'hands = "hola"\n' + VALID_TOML
    cfg = load_config(write_config(tmp_path, toml))
    assert cfg.hands == HandsConfig()
    assert len(cfg.warnings) == 1
    assert "[hands]" in cfg.warnings[0]
    assert "formato esperado" in cfg.warnings[0]


def test_los_avisos_de_ui_voz_memoria_y_hands_se_suman(tmp_path):
    toml = VALID_TOML + """
[ui]
theme = "neon-rosa"

[voice]
piper_speed = 9

[memory]
max_facts = 0

[hands]
confirm = "quizás"
max_results = 0
"""
    cfg = load_config(write_config(tmp_path, toml))
    assert len(cfg.warnings) == 5
    assert any("max_results" in w for w in cfg.warnings)
    assert any("confirm" in w for w in cfg.warnings)
    # La app sigue con los valores por defecto de cada sección.
    assert cfg.hands.confirm is True
    assert cfg.hands.max_results == 10


def test_config_example_trae_hands_valida():
    from cosmo.config import EXAMPLE_CONFIG_PATH

    cfg = load_config(EXAMPLE_CONFIG_PATH)
    assert cfg.hands == HandsConfig()
