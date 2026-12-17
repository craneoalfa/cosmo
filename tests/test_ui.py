"""Pruebas de la sección [ui] de config.toml: temas, colores y validación."""

import pytest

from cosmo.config import (
    THEMES,
    ConfigError,
    UiConfig,
    contrast_text,
    load_config,
    normalize_color,
)

BASE_TOML = """
[brain]
api_key = "llave-de-prueba"
model = "gemini-2.5-flash"
"""


def load_ui(tmp_path, ui_text):
    path = tmp_path / "config.toml"
    path.write_text(BASE_TOML + "\n[ui]\n" + ui_text, encoding="utf-8")
    return load_config(path)


# ---------- Valores por defecto ----------


def test_sin_seccion_ui_usa_el_aspecto_actual(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(BASE_TOML, encoding="utf-8")
    cfg = load_config(path)
    ui = cfg.ui
    assert cfg.warnings == ()
    assert ui.theme == "claro"
    assert ui.window_bg == "#f7f8fa"
    assert ui.chat_bg == "#ffffff"
    assert ui.user_bubble == "#0b6bcb"
    assert ui.cosmo_bubble == "#0f766e"
    assert ui.text_color == "#111827"
    assert ui.accent == "#0b6bcb"
    assert ui.font_family == ""
    assert ui.font_size == 14
    assert ui.opacity == 1.0
    assert (ui.window_width, ui.window_height) == (560, 640)


def test_seccion_ui_vacia_usa_el_tema_por_defecto(tmp_path):
    cfg = load_ui(tmp_path, "")
    assert cfg.ui == UiConfig()
    assert cfg.warnings == ()


# ---------- Temas ----------


@pytest.mark.parametrize("nombre", ["claro", "oscuro", "neon"])
def test_cada_tema_carga_sus_colores(tmp_path, nombre):
    cfg = load_ui(tmp_path, f'theme = "{nombre}"\n')
    ui = cfg.ui
    tema = THEMES[nombre]
    assert cfg.warnings == ()
    assert ui.theme == nombre
    assert ui.window_bg == tema.window_bg
    assert ui.chat_bg == tema.chat_bg
    assert ui.user_bubble == tema.user_bubble
    assert ui.cosmo_bubble == tema.cosmo_bubble
    assert ui.text_color == tema.text_color
    assert ui.accent == tema.accent
    assert ui.notice_color == tema.notice_color


def test_tema_no_distingue_mayusculas(tmp_path):
    cfg = load_ui(tmp_path, 'theme = "OSCURO"\n')
    assert cfg.ui.theme == "oscuro"
    assert cfg.ui.window_bg == THEMES["oscuro"].window_bg


def test_tema_desconocido_avisa_y_usa_claro(tmp_path):
    cfg = load_ui(tmp_path, 'theme = "rosado"\n')
    assert cfg.ui.theme == "claro"
    assert cfg.ui.window_bg == THEMES["claro"].window_bg
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert "rosado" in aviso
    assert "oscuro" in aviso and "neon" in aviso
    assert "claro" in aviso


# ---------- Opciones sueltas que sobrescriben el tema ----------


def test_color_suelto_sobrescribe_el_tema(tmp_path):
    cfg = load_ui(
        tmp_path,
        'theme = "oscuro"\nuser_bubble = "#ff0000"\ntext_color = "amarillo"\n',
    )
    ui = cfg.ui
    assert cfg.warnings == ()
    assert ui.user_bubble == "#ff0000"
    assert ui.text_color == "#eab308"  # nombre -> código
    # Lo que no se cambió sigue viniendo del tema oscuro.
    assert ui.window_bg == THEMES["oscuro"].window_bg
    assert ui.cosmo_bubble == THEMES["oscuro"].cosmo_bubble


def test_cambiar_fondo_de_ventana_cambia_el_fondo_del_chat(tmp_path):
    cfg = load_ui(tmp_path, 'window_bg = "#123456"\n')
    assert cfg.ui.window_bg == "#123456"
    assert cfg.ui.chat_bg == "#123456"


def test_color_corto_se_expande_a_seis_digitos(tmp_path):
    cfg = load_ui(tmp_path, 'accent = "#ABC"\n')
    assert cfg.ui.accent == "#aabbcc"


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("#1f2937", "#1f2937"),
        ("  #1F2937 ", "#1f2937"),
        ("#abc", "#aabbcc"),
        ("azul", "#2563eb"),
        ("ROJO", "#dc2626"),
        ("rosado", None),
        ("#12345", None),
        ("#gggggg", None),
        ("", None),
        ("123456", None),
        (123456, None),
    ],
)
def test_normalize_color(entrada, esperado):
    assert normalize_color(entrada) == esperado


# ---------- Letra, transparencia y tamaño ----------


def test_familia_y_tamano_de_letra(tmp_path):
    cfg = load_ui(tmp_path, 'font_family = "DejaVu Sans"\nfont_size = 18\n')
    assert cfg.warnings == ()
    assert cfg.ui.font_family == "DejaVu Sans"
    assert cfg.ui.font_size == 18


def test_familia_de_letra_con_caracteres_raros_avisa(tmp_path):
    cfg = load_ui(tmp_path, 'font_family = "Arial; color: red"\n')
    assert cfg.ui.font_family == ""
    assert len(cfg.warnings) == 1
    assert "font_family" in cfg.warnings[0]
    assert "letra del sistema" in cfg.warnings[0]


