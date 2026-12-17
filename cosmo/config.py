"""Lectura de la configuración de Cosmo (config.toml)."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# La carpeta del proyecto (donde está main.py).
BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = BASE_DIR / "config.toml"
EXAMPLE_CONFIG_PATH = BASE_DIR / "config.example.toml"

# Valores de ejemplo que NO son una llave real.
PLACEHOLDER_KEYS = {
    "",
    "PON_TU_LLAVE_AQUI",
    "TU_LLAVE_AQUI",
    "YOUR_API_KEY",
    "...",
}

PROVIDERS = ("gemini", "openai")

MSG_NO_CONFIG = (
    "No encontré el archivo config.toml. Copia config.example.toml como "
    "config.toml y escribe tu llave en api_key. Mientras tanto no puedo conversar."
)
MSG_NO_KEY = (
    "Me falta la llave de la API. Abre config.toml y escribe tu llave en "
    "api_key (en lugar de PON_TU_LLAVE_AQUI). Sin eso no puedo conversar."
)


class ConfigError(Exception):
    """Error de configuración. El mensaje está listo para mostrarle a Gabriel."""


@dataclass(frozen=True)
class BrainConfig:
    provider: str = "gemini"
    api_key: str = ""
    model: str = "gemini-2.5-flash"
    base_url: str = ""


# ---------- Colores y temas ----------

# Formatos de color aceptados: #RRGGBB, #RGB y unos pocos nombres fáciles.
_HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

NAMED_COLORS = {
    "blanco": "#ffffff",
    "white": "#ffffff",
    "negro": "#000000",
    "black": "#000000",
    "gris": "#6b7280",
    "gray": "#6b7280",
    "grey": "#6b7280",
    "rojo": "#dc2626",
    "red": "#dc2626",
    "azul": "#2563eb",
    "blue": "#2563eb",
    "celeste": "#38bdf8",
    "verde": "#16a34a",
    "green": "#16a34a",
    "amarillo": "#eab308",
    "yellow": "#eab308",
    "naranja": "#f97316",
    "orange": "#f97316",
    "morado": "#7c3aed",
    "violeta": "#7c3aed",
    "purple": "#7c3aed",
    "rosa": "#ec4899",
    "pink": "#ec4899",
}


@dataclass(frozen=True)
class Theme:
    """Colores internos de un tema."""

    window_bg: str
    chat_bg: str
    user_bubble: str
    cosmo_bubble: str
    text_color: str
    accent: str
    notice_color: str


# El tema "claro" usa los colores originales de la etapa 1.
THEMES: dict[str, Theme] = {
    "claro": Theme(
        window_bg="#f7f8fa",
        chat_bg="#ffffff",
        user_bubble="#0b6bcb",
        cosmo_bubble="#0f766e",
        text_color="#111827",
        accent="#0b6bcb",
        notice_color="#92400e",
    ),
    "oscuro": Theme(
        window_bg="#111827",
        chat_bg="#1f2937",
        user_bubble="#2563eb",
        cosmo_bubble="#0d9488",
        text_color="#f3f4f6",
        accent="#3b82f6",
        notice_color="#fbbf24",
    ),
    "neon": Theme(
        window_bg="#0d0221",
        chat_bg="#160a36",
        user_bubble="#ff2bd6",
        cosmo_bubble="#00c2d1",
        text_color="#e6f7ff",
        accent="#b026ff",
        notice_color="#fde047",
    ),
}
DEFAULT_THEME = "claro"
THEME_NAMES = tuple(THEMES)

# Colores que Gabriel puede cambiar sueltos en [ui].
UI_COLOR_KEYS = ("window_bg", "user_bubble", "cosmo_bubble", "text_color", "accent")


def _rgb(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def _to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(c))) for c in rgb))


def normalize_color(value: Any) -> str | None:
    """Devuelve el color en formato #rrggbb, o None si no es un color válido."""
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if text in NAMED_COLORS:
        return NAMED_COLORS[text]
    if not _HEX_COLOR_RE.match(text):
        return None
    if len(text) == 4:  # #RGB -> #rrggbb
        text = "#" + "".join(ch * 2 for ch in text[1:])
    return text


