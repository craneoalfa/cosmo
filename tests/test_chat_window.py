"""Pruebas de la ventana de chat con Qt en modo sin pantalla (offscreen)."""

from __future__ import annotations

import threading
import time

import pytest

try:
    from PySide6.QtWidgets import QApplication
    from cosmo.chat_window import GREETING, ChatWindow
    from cosmo.brain import BrainError, Message
except ImportError as exc:  # Falta PySide6 o librerías del sistema (libGL, etc.)
    pytest.skip(f"La interfaz gráfica no está disponible aquí: {exc}", allow_module_level=True)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def pump_until(condition, timeout=5.0):
    """Procesa eventos de Qt hasta que se cumpla la condición."""
    app = QApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    app.processEvents()
    return condition()


class GatedBrain:
    """Cerebro de prueba: entrega el primer pedazo, espera permiso y entrega el resto."""

    def __init__(self, pieces, error=None):
        self.pieces = pieces
        self.error = error
        self.release = threading.Event()
        self.seen_messages = []

    def stream(self, messages):
        self.seen_messages.append(list(messages))
        yield self.pieces[0]
        self.release.wait(5)
        for piece in self.pieces[1:]:
            yield piece
        if self.error is not None:
            raise self.error


def test_arranca_con_saludo_y_atajo(qapp):
    brain = GatedBrain(["Hola"])
    window = ChatWindow(brain=brain, hotkey_label="Ctrl+Espacio")
    assert GREETING in window.chat_text()
    assert window.windowTitle() == "Cosmo"
    assert window._input.placeholderText() == "Escríbele a Cosmo…"
    assert not window.is_busy
    window.force_close()


def test_respuesta_aparece_palabra_por_palabra(qapp):
    brain = GatedBrain(["Claro, ", "parcero. ", "¿Qué más?"])
    window = ChatWindow(brain=brain)
    window.show()

    window.send_text("hola Cosmo")

    # Mientras el cerebro no termina, ya se ve el primer pedazo.
    assert pump_until(lambda: "Claro, " in window.chat_text())
    assert "parcero" not in window.chat_text()
    assert window.is_busy
    assert not window._input.isEnabled()
    assert not window._send_button.isEnabled()
    assert "escribiendo" in window._status.text().lower()
    # El historial todavía no tiene la respuesta completa.
    assert window.history == [Message("user", "hola Cosmo")]

    # Soltamos el resto de la respuesta.
    brain.release.set()
    assert pump_until(lambda: not window.is_busy)

    texto = window.chat_text()
    assert "Tú: hola Cosmo" in texto
    assert "Cosmo: Claro, parcero. ¿Qué más?" in texto
    assert window.history == [
        Message("user", "hola Cosmo"),
        Message("assistant", "Claro, parcero. ¿Qué más?"),
    ]
    assert window._input.isEnabled()
    assert window._send_button.isEnabled()
    assert window._status.text() == "Listo"
    window.force_close()


def test_el_historial_se_envia_al_cerebro(qapp):
    brain = GatedBrain(["Listo."])
    brain.release.set()
    window = ChatWindow(brain=brain)

    window.send_text("me llamo Gabriel")
    assert pump_until(lambda: not window.is_busy)
    window.send_text("¿te acuerdas?")
    assert pump_until(lambda: not window.is_busy)

    # En el segundo envío, el cerebro recibe los dos turnos anteriores.
    assert brain.seen_messages[1] == [
        Message("user", "me llamo Gabriel"),
        Message("assistant", "Listo."),
        Message("user", "¿te acuerdas?"),
    ]
    window.force_close()


def test_error_del_cerebro_se_muestra_como_aviso(qapp):
    brain = GatedBrain(["A ver… "], error=BrainError("No pude conectarme con el cerebro."))
    brain.release.set()
    window = ChatWindow(brain=brain)

    window.send_text("hola")
    assert pump_until(lambda: not window.is_busy)

    texto = window.chat_text()
    assert "Aviso: No pude conectarme con el cerebro." in texto
    # Lo parcial queda a la vista y en el historial; el error va como aviso aparte.
    assert "A ver…" in texto
    assert window.history == [
        Message("user", "hola"),
        Message("assistant", "A ver…"),
    ]
    assert window._rendered[-1] == ("aviso", "No pude conectarme con el cerebro.")
    assert window._input.isEnabled()
    window.force_close()


def test_sin_llave_avisa_claro_y_no_llama_al_cerebro(qapp):
    aviso = "Me falta la llave de la API. Abre config.toml y escribe tu llave en api_key."
    window = ChatWindow(brain=None, notice=aviso)
    assert "Aviso: " + aviso in window.chat_text()

    window.send_text("hola")
    texto = window.chat_text()
    assert "Tú: hola" in texto
    assert texto.count(aviso) == 2  # una al abrir y otra al intentar hablar
    assert window._input.isEnabled()
    assert "Sin cerebro" in window._status.text()
    window.force_close()


def test_mensaje_vacio_no_hace_nada(qapp):
    brain = GatedBrain(["no debería salir"])
    window = ChatWindow(brain=brain)
    window.send_text("   ")
    assert not window.is_busy
    assert window.history == []
    assert "no debería salir" not in window.chat_text()
    window.force_close()


def test_cerrar_esconde_en_bandeja(qapp):
    window = ChatWindow(brain=GatedBrain(["ok"]))
    window.close_to_tray = True
    window.show()
    assert pump_until(lambda: window.isVisible())
    window.close()
    assert pump_until(lambda: not window.isVisible())
    # La ventana sigue viva y se puede volver a mostrar (como hace el atajo).
    window.show()
    assert pump_until(lambda: window.isVisible())
    window.force_close()


def test_sin_bandeja_cerrar_cierra_de_verdad(qapp):
    window = ChatWindow(brain=GatedBrain(["ok"]))
    window.close_to_tray = False
    window.show()
    assert pump_until(lambda: window.isVisible())
    window.close()
    assert pump_until(lambda: not window.isVisible())


def test_el_texto_del_usuario_no_se_interpreta_como_html(qapp):
    brain = GatedBrain(["<b>no</b>"])
    brain.release.set()
    window = ChatWindow(brain=brain)
    window.send_text("<script>alert(1)</script>")
    assert pump_until(lambda: not window.is_busy)
    assert window._rendered[-2] == ("user", "<script>alert(1)</script>")
    window.force_close()


def test_ventana_aplica_la_seccion_ui_y_muestra_avisos(qapp):
    from cosmo.config import UiConfig

    ui = UiConfig(
        theme="oscuro",
        window_bg="#111827",
        chat_bg="#111827",
        user_bubble="#2563eb",
        cosmo_bubble="#0d9488",
        text_color="#f3f4f6",
        accent="#3b82f6",
        font_size=16,
        opacity=0.85,
        window_width=700,
        window_height=500,
    )
    window = ChatWindow(
        brain=GatedBrain(["ok"]),
        ui=ui,
        notices=["Aviso de prueba de [ui]"],
    )
    assert (window.width(), window.height()) == (700, 500)
    assert abs(window.windowOpacity() - 0.85) < 0.02
    assert "Aviso de prueba de [ui]" in window.chat_text()
    assert "#111827" in window.styleSheet()
    assert "#3b82f6" in window.styleSheet()
    window._rendered.append(("user", "hola"))
    html_visible = window._render_html()
    assert "#2563eb" in html_visible
    assert "#0d9488" in html_visible
    window.force_close()
