"""Pruebas de la voz en la ventana (Qt sin pantalla, micrófono y Piper simulados)."""

from __future__ import annotations

import threading
import time

import pytest

try:
    from PySide6.QtWidgets import QApplication
    from cosmo.brain import Message
    from cosmo.chat_window import ChatWindow
    from cosmo.config import VoiceConfig
    from cosmo.voice import Recording, VoiceError
except ImportError as exc:  # Falta PySide6 o librerías del sistema (libGL, etc.)
    pytest.skip(f"La interfaz gráfica no está disponible aquí: {exc}", allow_module_level=True)


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def pump_until(condition, timeout=5.0):
    app = QApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    app.processEvents()
    return condition()


class FakeBrain:
    def __init__(self, reply="Hola, parcero.", gated=False):
        self.reply = reply
        self.gated = gated
        self.release = threading.Event()
        if not gated:
            self.release.set()
        self.seen_messages = []

    def stream(self, messages):
        self.seen_messages.append(list(messages))
        yield "Hola, "
        self.release.wait(5)
        yield self.reply.replace("Hola, ", "")


class FakeVoice:
    """Motor de voz simulado: no toca micrófono ni parlantes de verdad."""

    def __init__(
        self,
        transcript="hola cosmo",
        start_error=None,
        stop_error=None,
        transcribe_error=None,
        speak_error=None,
        speak_release=None,
    ):
        self.transcript = transcript
        self.start_error = start_error
        self.stop_error = stop_error
        self.transcribe_error = transcribe_error
        self.speak_error = speak_error
        self.speak_release = speak_release
        self.record_started = 0
        self.record_stopped = 0
        self.stop_speaking_calls = 0
        self.cancelled = 0
        self.spoken = []
        self.recording = False

    def start_recording(self):
        if self.start_error:
            raise self.start_error
        self.record_started += 1
        self.recording = True

    def stop_recording(self):
        if self.stop_error:
            raise self.stop_error
        self.recording = False
        self.record_stopped += 1
        return Recording([0.0] * 1600, 16000)

    def transcribe(self, recording):
        if self.transcribe_error:
            raise self.transcribe_error
        return self.transcript

    def speak(self, text):
        if self.speak_release is not None:
            self.speak_release.wait(5)
        if self.speak_error:
            raise self.speak_error
        self.spoken.append(text)

    def stop_speaking(self):
        self.stop_speaking_calls += 1

    def cancel_recording(self):
        self.cancelled += 1
        self.recording = False


def make_window(voice=None, config=None, brain=None, notices=None):
    voice = voice if voice is not None else FakeVoice()
    config = config if config is not None else VoiceConfig()
    brain = brain if brain is not None else FakeBrain()
    window = ChatWindow(
        brain=brain,
        voice=voice,
        voice_config=config,
        mic_hotkey_label="Ctrl+Alt+V",
        notices=notices,
    )
    return window, voice, brain


# ---------- Botón del micrófono y flujo completo ----------


def test_boton_microfono_toma_voz_y_responde_como_si_se_escribiera(qapp):
    window, voice, brain = make_window()
    window.show()
    try:
        assert not window._mic_button.isHidden()
        assert not window.is_recording
        assert "Hablar" in window._mic_button.text()

        window._mic_button.click()
        assert window.is_recording
        assert voice.record_started == 1
        assert window._mic_button.property("recording") == "true"
        assert "Detener" in window._mic_button.text()
        assert "escucho" in window._status.text().lower()

        window._mic_button.click()
        assert pump_until(lambda: not window.is_transcribing and not window.is_busy)
        assert voice.record_stopped == 1

        texto = window.chat_text()
        assert "Tú: hola cosmo" in texto
        assert "Cosmo: Hola, parcero." in texto
        assert window.history == [
            Message("user", "hola cosmo"),
            Message("assistant", "Hola, parcero."),
        ]
        # La misma frase se envió al cerebro y la respuesta se leyó en voz alta.
        assert brain.seen_messages[0] == [Message("user", "hola cosmo")]
        assert pump_until(lambda: voice.spoken == ["Hola, parcero."])
        assert window._mic_button.property("recording") == "false"
        assert "Hablar" in window._mic_button.text()
        assert window._mic_button.isEnabled()
        assert window._status.text() == "Listo"
    finally:
        window.force_close()