def mix_colors(color_a: str, color_b: str, weight_a: float) -> str:
    """Mezcla dos colores: weight_a = 1 da color_a, 0 da color_b."""
    ra, ga, ba = _rgb(color_a)
    rb, gb, bb = _rgb(color_b)
    w = max(0.0, min(1.0, weight_a))
    return _to_hex(
        (
            ra * w + rb * (1 - w),
            ga * w + gb * (1 - w),
            ba * w + bb * (1 - w),
        )
    )


def contrast_text(background: str) -> str:
    """Color de texto (claro u oscuro) que se lee bien sobre ese fondo."""
    r, g, b = _rgb(background)
    luminancia = 0.299 * r + 0.587 * g + 0.114 * b
    return "#111827" if luminancia > 150 else "#ffffff"


@dataclass(frozen=True)
class UiConfig:
    """Aspecto de la ventana. Todo opcional; los valores por defecto son los de la etapa 1."""

    theme: str = DEFAULT_THEME
    window_bg: str = "#f7f8fa"
    chat_bg: str = "#ffffff"
    user_bubble: str = "#0b6bcb"
    cosmo_bubble: str = "#0f766e"
    text_color: str = "#111827"
    accent: str = "#0b6bcb"
    notice_color: str = "#92400e"
    font_family: str = ""
    font_size: int = 14
    opacity: float = 1.0
    window_width: int = 560
    window_height: int = 640

    @property
    def muted_color(self) -> str:
        return mix_colors(self.text_color, self.chat_bg, 0.45)

    @property
    def border_color(self) -> str:
        return mix_colors(self.text_color, self.chat_bg, 0.2)

    @property
    def disabled_bg(self) -> str:
        return mix_colors(self.text_color, self.chat_bg, 0.08)

    def to_qss(self) -> str:
        """Hoja de estilos de Qt que aplica colores y letra a la ventana."""
        family = f"font-family: '{self.font_family}'; " if self.font_family else ""
        size = self.font_size
        small = max(8, size - 2)
        title_size = size + 8
        button_text = contrast_text(self.accent)
        muted = self.muted_color
        return f"""
            QMainWindow, QWidget#central {{ background: {self.window_bg}; }}
            QLabel {{ color: {self.text_color}; {family}font-size: {size}px; }}
            QLabel#title {{ color: {self.accent}; font-size: {title_size}px; font-weight: bold; }}
            QLabel#subtitle, QLabel#status {{ color: {muted}; font-size: {small}px; }}
            QTextBrowser {{
                background: {self.chat_bg};
                color: {self.text_color};
                border: 1px solid {self.border_color};
                border-radius: 10px;
                padding: 8px;
                {family}font-size: {size}px;
            }}
            QLineEdit {{
                padding: 9px 10px;
                border: 1px solid {self.border_color};
                border-radius: 10px;
                {family}font-size: {size}px;
                background: {self.chat_bg};
                color: {self.text_color};
            }}
            QLineEdit:disabled {{ background: {self.disabled_bg}; color: {muted}; }}
            QPushButton {{
                padding: 9px 18px;
                border-radius: 10px;
                background: {self.accent};
                color: {button_text};
                font-weight: bold;
                {family}font-size: {size}px;
            }}
            QPushButton:disabled {{ background: {self.disabled_bg}; color: {muted}; }}
            QPushButton#micButton, QPushButton#voiceButton {{
                padding: 8px 12px;
                border-radius: 10px;
                background: {self.chat_bg};
                color: {self.accent};
                border: 1px solid {self.accent};
                font-weight: bold;
                {family}font-size: {size}px;
            }}
            QPushButton#micButton:disabled, QPushButton#voiceButton:disabled {{
                background: {self.disabled_bg};
                color: {muted};
                border: 1px solid {self.border_color};
            }}
            QPushButton#micButton[recording="true"] {{
                background: {self.notice_color};
                color: {contrast_text(self.notice_color)};
                border: 1px solid {self.notice_color};
            }}
            QPushButton#voiceButton:checked {{
                background: {self.accent};
                color: {button_text};
            }}
        """