@pytest.mark.parametrize("valor", ["4", "99", '"grande"', "14.5", "true"])
def test_tamano_de_letra_invalido_avisa_y_usa_14(tmp_path, valor):
    cfg = load_ui(tmp_path, f"font_size = {valor}\n")
    assert cfg.ui.font_size == 14
    assert len(cfg.warnings) == 1
    assert "font_size" in cfg.warnings[0]
    assert "14" in cfg.warnings[0]


def test_transparencia_valida(tmp_path):
    cfg = load_ui(tmp_path, "opacity = 0.85\n")
    assert cfg.warnings == ()
    assert cfg.ui.opacity == 0.85


def test_transparencia_con_coma_o_texto(tmp_path):
    cfg = load_ui(tmp_path, 'opacity = "0,75"\n')
    assert cfg.ui.opacity == 0.75


@pytest.mark.parametrize("valor", ["0.1", "1.5", "-0.5", '"mucha"', "true"])
def test_transparencia_invalida_avisa_y_usa_1(tmp_path, valor):
    cfg = load_ui(tmp_path, f"opacity = {valor}\n")
    assert cfg.ui.opacity == 1.0
    assert len(cfg.warnings) == 1
    assert "opacity" in cfg.warnings[0]
    assert "0.3" in cfg.warnings[0]


def test_tamano_de_ventana_valido(tmp_path):
    cfg = load_ui(tmp_path, "window_width = 800\nwindow_height = 900\n")
    assert cfg.warnings == ()
    assert (cfg.ui.window_width, cfg.ui.window_height) == (800, 900)


@pytest.mark.parametrize("valor", ["100", "9999", '"ancho"', "800.5"])
def test_tamano_de_ventana_invalido_avisa_y_usa_el_por_defecto(tmp_path, valor):
    cfg = load_ui(tmp_path, f"window_width = {valor}\n")
    assert cfg.ui.window_width == 560
    assert len(cfg.warnings) == 1
    assert "window_width" in cfg.warnings[0]


def test_altura_de_ventana_invalida_no_afecta_el_ancho(tmp_path):
    cfg = load_ui(tmp_path, "window_width = 700\nwindow_height = 50\n")
    assert cfg.ui.window_width == 700
    assert cfg.ui.window_height == 640
    assert len(cfg.warnings) == 1
    assert "window_height" in cfg.warnings[0]


# ---------- Avisos de colores ----------


@pytest.mark.parametrize("clave", ["window_bg", "user_bubble", "cosmo_bubble", "text_color", "accent"])
def test_color_invalido_avisa_en_espanol_y_usa_el_del_tema(tmp_path, clave):
    cfg = load_ui(tmp_path, f'theme = "oscuro"\n{clave} = "azulito"\n')
    assert getattr(cfg.ui, clave) == getattr(THEMES["oscuro"], clave)
    assert len(cfg.warnings) == 1
    aviso = cfg.warnings[0]
    assert clave in aviso
    assert "azulito" in aviso
    assert "#RRGGBB" in aviso
    assert getattr(THEMES["oscuro"], clave) == getattr(cfg.ui, clave)


def test_varios_colores_invalidos_avisan_todos(tmp_path):
    cfg = load_ui(tmp_path, 'accent = "naranjita"\ntext_color = "#12"\n')
    assert len(cfg.warnings) == 2
    assert "accent" in cfg.warnings[0] or "accent" in cfg.warnings[1]
    assert "text_color" in cfg.warnings[0] or "text_color" in cfg.warnings[1]
    assert cfg.ui.accent == THEMES["claro"].accent
    assert cfg.ui.text_color == THEMES["claro"].text_color


def test_ui_no_es_tabla_avisa_sin_romper(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('ui = "oscuro"\n' + BASE_TOML, encoding="utf-8")
    cfg = load_config(path)
    assert cfg.ui == UiConfig()
    assert len(cfg.warnings) == 1
    assert "[ui]" in cfg.warnings[0]


def test_error_en_brain_sigue_siendo_error(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        '[brain]\nprovider = "otro"\napi_key = "x"\n\n[ui]\ntheme = "oscuro"\n',
        encoding="utf-8",
    )
    with pytest.raises(ConfigError):
        load_config(path)


# ---------- Utilidades de color y estilos ----------


def test_contraste_de_texto():
    assert contrast_text("#ffffff") == "#111827"
    assert contrast_text("#fde047") == "#111827"
    assert contrast_text("#000000") == "#ffffff"
    assert contrast_text("#0b6bcb") == "#ffffff"


def test_qss_incluye_colores_y_letra():
    ui = UiConfig(
        theme="oscuro",
        window_bg="#111827",
        chat_bg="#111827",
        accent="#ff0000",
        font_family="DejaVu Sans",
        font_size=16,
    )
    qss = ui.to_qss()
    assert "background: #111827" in qss
    assert "background: #ff0000" in qss
    assert "font-family: 'DejaVu Sans'" in qss
    assert "font-size: 16px" in qss


def test_qss_sin_familia_de_letra_no_la_impone():
    qss = UiConfig().to_qss()
    assert "font-family" not in qss