def test_atajo_mantener_para_hablar_graba_y_suelta_para_enviar(qapp):
    """El atajo global llama start_recording al oprimir y stop_recording al soltar."""
    window, voice, brain = make_window(FakeVoice(transcript="¿qué más, Cosmo?"))
    window.show()
    try:
        assert window.start_recording() is True
        assert window.is_recording
        window.stop_recording()
        assert pump_until(lambda: not window.is_transcribing and not window.is_busy)
        assert "Tú: ¿qué más, Cosmo?" in window.chat_text()
        assert "Cosmo: Hola, parcero." in window.chat_text()
    finally:
        window.force_close()


def test_soltar_atajo_sin_haber_grabado_no_hace_nada(qapp):
    window, voice, brain = make_window()
    window.stop_recording()
    assert voice.record_stopped == 0
    assert window.history == []
    window.force_close()


def test_no_entiendo_no_envia_nada_al_cerebro(qapp):
    window, voice, brain = make_window(FakeVoice(transcript="   "))
    try:
        window._mic_button.click()
        window._mic_button.click()
        assert pump_until(lambda: not window.is_transcribing)
        assert pump_until(lambda: "No entendí lo que dijiste" in window.chat_text())
        assert window.history == []
        assert brain.seen_messages == []
        assert voice.spoken == []
        assert "Tú:" not in window.chat_text()
    finally:
        window.force_close()


# ---------- Interruptor de voz ----------


def test_interruptor_silencia_y_activa_la_voz(qapp):
    window, voice, brain = make_window()
    window.show()
    try:
        assert not window._voice_button.isHidden()
        assert window.voice_output_enabled
        assert window._voice_button.isChecked()
        assert "sí" in window._voice_button.text()

        # Silenciar la voz: las respuestas ya no se leen.
        window._voice_button.click()
        assert not window.voice_output_enabled
        assert "no" in window._voice_button.text()
        window.send_text("primera")
        assert pump_until(lambda: not window.is_busy)
        assert voice.spoken == []

        # Volver a activarla: la siguiente respuesta sí se lee.
        window._voice_button.click()
        assert window.voice_output_enabled
        window.send_text("segunda")
        assert pump_until(lambda: not window.is_busy)
        assert pump_until(lambda: voice.spoken == ["Hola, parcero."])
    finally:
        window.force_close()


def test_silenciar_mientras_habla_detiene_la_voz(qapp):
    release = threading.Event()
    voice = FakeVoice(speak_release=release)
    window, voice, brain = make_window(voice)
    try:
        window.send_text("hola")
        assert pump_until(lambda: not window.is_busy)
        # El hilo de voz arrancó y quedó esperando; al silenciar se detiene.
        assert pump_until(lambda: window._speak_worker is not None)
        window._voice_button.click()
        release.set()
        assert pump_until(lambda: window._speak_worker is None)
        assert not window.voice_output_enabled
        assert voice.stop_speaking_calls >= 1
    finally:
        window.force_close()


def test_startup_notices_de_voz_aparecen_en_el_chat(qapp):
    aviso = "Falta instalar Piper para que Cosmo te hable."
    window, voice, brain = make_window(notices=[aviso])
    try:
        assert "Aviso: " + aviso in window.chat_text()
    finally:
        window.force_close()


# ---------- Errores claros sin caerse ----------


def test_error_al_abrir_microfono_muestra_aviso_y_sigue_por_texto(qapp):
    voice = FakeVoice(start_error=VoiceError("No encontré un micrófono disponible."))
    window, voice, brain = make_window(voice)
    try:
        window._mic_button.click()
        assert not window.is_recording
        assert "Aviso: No encontré un micrófono disponible." in window.chat_text()
        assert "Hablar" in window._mic_button.text()
        assert window._mic_button.isEnabled()
        # El chat de texto sigue funcionando igual.
        window.send_text("hola")
        assert pump_until(lambda: not window.is_busy)
        assert "Cosmo: Hola, parcero." in window.chat_text()
    finally:
        window.force_close()