# ---------- Voz (etapa 2) ----------

DEFAULT_VOICE_HOTKEY = "ctrl+alt+v"
WHISPER_MODELS = (
    "tiny",
    "base",
    "small",
    "medium",
    "large-v3",
    "large-v2",
    "large-v1",
    "large-v3-turbo",
    "turbo",
    "tiny.en",
    "base.en",
    "small.en",
    "medium.en",
)
WHISPER_DEVICES = ("cpu", "cuda", "auto")
WHISPER_COMPUTE_TYPES = ("int8", "int8_float16", "int16", "float16", "float32", "default")


@dataclass(frozen=True)
class VoiceConfig:
    """Voz de Cosmo: micrófono (faster-whisper) y voz de salida (Piper). Todo local."""

    enabled: bool = True
    input_enabled: bool = True
    output_enabled: bool = True
    hotkey: str = DEFAULT_VOICE_HOTKEY
    whisper_model: str = "base"
    whisper_models_dir: str = "models/whisper"
    whisper_language: str = "es"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    piper_voice: str = "models/piper/es_MX-claude-high.onnx"
    piper_speed: float = 1.0


# ---------- Memoria (etapa 3) ----------

DEFAULT_MEMORY_PATH = "~/.local/share/cosmo/memory.json"


@dataclass(frozen=True)
class MemoryConfig:
    """Memoria local de Cosmo: datos importantes y conversación reciente."""

    enabled: bool = True
    path: str = DEFAULT_MEMORY_PATH
    max_facts: int = 40
    max_context_chars: int = 1200
    conversation_messages: int = 20


# ---------- Manos (etapa 4) ----------

# Programas permitidos por defecto, con los comandos reales de Linux Mint.
# Se pueden cambiar en [hands.apps] de config.toml.
DEFAULT_HANDS_APPS: dict[str, str] = {
    "calculadora": "gnome-calculator",
    "navegador": "firefox",
    "musica": "rhythmbox",
    "editor": "xed",
}
DEFAULT_HANDS_SEARCH_DIRS = ("~",)


@dataclass(frozen=True)
class HandsConfig:
    """Manos de Cosmo (etapa 4): abrir programas permitidos y buscar archivos."""

    enabled: bool = True
    confirm: bool = True
    apps: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_HANDS_APPS))
    search_dirs: tuple[str, ...] = DEFAULT_HANDS_SEARCH_DIRS
    max_results: int = 10
    search_timeout: float = 4.0


@dataclass(frozen=True)
class AppConfig:
    brain: BrainConfig = field(default_factory=BrainConfig)
    hotkey: str = "ctrl+space"
    config_path: Path = DEFAULT_CONFIG_PATH
    ui: UiConfig = field(default_factory=UiConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    hands: HandsConfig = field(default_factory=HandsConfig)
    # Avisos de valores inválidos en [ui], [voice], [memory] o [hands]: la app
    # sigue con los valores por defecto.
    warnings: tuple[str, ...] = ()


def key_is_missing(api_key: str) -> bool:
    """True si la llave está vacía o todavía es el texto de ejemplo."""
    return api_key.strip() in PLACEHOLDER_KEYS


# ---------- Validación de [ui] ----------


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip().replace(",", "."))
        except ValueError:
            return None
    return None


