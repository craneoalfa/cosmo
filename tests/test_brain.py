"""Pruebas del cerebro: Gemini, proveedor compatible con OpenAI y mensajes de error.

Se usa un servidor local falso que habla como las API reales, para probar los
SDK de verdad (google-genai y openai) sin gastar ni necesitar una llave real.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from cosmo.brain import (
    MSG_INVALID_KEY,
    MSG_NETWORK,
    MSG_RATE_LIMIT,
    BrainError,
    GeminiBrain,
    Message,
    OpenAICompatibleBrain,
    create_brain,
    friendly_error,
)
from cosmo.config import MSG_NO_KEY, BrainConfig, ConfigError


@pytest.fixture(scope="module")
def qapp():
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError as exc:  # Falta PySide6 o librerías del sistema (libGL, etc.)
        pytest.skip(f"La interfaz gráfica no está disponible aquí: {exc}")
    return QApplication.instance() or QApplication([])


# ---------------------------------------------------------------------------
# Servidor falso
# ---------------------------------------------------------------------------


class FakeAPIServer:
    """Servidor HTTP local que responde como Gemini o como OpenAI."""

    def __init__(self):
        self.requests: list[dict] = []
        self.status = 200
        self.events: list[str] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # silencio en las pruebas
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                except Exception:
                    body = {}
                outer.requests.append(
                    {"path": self.path, "headers": dict(self.headers), "body": body}
                )
                if outer.status != 200:
                    self.send_response(outer.status)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    code = outer.status
                    status_name = {401: "UNAUTHENTICATED", 429: "RESOURCE_EXHAUSTED"}.get(
                        code, "ERROR"
                    )
                    payload = {
                        "error": {
                            "code": code,
                            "message": "API key not valid"
                            if code == 401
                            else "Resource has been exhausted (quota)",
                            "status": status_name,
                        }
                    }
                    # OpenAI usa otro formato de error
                    payload["error"]["type"] = "insufficient_quota" if code == 429 else "invalid_request_error"
                    self.wfile.write(json.dumps(payload).encode("utf-8"))
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for event in outer.events:
                    self.wfile.write(f"data: {event}\n\n".encode("utf-8"))
                    self.wfile.flush()

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def gemini_event(text: str) -> str:
    return json.dumps(
        {
            "candidates": [
                {"content": {"role": "model", "parts": [{"text": text}]}, "index": 0}
            ]
        }
    )


def openai_event(text: str) -> str:
    return json.dumps(
        {
            "id": "chatcmpl-1",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": "modelo-de-prueba",
            "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}],
        }
    )


@pytest.fixture
def fake_server():
    server = FakeAPIServer()
    yield server
    server.close()


# ---------------------------------------------------------------------------
# Gemini con el SDK real contra el servidor local
# ---------------------------------------------------------------------------


def test_gemini_streaming_con_sdk_real(fake_server):
    from google import genai
    from google.genai import types

    fake_server.events = [gemini_event("Hola, "), gemini_event("parcero.")]
    client = genai.Client(
        api_key="llave-de-prueba",
        http_options=types.HttpOptions(base_url=f"http://127.0.0.1:{fake_server.port}"),
    )
    brain = GeminiBrain(api_key="llave-de-prueba", model="gemini-2.5-flash", client=client)

    history = [
        Message("user", "hola"),
        Message("assistant", "¡Hola! ¿Qué más?"),
        Message("user", "cuéntame algo"),
    ]
    pieces = list(brain.stream(history))
    assert pieces == ["Hola, ", "parcero."]

    assert len(fake_server.requests) == 1
    req = fake_server.requests[0]
    assert "gemini-2.5-flash" in req["path"]
    assert "streamGenerateContent" in req["path"]
    body = req["body"]
    # El historial va con los roles que entiende Gemini: user / model.
    assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
    assert body["contents"][0]["parts"][0]["text"] == "hola"
    # La personalidad de Cosmo viaja como instrucción de sistema.
    system_text = json.dumps(
        body.get("systemInstruction", body.get("system_instruction", {})), ensure_ascii=False
    )
    assert "Gabriel" in system_text
    assert "Bogotá" in system_text
    assert "español de Colombia" in system_text
    # La llave viaja en el encabezado, no en la URL.
    headers = {k.lower(): v for k, v in req["headers"].items()}
    assert headers.get("x-goog-api-key") == "llave-de-prueba"


def test_gemini_llave_invalida_mensaje_claro(fake_server):
    from google import genai
    from google.genai import types

    fake_server.status = 401
    client = genai.Client(
        api_key="llave-mala",
        http_options=types.HttpOptions(base_url=f"http://127.0.0.1:{fake_server.port}"),
    )
    brain = GeminiBrain(api_key="llave-mala", model="gemini-2.5-flash", client=client)
    with pytest.raises(BrainError) as excinfo:
        list(brain.stream([Message("user", "hola")]))
    assert str(excinfo.value) == MSG_INVALID_KEY


def test_gemini_limite_gratuito_mensaje_claro(fake_server):
    from google import genai
    from google.genai import types

    fake_server.status = 429
    client = genai.Client(
        api_key="llave-de-prueba",
        http_options=types.HttpOptions(base_url=f"http://127.0.0.1:{fake_server.port}"),
    )
    brain = GeminiBrain(api_key="llave-de-prueba", model="gemini-2.5-flash", client=client)
    with pytest.raises(BrainError) as excinfo:
        list(brain.stream([Message("user", "hola")]))
    assert str(excinfo.value) == MSG_RATE_LIMIT


# ---------------------------------------------------------------------------
# Proveedor compatible con OpenAI, también con el SDK real
# ---------------------------------------------------------------------------


def test_openai_compatible_streaming_con_sdk_real(fake_server):
    fake_server.events = [openai_event("Listo, "), openai_event("ya voy.")]
    brain = OpenAICompatibleBrain(
        api_key="llave-de-prueba",
        model="modelo-de-prueba",
        base_url=f"http://127.0.0.1:{fake_server.port}/v1",
    )
    pieces = list(
        brain.stream([Message("user", "hola"), Message("assistant", "¿qué más?"), Message("user", "hazme caso")])
    )
    assert pieces == ["Listo, ", "ya voy."]

    req = fake_server.requests[0]
    assert req["path"].endswith("/chat/completions")
    body = req["body"]
    assert body["stream"] is True
    assert body["model"] == "modelo-de-prueba"
    assert [m["role"] for m in body["messages"]] == ["system", "user", "assistant", "user"]
    assert "Gabriel" in body["messages"][0]["content"]
    headers = {k.lower(): v for k, v in req["headers"].items()}
    assert headers.get("authorization") == "Bearer llave-de-prueba"


# ---------------------------------------------------------------------------
# Clientes falsos (sin red) y errores
# ---------------------------------------------------------------------------


class _FakeModels:
    def __init__(self, chunks, error=None):
        self.chunks = chunks
        self.error = error
        self.calls = []

    def generate_content_stream(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return iter(self.chunks)


def test_gemini_con_cliente_falso_ignora_fragmentos_vacios():
    models = _FakeModels([SimpleNamespace(text="Ho"), SimpleNamespace(text=None), SimpleNamespace(text="la")])
    brain = GeminiBrain(api_key="x", model="gemini-2.5-flash", client=SimpleNamespace(models=models))
    assert list(brain.stream([Message("user", "saluda")])) == ["Ho", "la"]
    call = models.calls[0]
    assert call["model"] == "gemini-2.5-flash"
    assert call["contents"][0].role == "user"
    assert call["config"].system_instruction


def test_gemini_error_de_red():
    models = _FakeModels([], error=ConnectionError("getaddrinfo failed"))
    brain = GeminiBrain(api_key="x", model="m", client=SimpleNamespace(models=models))
    with pytest.raises(BrainError) as excinfo:
        list(brain.stream([Message("user", "hola")]))
    assert str(excinfo.value) == MSG_NETWORK


def test_openai_con_cliente_falso():
    chunks = [
        SimpleNamespace(choices=[]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=None))]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Cha"))]),
        SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="o"))]),
    ]

    class _Completions:
        def __init__(self):
            self.kwargs = None

        def create(self, **kwargs):
            self.kwargs = kwargs
            return iter(chunks)

    completions = _Completions()
    client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    brain = OpenAICompatibleBrain(api_key="x", model="m", client=client)
    assert list(brain.stream([Message("user", "hola")])) == ["Cha", "o"]
    assert completions.kwargs["model"] == "m"
    assert completions.kwargs["stream"] is True


@pytest.mark.parametrize(
    "exc, esperado",
    [
        (SimpleNamespace(code=403), MSG_INVALID_KEY),
        (SimpleNamespace(code=429), MSG_RATE_LIMIT),
        (TimeoutError("timed out"), MSG_NETWORK),
    ],
)
def test_friendly_error(exc, esperado):
    error = exc if isinstance(exc, Exception) else Exception("falla")
    if not isinstance(exc, Exception):
        error.code = exc.code
    assert friendly_error(error) == esperado


def test_friendly_error_generico():
    assert "El cerebro falló" in friendly_error(ValueError("algo raro"))


# ---------------------------------------------------------------------------
# create_brain
# ---------------------------------------------------------------------------


def test_create_brain_sin_llave():
    for key in ("", "PON_TU_LLAVE_AQUI", "   "):
        with pytest.raises(ConfigError) as excinfo:
            create_brain(BrainConfig(provider="gemini", api_key=key, model="gemini-2.5-flash"))
        assert str(excinfo.value) == MSG_NO_KEY
        assert "config.toml" in str(excinfo.value)


def test_integracion_ventana_con_cerebro_real_y_servidor_local(fake_server, qapp):
    """Flujo completo: ventana -> cerebro (SDK real) -> servidor local -> respuesta en la ventana."""
    import time

    from cosmo.chat_window import ChatWindow

    fake_server.events = [openai_event("¡Hola, "), openai_event("Gabriel!")]
    brain = create_brain(
        BrainConfig(
            provider="openai",
            api_key="llave-de-prueba",
            model="modelo-de-prueba",
            base_url=f"http://127.0.0.1:{fake_server.port}/v1",
        )
    )
    window = ChatWindow(brain=brain)
    window.send_text("¿cómo estás?")

    deadline = time.monotonic() + 5
    while window.is_busy and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()

    assert not window.is_busy
    assert "Cosmo: ¡Hola, Gabriel!" in window.chat_text()
    assert window.history == [
        Message("user", "¿cómo estás?"),
        Message("assistant", "¡Hola, Gabriel!"),
    ]
    assert fake_server.requests[0]["body"]["messages"][-1]["content"] == "¿cómo estás?"
    window.force_close()


def test_create_brain_elige_proveedor():
    gemini = create_brain(BrainConfig(provider="gemini", api_key="x", model="gemini-2.5-flash"))
    assert isinstance(gemini, GeminiBrain)
    openai = create_brain(
        BrainConfig(provider="openai", api_key="x", model="m", base_url="http://127.0.0.1:9/v1")
    )
    assert isinstance(openai, OpenAICompatibleBrain)
