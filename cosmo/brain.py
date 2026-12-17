"""El cerebro de Cosmo: conversa con una API de IA y entrega la respuesta por pedazos.

Proveedores:
- "gemini": Google Gemini (plan gratuito) con el paquete google-genai.
- "openai": cualquier servicio compatible con OpenAI (Groq, DeepSeek, Ollama...).

La llave y el proveedor salen de config.toml (ver cosmo/config.py).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator, Protocol

from .config import MSG_NO_KEY, BrainConfig, ConfigError, key_is_missing
from .persona import SYSTEM_PROMPT

MSG_INVALID_KEY = (
    "La API rechazó la llave. Revisa que esté copiada completa en config.toml (api_key) "
    "y que sea del proveedor correcto."
)
MSG_RATE_LIMIT = (
    "Me pasé del límite gratuito por ahora. Espera un momento y vuelve a intentar."
)
MSG_NETWORK = (
    "No pude conectarme con el cerebro. Revisa tu conexión a internet e intenta otra vez."
)


@dataclass(frozen=True)
class Message:
    role: str  # "user" o "assistant"
    text: str


class BrainError(Exception):
    """Fallo del cerebro. El mensaje está listo para mostrarle a Gabriel."""


class Brain(Protocol):
    def stream(self, messages: list[Message]) -> Iterator[str]:
        """Entrega la respuesta en pedazos de texto, en orden."""
        ...


def friendly_error(exc: Exception) -> str:
    """Convierte un error de la API en un mensaje claro en español."""
    status = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    name = type(exc).__name__.lower()
    text = str(exc).lower()

    if status in (401, 403) or "api key" in text or "api_key" in text or "unauthorized" in text:
        return MSG_INVALID_KEY
    if status == 429 or "quota" in text or "rate limit" in text or "resource_exhausted" in text:
        return MSG_RATE_LIMIT
    if (
        "connect" in name
        or "timeout" in name
        or "connection" in text
        or "timed out" in text
        or "getaddrinfo" in text
        or "network" in text
    ):
        return MSG_NETWORK
    return f"El cerebro falló: {exc}"


class GeminiBrain:
    """Cerebro con Google Gemini (google-genai)."""

    def __init__(self, api_key: str, model: str, client=None):
        if client is None:
            from google import genai

            client = genai.Client(api_key=api_key)
        self._client = client
        self._model = model
        self._memory = ""
        self._hands = ""

    def set_memory(self, memory: str) -> None:
        """Agrega (o quita, con "") el bloque corto de recuerdos a la personalidad."""
        self._memory = (memory or "").strip()

    def set_hands(self, hands: str) -> None:
        """Agrega (o quita, con "") la lista de herramientas permitidas al cerebro."""
        self._hands = (hands or "").strip()

    def _system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT
        if self._memory:
            prompt = f"{prompt}\n{self._memory}"
        if self._hands:
            prompt = f"{prompt}\n{self._hands}"
        return prompt

    def stream(self, messages: list[Message]) -> Iterator[str]:
        from google.genai import types

        contents = []
        for message in messages:
            role = "user" if message.role == "user" else "model"
            part = types.Part(text=message.text)
            contents.append(types.Content(role=role, parts=[part]))

        config = types.GenerateContentConfig(
            system_instruction=self._system_prompt(),
            temperature=0.7,
        )

        try:
            stream = self._client.models.generate_content_stream(
                model=self._model,
                contents=contents,
                config=config,
            )
            for chunk in stream:
                text = getattr(chunk, "text", None)
                if text:
                    yield text
        except BrainError:
            raise
        except Exception as exc:  # Errores del SDK o de la red
            raise BrainError(friendly_error(exc)) from exc


class OpenAICompatibleBrain:
    """Cerebro con cualquier API compatible con OpenAI (Groq, DeepSeek, Ollama...)."""

    def __init__(self, api_key: str, model: str, base_url: str = "", client=None):
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key, base_url=base_url or None)
        self._client = client
        self._model = model
        self._memory = ""
        self._hands = ""

    def set_memory(self, memory: str) -> None:
        """Agrega (o quita, con "") el bloque corto de recuerdos a la personalidad."""
        self._memory = (memory or "").strip()

    def set_hands(self, hands: str) -> None:
        """Agrega (o quita, con "") la lista de herramientas permitidas al cerebro."""
        self._hands = (hands or "").strip()

    def _system_prompt(self) -> str:
        prompt = SYSTEM_PROMPT
        if self._memory:
            prompt = f"{prompt}\n{self._memory}"
        if self._hands:
            prompt = f"{prompt}\n{self._hands}"
        return prompt

    def stream(self, messages: list[Message]) -> Iterator[str]:
        payload = [{"role": "system", "content": self._system_prompt()}]
        for message in messages:
            role = "user" if message.role == "user" else "assistant"
            payload.append({"role": role, "content": message.text})

        try:
            stream = self._client.chat.completions.create(
                model=self._model,
                messages=payload,
                stream=True,
            )
            for chunk in stream:
                choices = getattr(chunk, "choices", None) or []
                if not choices:
                    continue
                delta = getattr(choices[0], "delta", None)
                text = getattr(delta, "content", None) if delta is not None else None
                if text:
                    yield text
        except BrainError:
            raise
        except Exception as exc:  # Errores del SDK o de la red
            raise BrainError(friendly_error(exc)) from exc


def create_brain(config: BrainConfig) -> Brain:
    """Crea el cerebro según config.toml. Lanza ConfigError si falta la llave."""
    if key_is_missing(config.api_key):
        raise ConfigError(MSG_NO_KEY)

    if config.provider == "gemini":
        return GeminiBrain(api_key=config.api_key, model=config.model)
    if config.provider == "openai":
        if not config.model:
            raise ConfigError(
                'Falta el modelo. Escribe model = "..." en config.toml para tu proveedor.'
            )
        return OpenAICompatibleBrain(
            api_key=config.api_key,
            model=config.model,
            base_url=config.base_url,
        )
    raise ConfigError(f'El proveedor "{config.provider}" no existe.')