def test_error_al_terminar_de_grabar_muestra_aviso(qapp):
    voice = FakeVoice(stop_error=VoiceError("No pude terminar de grabar."))
    window, voice, brain = make_window(voice)
    try:
        window._mic_button.click()
        assert window.is_recording
        window._mic_button.click()
        assert not window.is_recording
        assert "Aviso: No pude terminar de grabar." in window.chat_text()
        assert not window.is_transcribing
        assert window._mic_button.isEnabled()
        assert "Hablar" in window._mic_button.text()
    finally:
        window.force_close()


def test_error_al_transcribir_muestra_aviso(qapp):
    voice = FakeVoice(
        transcribe_error=VoiceError("No pude cargar el modelo \"base\" de faster-whisper.")
    )
    window, voice, brain = make_window(voice)
    try:
        window._mic_button.click()
        window._mic_button.click()
        assert pump_until(lambda: not window.is_transcribing)
        assert "Aviso: No pude cargar el modelo" in window.chat_text()
        assert window.history == []
        assert window._mic_button.isEnabled()
    finally:
        window.force_close()


def test_error_al_hablar_muestra_aviso_una_sola_vez(qapp):
    voice = FakeVoice(speak_error=VoiceError("No pude reproducir la voz de Cosmo."))
    window, voice, brain = make_window(voice)
    try:
        window.send_text("uno")
        assert pump_until(lambda: not window.is_busy)
        assert pump_until(lambda: "No pude reproducir la voz de Cosmo." in window.chat_text())
        window.send_text("dos")
        assert pump_until(lambda: not window.is_busy)
        assert pump_until(lambda: window._speak_worker is None)
        assert window.chat_text().count("No pude reproducir la voz de Cosmo.") == 1
    finally:
        window.force_close()


# ---------- Voz apagada o parcialmente configurada ----------


def test_voz_desactivada_no_muestra_botones_ni_habla(qapp):
    window, voice, brain = make_window(config=VoiceConfig(enabled=False))
    window.show()
    try:
        assert window._mic_button.isHidden()
        assert window._voice_button.isHidden()
        assert window.start_recording() is False
        window.send_text("hola")
        assert pump_until(lambda: not window.is_busy)
        assert "Cosmo: Hola, parcero." in window.chat_text()
        assert voice.spoken == []
    finally:
        window.force_close()


def test_solo_entrada_oculta_el_interruptor_de_voz(qapp):
    window, voice, brain = make_window(config=VoiceConfig(output_enabled=False))
    window.show()
    try:
        assert not window._mic_button.isHidden()
        assert window._voice_button.isHidden()
        window.send_text("hola")
        assert pump_until(lambda: not window.is_busy)
        assert voice.spoken == []
    finally:
        window.force_close()


def test_solo_salida_oculta_el_microfono(qapp):
    window, voice, brain = make_window(config=VoiceConfig(input_enabled=False))
    window.show()
    try:
        assert window._mic_button.isHidden()
        assert not window._voice_button.isHidden()
        assert window.start_recording() is False
    finally:
        window.force_close()


# ---------- Mientras Cosmo piensa ----------


def test_no_graba_mientras_el_cerebro_esta_respondiendo(qapp):
    brain = FakeBrain(gated=True)
    window, voice, brain = make_window(brain=brain)
    try:
        window.send_text("hola")
        assert window.is_busy
        assert window.start_recording() is False
        assert not window.is_recording
        assert not window._mic_button.isEnabled()
        brain.release.set()
        assert pump_until(lambda: not window.is_busy)
        assert window._mic_button.isEnabled()
    finally:
        window.force_close()


def test_empezar_a_grabar_calla_la_voz_que_estaba_sonando(qapp):
    release = threading.Event()
    voice = FakeVoice(speak_release=release)
    window, voice, brain = make_window(voice)
    try:
        window.send_text("hola")
        assert pump_until(lambda: not window.is_busy)
        assert pump_until(lambda: window._speak_worker is not None)
        release.set()
        # Al empezar a grabar se pide detener la voz antes de escuchar.
        before = voice.stop_speaking_calls
        window.start_recording()
        assert voice.stop_speaking_calls > before
        assert window.is_recording
    finally:
        window.force_close()


def test_cerrar_mientras_graba_cancela_la_grabacion(qapp):
    window, voice, brain = make_window()
    window.start_recording()
    assert window.is_recording
    window.close_to_tray = False
    window.force_close()
    assert voice.cancelled == 1
    assert not window.is_recording
