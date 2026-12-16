"""Lectura de la configuración de Cosmo (config.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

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


@dataclass(frozen=True)
class AppConfig:
    brain: BrainConfig = field(default_factory=BrainConfig)
    hotkey: str = "ctrl+space"
    config_path: Path = DEFAULT_CONFIG_PATH


def key_is_missing(api_key: str) -> bool:
    """True si la llave está vacía o todavía es el texto de ejemplo."""
    return api_key.strip() in PLACEHOLDER_KEYS


def load_config(path: Path | str | None = None) -> AppConfig:
    """Lee config.toml y devuelve la configuración.

    Lanza ConfigError con un mensaje claro en español si el archivo no existe,
    no se puede leer o tiene datos inválidos.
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
    return AppConfig(brain=brain, hotkey=hotkey, config_path=config_path)