def _parse_ui(ui_section: Any) -> tuple[UiConfig, list[str]]:
    """Arma UiConfig desde [ui] y devuelve (configuración, avisos en español).

    Nunca lanza error por un valor inválido: usa el valor del tema o el de
    por defecto y deja un aviso claro.
    """
    warnings: list[str] = []
    if ui_section is None:
        ui_section = {}
    if not isinstance(ui_section, dict):
        warnings.append(
            "La sección [ui] de config.toml no tiene el formato esperado. "
            'Revisa que las opciones estén debajo de [ui]. Se usará el tema "claro".'
        )
        ui_section = {}

    # --- Tema ---
    theme_name = DEFAULT_THEME
    if "theme" in ui_section:
        raw_theme = ui_section["theme"]
        candidate = str(raw_theme).strip().lower()
        if candidate in THEMES:
            theme_name = candidate
        else:
            opciones = ", ".join(f'"{name}"' for name in THEME_NAMES)
            warnings.append(
                f'El tema "{raw_theme}" no existe. En [ui] usa theme = {opciones}. '
                f'Se usará el tema "{DEFAULT_THEME}".'
            )
    palette = THEMES[theme_name]
    colors = {
        "window_bg": palette.window_bg,
        "user_bubble": palette.user_bubble,
        "cosmo_bubble": palette.cosmo_bubble,
        "text_color": palette.text_color,
        "accent": palette.accent,
    }
    user_window_bg: str | None = None
    for key in UI_COLOR_KEYS:
        if key not in ui_section:
            continue
        raw = ui_section[key]
        color = normalize_color(raw)
        if color is None:
            warnings.append(
                f'El color de "{key}" no es válido: "{raw}". '
                'Usa un código como "#1f2937" (formato #RRGGBB) o un nombre '
                'como "azul", "verde" o "morado". '
                f'Se usará {colors[key]}.'
            )
            continue
        colors[key] = color
        if key == "window_bg":
            user_window_bg = color

    # Si Gabriel cambia el fondo de la ventana, el área del chat usa ese mismo
    # color para que todo combine. Si no, se usa el fondo propio del tema.
    chat_bg = user_window_bg if user_window_bg is not None else palette.chat_bg

    # --- Letra ---
    font_family = ""
    if "font_family" in ui_section:
        raw_family = ui_section["font_family"]
        family = raw_family.strip() if isinstance(raw_family, str) else ""
        if not isinstance(raw_family, str) or len(family) > 80 or any(
            ch in family for ch in ';"\'{}<>\\'
        ):
            warnings.append(
                f'La letra "{raw_family}" de "font_family" no es válida. '
                'Escribe solo el nombre de la letra, por ejemplo "DejaVu Sans" '
                'o "Ubuntu". Se usará la letra del sistema.'
            )
        else:
            font_family = family

    font_size = 14
    if "font_size" in ui_section:
        raw_size = ui_section["font_size"]
        parsed_size = _as_int(raw_size)
        if parsed_size is None or not (8 <= parsed_size <= 40):
            warnings.append(
                f'El tamaño de letra "{raw_size}" de "font_size" no es válido. '
                'Usa un número entero entre 8 y 40 (por ejemplo 14). '
                'Se usará 14.'
            )
        else:
            font_size = parsed_size

    # --- Transparencia ---
    opacity = 1.0
    if "opacity" in ui_section:
        raw_opacity = ui_section["opacity"]
        parsed_opacity = _as_float(raw_opacity)
        if parsed_opacity is None or not (0.3 <= parsed_opacity <= 1.0):
            warnings.append(
                f'La transparencia "{raw_opacity}" de "opacity" no es válida. '
                'Usa un número entre 0.3 (muy transparente) y 1.0 (sin '
                'transparencia), por ejemplo 0.9. Se usará 1.0.'
            )
        else:
            opacity = round(parsed_opacity, 2)

    # --- Tamaño inicial de la ventana ---
    width, height = 560, 640
    for key, default in (("window_width", 560), ("window_height", 640)):
        if key not in ui_section:
            continue
        raw = ui_section[key]
        parsed = _as_int(raw)
        if parsed is None or not (300 <= parsed <= 4000):
            warnings.append(
                f'El tamaño "{raw}" de "{key}" no es válido. '
                'Usa un número entero de píxeles entre 300 y 4000 '
                f'(por ejemplo {default}). Se usará {default}.'
            )
            continue
        if key == "window_width":
            width = parsed
        else:
            height = parsed

    ui = UiConfig(
        theme=theme_name,
        window_bg=colors["window_bg"],
        chat_bg=chat_bg,
        user_bubble=colors["user_bubble"],
        cosmo_bubble=colors["cosmo_bubble"],
        text_color=colors["text_color"],
        accent=colors["accent"],
        notice_color=palette.notice_color,
        font_family=font_family,
        font_size=font_size,
        opacity=opacity,
        window_width=width,
        window_height=height,
    )
    return ui, warnings


# ---------- Validación de [voice] ----------


def _parse_bool(value: Any) -> bool | None:
    """Acepta true/false y también "si"/"no", "true"/"false", 1/0."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "si", "sí", "yes", "1", "on"):
            return True
        if text in ("false", "no", "0", "off"):
            return False
    return None


def _parse_voice(voice_section: Any) -> tuple[VoiceConfig, list[str]]:
    """Arma VoiceConfig desde [voice] y devuelve (configuración, avisos en español).

    Nunca lanza error: si un valor no sirve, usa el valor por defecto y deja un
    aviso claro para Gabriel.
    """
    warnings: list[str] = []
    if voice_section is None:
        voice_section = {}
    if not isinstance(voice_section, dict):
        warnings.append(
            "La sección [voice] de config.toml no tiene el formato esperado. "
            "Revisa que las opciones estén debajo de [voice]. Se usarán los valores por defecto."
        )
        voice_section = {}

    defaults = VoiceConfig()

    def read_bool(key: str, default: bool) -> bool:
        if key not in voice_section:
            return default
        parsed = _parse_bool(voice_section[key])
        if parsed is None:
            warnings.append(
                f'El valor "{voice_section[key]}" de "{key}" en [voice] no es válido. '
                f'Usa true o false (por ejemplo {key} = {"true" if default else "false"}). '
                f'Se usará {"true" if default else "false"}.'
            )
            return default
        return parsed

    def read_text(key: str, default: str, *, allow_empty: bool = False) -> str:
        if key not in voice_section:
            return default
        raw = voice_section[key]
        if not isinstance(raw, str):
            warnings.append(
                f'El valor "{raw}" de "{key}" en [voice] no es válido. '
                f'Escribe un texto entre comillas (por ejemplo "{default}"). Se usará "{default}".'
            )
            return default
        text = raw.strip()
        if not text and not allow_empty:
            warnings.append(
                f'"{key}" está vacío en [voice]. Escribe un valor (por ejemplo "{default}"). '
                f'Se usará "{default}".'
            )
            return default
        return text

    enabled = read_bool("enabled", defaults.enabled)
    input_enabled = read_bool("input_enabled", defaults.input_enabled)
    output_enabled = read_bool("output_enabled", defaults.output_enabled)
    hotkey = read_text("hotkey", defaults.hotkey, allow_empty=True)

    whisper_model = read_text("whisper_model", defaults.whisper_model)
    whisper_models_dir = read_text("whisper_models_dir", defaults.whisper_models_dir)
    whisper_language = read_text("whisper_language", defaults.whisper_language)

    whisper_device = read_text("whisper_device", defaults.whisper_device).lower()
    if whisper_device not in WHISPER_DEVICES:
        warnings.append(
            f'El valor "{whisper_device}" de "whisper_device" en [voice] no es válido. '
            'Usa "cpu" (recomendado), "cuda" o "auto". Se usará "cpu".'
        )
        whisper_device = defaults.whisper_device

    whisper_compute_type = read_text("whisper_compute_type", defaults.whisper_compute_type).lower()
    if whisper_compute_type not in WHISPER_COMPUTE_TYPES:
        opciones = ", ".join(f'"{t}"' for t in WHISPER_COMPUTE_TYPES)
        warnings.append(
            f'El valor "{whisper_compute_type}" de "whisper_compute_type" en [voice] no es válido. '
            f'Usa uno de: {opciones}. Se usará "int8".'
        )
        whisper_compute_type = defaults.whisper_compute_type

    piper_voice = read_text("piper_voice", defaults.piper_voice)

    piper_speed = defaults.piper_speed
    if "piper_speed" in voice_section:
        raw_speed = voice_section["piper_speed"]
        parsed_speed = _as_float(raw_speed)
        if parsed_speed is None or not (0.5 <= parsed_speed <= 2.0):
            warnings.append(
                f'La velocidad "{raw_speed}" de "piper_speed" en [voice] no es válida. '
                'Usa un número entre 0.5 (más lento) y 2.0 (más rápido), por ejemplo 1.0. '
                'Se usará 1.0.'
            )
        else:
            piper_speed = round(parsed_speed, 2)

    voice = VoiceConfig(
        enabled=enabled,
        input_enabled=input_enabled,
        output_enabled=output_enabled,
        hotkey=hotkey,
        whisper_model=whisper_model,
        whisper_models_dir=whisper_models_dir,
        whisper_language=whisper_language,
        whisper_device=whisper_device,
        whisper_compute_type=whisper_compute_type,
        piper_voice=piper_voice,
        piper_speed=piper_speed,
    )
    return voice, warnings


def _parse_memory(memory_section: Any) -> tuple[MemoryConfig, list[str]]:
    """Arma MemoryConfig desde [memory] y devuelve (configuración, avisos en español).

    Nunca lanza error: si un valor no sirve, usa el valor por defecto y deja un
    aviso claro para Gabriel.
    """
    warnings: list[str] = []
    if memory_section is None:
        memory_section = {}
    if not isinstance(memory_section, dict):
        warnings.append(
            "La sección [memory] de config.toml no tiene el formato esperado. "
            "Revisa que las opciones estén debajo de [memory]. Se usarán los valores por defecto."
        )
        memory_section = {}

    defaults = MemoryConfig()

    enabled = defaults.enabled
    if "enabled" in memory_section:
        raw_enabled = memory_section["enabled"]
        parsed = _parse_bool(raw_enabled)
        if parsed is None:
            warnings.append(
                f'El valor "{raw_enabled}" de "enabled" en [memory] no es válido. '
                'Usa true o false (por ejemplo enabled = true). Se usará true.'
            )
        else:
            enabled = parsed

    path = defaults.path
    if "path" in memory_section:
        raw_path = memory_section["path"]
        if not isinstance(raw_path, str):
            warnings.append(
                f'La ruta "{raw_path}" de "path" en [memory] no es válida. '
                f'Escribe una ruta entre comillas (por ejemplo "{defaults.path}"). '
                f'Se usará "{defaults.path}".'
            )
        elif not raw_path.strip():
            warnings.append(
                '"path" está vacío en [memory]. Escribe una ruta (por ejemplo '
                f'"{defaults.path}"). Se usará "{defaults.path}".'
            )
        else:
            path = raw_path.strip()

    def read_int(key: str, default: int, minimum: int, maximum: int) -> int:
        if key not in memory_section:
            return default
        raw = memory_section[key]
        parsed = _as_int(raw)
        if parsed is None or not (minimum <= parsed <= maximum):
            warnings.append(
                f'El valor "{raw}" de "{key}" en [memory] no es válido. '
                f'Usa un número entero entre {minimum} y {maximum} '
                f'(por ejemplo {default}). Se usará {default}.'
            )
            return default
        return parsed

    max_facts = read_int("max_facts", defaults.max_facts, 1, 500)
    max_context_chars = read_int("max_context_chars", defaults.max_context_chars, 100, 8000)
    conversation_messages = read_int(
        "conversation_messages", defaults.conversation_messages, 0, 200
    )

    memory = MemoryConfig(
        enabled=enabled,
        path=path,
        max_facts=max_facts,
        max_context_chars=max_context_chars,
        conversation_messages=conversation_messages,
    )
    return memory, warnings


def _parse_hands(hands_section: Any) -> tuple[HandsConfig, list[str]]:
    """Arma HandsConfig desde [hands] y devuelve (configuración, avisos en español).

    Nunca lanza error: si un valor no sirve, usa el valor por defecto y deja un
    aviso claro para Gabriel.
    """
    from .hands import split_command  # import local para evitar ciclos

    warnings: list[str] = []
    if hands_section is None:
        hands_section = {}
    if not isinstance(hands_section, dict):
        warnings.append(
            "La sección [hands] de config.toml no tiene el formato esperado. "
            "Revisa que las opciones estén debajo de [hands]. Se usarán los valores por defecto."
        )
        hands_section = {}

    defaults = HandsConfig()

    def read_bool(key: str, default: bool) -> bool:
        if key not in hands_section:
            return default
        raw = hands_section[key]
        parsed = _parse_bool(raw)
        if parsed is None:
            warnings.append(
                f'El valor "{raw}" de "{key}" en [hands] no es válido. '
                f'Usa true o false (por ejemplo {key} = {"true" if default else "false"}). '
                f'Se usará {"true" if default else "false"}.'
            )
            return default
        return parsed

    enabled = read_bool("enabled", defaults.enabled)
    confirm = read_bool("confirm", defaults.confirm)

    # --- Programas permitidos: [hands.apps] ---
    apps: dict[str, str] = dict(defaults.apps)
    if "apps" in hands_section:
        raw_apps = hands_section["apps"]
        if not isinstance(raw_apps, dict):
            warnings.append(
                'La opción "apps" de [hands] no es una tabla de programas. '
                'Escríbela como una sección [hands.apps] con líneas tipo '
                'calculadora = "gnome-calculator". Se usarán los programas por defecto.'
            )
        elif not raw_apps:
            warnings.append(
                "La sección [hands.apps] está vacía. Se usarán los programas por defecto "
                "(calculadora, navegador, musica y editor)."
            )
        else:
            parsed_apps: dict[str, str] = {}
            for raw_name, raw_command in raw_apps.items():
                name = str(raw_name).strip().lower()
                if not name or not isinstance(raw_command, str) or not raw_command.strip():
                    warnings.append(
                        f'El programa "{raw_name}" de [hands.apps] no es válido: escribe '
                        'nombre = "comando", por ejemplo calculadora = "gnome-calculator". '
                        "Se ignorará."
                    )
                    continue
                if split_command(raw_command) is None:
                    warnings.append(
                        f'El comando de "{name}" en [hands.apps] no es válido: "{raw_command}". '
                        'Escribe solo el programa y sus argumentos, sin ; | & > < ni $. '
                        "Se ignorará."
                    )
                    continue
                parsed_apps[name] = raw_command.strip()
            if parsed_apps:
                apps = parsed_apps
            else:
                warnings.append(
                    "No hay ningún programa válido en [hands.apps]. Se usarán los programas "
                    "por defecto (calculadora, navegador, musica y editor)."
                )

    # --- Carpetas de búsqueda ---
    search_dirs: tuple[str, ...] = defaults.search_dirs
    if "search_dirs" in hands_section:
        raw_dirs = hands_section["search_dirs"]
        if isinstance(raw_dirs, str):
            warnings.append(
                'La opción "search_dirs" en [hands] debe ser una lista de carpetas entre '
                'corchetes, por ejemplo search_dirs = ["~", "~/Descargas"]. '
                'Se usará la carpeta personal ("~").'
            )
        elif not isinstance(raw_dirs, list):
            warnings.append(
                'La opción "search_dirs" en [hands] no es válida. '
                'Usa una lista como search_dirs = ["~"]. Se usará la carpeta personal ("~").'
            )
        else:
            clean_dirs: list[str] = []
            for item in raw_dirs:
                if not isinstance(item, str) or not item.strip():
                    warnings.append(
                        f'La carpeta "{item}" de "search_dirs" en [hands] no es válida. '
                        "Se ignorará."
                    )
                    continue
                clean_dirs.append(item.strip())
            if clean_dirs:
                search_dirs = tuple(clean_dirs)
            else:
                warnings.append(
                    'No hay carpetas válidas en "search_dirs" de [hands]. '
                    'Se usará la carpeta personal ("~").'
                )

    max_results = defaults.max_results
    if "max_results" in hands_section:
        raw_max = hands_section["max_results"]
        parsed_max = _as_int(raw_max)
        if parsed_max is None or not (1 <= parsed_max <= 50):
            warnings.append(
                f'El valor "{raw_max}" de "max_results" en [hands] no es válido. '
                'Usa un número entero entre 1 y 50 (por ejemplo 10). Se usará 10.'
            )
        else:
            max_results = parsed_max

    search_timeout = defaults.search_timeout
    if "search_timeout" in hands_section:
        raw_timeout = hands_section["search_timeout"]
        parsed_timeout = _as_float(raw_timeout)
        if parsed_timeout is None or not (0.5 <= parsed_timeout <= 30.0):
            warnings.append(
                f'El valor "{raw_timeout}" de "search_timeout" en [hands] no es válido. '
                'Usa un número entre 0.5 y 30 segundos (por ejemplo 4). Se usarán 4.0.'
            )
        else:
            search_timeout = round(parsed_timeout, 2)

    hands = HandsConfig(
        enabled=enabled,
        confirm=confirm,
        apps=apps,
        search_dirs=search_dirs,
        max_results=max_results,
        search_timeout=search_timeout,
    )
    return hands, warnings


def load_config(path: Path | str | None = None) -> AppConfig:
    """Lee config.toml y devuelve la configuración.

    Lanza ConfigError con un mensaje claro en español si el archivo no existe,
    no se puede leer o tiene datos inválidos en [brain] o [app].
    Los valores inválidos en [ui], [voice], [memory] o [hands] no lanzan error:
    se usa el valor por defecto y el aviso queda en AppConfig.warnings.
    """
    config_path = Path(path) if path is not None else DEFAULT_CONFIG_PATH

    if not config_path.exists():
        raise ConfigError(MSG_NO_CONFIG)

    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(
            f"El archivo {config_path.name} tiene un error de formato: {exc}. "
            "Revisa las comillas y los signos igual."
        ) from exc
    except OSError as exc:
        raise ConfigError(f"No pude leer {config_path.name}: {exc}") from exc

    app_section = data.get("app") or {}
    brain_section = data.get("brain") or {}
    if not isinstance(app_section, dict) or not isinstance(brain_section, dict):
        raise ConfigError(
            f"El archivo {config_path.name} no tiene el formato esperado. "
            "Usa config.example.toml como guía."
        )

    provider = str(brain_section.get("provider") or "gemini").strip().lower()
    if provider not in PROVIDERS:
        opciones = " o ".join(f'"{p}"' for p in PROVIDERS)
        raise ConfigError(
            f'El proveedor "{provider}" no existe. En config.toml usa {opciones}.'
        )

    default_model = "gemini-2.5-flash" if provider == "gemini" else ""
    model = str(brain_section.get("model") or default_model).strip()
    if not model:
        raise ConfigError(
            'Falta el modelo. Escribe model = "..." en config.toml '
            f'(por ejemplo, para {provider}).'
        )

    brain = BrainConfig(
        provider=provider,
        api_key=str(brain_section.get("api_key") or "").strip(),
        model=model,
        base_url=str(brain_section.get("base_url") or "").strip(),
    )
    hotkey = str(app_section.get("hotkey") or "ctrl+space").strip() or "ctrl+space"

    ui, warnings = _parse_ui(data.get("ui"))
    voice, voice_warnings = _parse_voice(data.get("voice"))
    memory, memory_warnings = _parse_memory(data.get("memory"))
    hands, hands_warnings = _parse_hands(data.get("hands"))
    return AppConfig(
        brain=brain,
        hotkey=hotkey,
        config_path=config_path,
        ui=ui,
        voice=voice,
        memory=memory,
        hands=hands,
        warnings=tuple(warnings + voice_warnings + memory_warnings + hands_warnings),
    )
