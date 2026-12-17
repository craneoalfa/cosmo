"""Pruebas del motor de voz (etapa 2) con micrófono y parlantes simulados."""

from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

import cosmo.voice as voice_mod
from cosmo.config import VoiceConfig
from cosmo.voice import (
    MSG_INPUT_DISABLED,
    MSG_NO_FASTER_WHISPER,
    MSG_NO_MIC,
    MSG_NO_PIPER,
    MSG_NO_SOUNDDEVICE,
    MSG_OUTPUT_DISABLED,
    Recording,
    VoiceEngine,
    VoiceError,
    WhisperTranscriber,
    piper_config_path,
    resolve_models_dir,
    resolve_piper_voice,
    whisper_model_downloaded,
)


# ---------- Dobles de prueba ----------


class FakeRecorder:
    def __init__(self, recording=None, start_error=None):
        self.recording_result = recording or Recording([0.1] * 1600, 16000)
        self.start_error = start_error
        self.started = 0
        self.stopped = 0
        self.cancelled = 0

    def start(self):
        if self.start_error:
            raise self.start_error
        self.started += 1

    def stop(self):
        self.stopped += 1
        return self.recording_result

    def cancel(self):
        self.cancelled += 1


class FakeTranscriber:
    def __init__(self, text="hola cosmo", error=None):
        self.text = text
        self.error = error
        self.seen = []

    def transcribe(self, recording):
        self.seen.append(recording)
        if self.error:
            raise self.error
        return self.text


class FakeSpeaker:
    def __init__(self, error=None):
        self.error = error
        self.spoken = []
        self.stop_calls = 0

    def speak(self, text):
        if self.error:
            raise self.error
        self.spoken.append(text)

    def stop(self):
        self.stop_calls += 1


def make_engine(config=None, **kwargs):
    recorder = kwargs.pop("recorder", FakeRecorder())
    transcriber = kwargs.pop("transcriber", FakeTranscriber())
    speaker = kwargs.pop("speaker", FakeSpeaker())
    engine = VoiceEngine(
        config or VoiceConfig(),
        recorder=recorder,
        transcriber=transcriber,
        speaker=speaker,
        **kwargs,
    )
    return engine, recorder, transcriber, speaker


# ---------- Rutas ----------


def test_resolve_piper_voice_con_nombre_queda_en_models_piper(tmp_path):
    assert resolve_piper_voice("es_MX-claude-high", tmp_path) == (
        tmp_path / "models" / "piper" / "es_MX-claude-high.onnx"
    )
    assert resolve_piper_voice("es_MX-claude-high.onnx", tmp_path) == (
        tmp_path / "models" / "piper" / "es_MX-claude-high.onnx"
    )


def test_resolve_piper_voice_con_ruta_relativa_o_absoluta(tmp_path):
    assert resolve_piper_voice("models/piper/mi_voz.onnx", tmp_path) == (
        tmp_path / "models" / "piper" / "mi_voz.onnx"
    )
    absoluta = tmp_path / "otra" / "voz.onnx"
    assert resolve_piper_voice(str(absoluta), tmp_path) == absoluta


def test_resolve_models_dir_relativa_o_absoluta(tmp_path):
    assert resolve_models_dir("models/whisper", tmp_path) == tmp_path / "models" / "whisper"
    absoluta = tmp_path / "fuera"
    assert resolve_models_dir(str(absoluta), tmp_path) == absoluta


def test_piper_config_path_es_onnx_json(tmp_path):
    voz = tmp_path / "es_MX-claude-high.onnx"
    assert piper_config_path(voz) == Path(str(voz) + ".json")


def test_whisper_model_downloaded_detecta_carpeta_local(tmp_path):
    config = VoiceConfig(whisper_model="base", whisper_models_dir="models/whisper")
    assert not whisper_model_downloaded(config, tmp_path)
    model_dir = tmp_path / "models" / "whisper" / "base"
    model_dir.mkdir(parents=True)
    (model_dir / "model.bin").write_bytes(b"x")
    assert whisper_model_downloaded(config, tmp_path)


def test_whisper_model_downloaded_detecta_cache_de_hugging_face(tmp_path):
    config = VoiceConfig(whisper_model="small", whisper_models_dir="models/whisper")
    cache = tmp_path / "models" / "whisper" / "models--Systran--faster-whisper-small"
    cache.mkdir(parents=True)
    assert whisper_model_downloaded(config, tmp_path)


# ---------- Motor con dobles ----------


def test_flujo_completo_graba_transcribe_y_habla():
    engine, recorder, transcriber, speaker = make_engine()
    assert not engine.is_recording
    engine.start_recording()
    assert engine.is_recording
    assert recorder.started == 1
    recording = engine.stop_recording()
    assert not engine.is_recording
    assert recorder.stopped == 1
    assert engine.transcribe(recording) == "hola cosmo"
    assert transcriber.seen == [recording]
    engine.speak("Hola, parcero.")
    assert speaker.spoken == ["Hola, parcero."]


def test_empezar_a_grabar_detiene_la_voz_que_estaba_sonando():
    engine, _recorder, _transcriber, speaker = make_engine()
    engine.start_recording()
    assert speaker.stop_calls >= 1


def test_start_recording_avisa_si_no_hay_microfono():
    recorder = FakeRecorder(start_error=VoiceError("No encontré un micrófono disponible."))
    engine, _recorder, _transcriber, _speaker = make_engine(recorder=recorder)
    with pytest.raises(VoiceError) as excinfo:
        engine.start_recording()
    assert "micrófono" in str(excinfo.value)
    assert not engine.is_recording


def test_stop_recording_sin_grabar_avisa():
    engine, *_ = make_engine()
    with pytest.raises(VoiceError):
        engine.stop_recording()


def test_entrada_desactivada_avisa_claro():
    engine, *_ = make_engine(VoiceConfig(input_enabled=False))
    with pytest.raises(VoiceError) as excinfo:
        engine.start_recording()
    assert str(excinfo.value) == MSG_INPUT_DISABLED


def test_salida_desactivada_avisa_claro():
    engine, *_ = make_engine(VoiceConfig(output_enabled=False))
    with pytest.raises(VoiceError) as excinfo:
        engine.speak("hola")
    assert str(excinfo.value) == MSG_OUTPUT_DISABLED


def test_error_del_transcriptor_se_convierte_en_voiceerror():
    transcriber = FakeTranscriber(error=RuntimeError("se dañó el modelo"))
    engine, *_ = make_engine(transcriber=transcriber)
    with pytest.raises(VoiceError) as excinfo:
        engine.transcribe(Recording([0.0], 16000))
    assert "se dañó el modelo" in str(excinfo.value)


def test_transcripcion_vacia_devuelve_texto_vacio():
    engine, *_ = make_engine(transcriber=FakeTranscriber(text="   "))
    assert engine.transcribe(Recording([0.0], 16000)) == ""


def test_cancelar_grabacion_llama_al_grabador():
    engine, recorder, *_ = make_engine()
    engine.start_recording()
    engine.cancel_recording()
    assert recorder.cancelled == 1
    assert not engine.is_recording


# ---------- Avisos cuando falta algo ----------


def test_input_problem_sin_sounddevice(monkeypatch):
    engine, *_ = make_engine()
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: name != "sounddevice")
    assert engine.input_problem() == MSG_NO_SOUNDDEVICE
    assert "libportaudio2" in MSG_NO_SOUNDDEVICE


def test_input_problem_sin_faster_whisper(monkeypatch):
    engine, *_ = make_engine()
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: name != "faster_whisper")
    assert engine.input_problem() == MSG_NO_FASTER_WHISPER
    assert "requirements.txt" in MSG_NO_FASTER_WHISPER


class FakeSounddevice:
    def __init__(self, devices_error=None):
        self.devices_error = devices_error
        self.queried = []

    def query_devices(self, kind=None):
        self.queried.append(kind)
        if self.devices_error:
            raise self.devices_error
        return {"name": "micrófono falso"}


def test_input_problem_sin_microfono(monkeypatch):
    engine, *_ = make_engine()
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    monkeypatch.setattr(
        voice_mod, "_import_sounddevice", lambda: FakeSounddevice(RuntimeError("sin dispositivo"))
    )
    assert engine.input_problem() == MSG_NO_MIC


def test_input_problem_todo_listo(monkeypatch):
    engine, *_ = make_engine()
    sd = FakeSounddevice()
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    monkeypatch.setattr(voice_mod, "_import_sounddevice", lambda: sd)
    assert engine.input_problem() is None
    assert sd.queried == ["input"]


def test_input_problem_desactivado():
    engine, *_ = make_engine(VoiceConfig(enabled=False))
    assert "desactivada" in engine.input_problem()
    engine, *_ = make_engine(VoiceConfig(input_enabled=False))
    assert "entrada de voz está desactivada" in engine.input_problem()


def test_output_problem_sin_piper(monkeypatch, tmp_path):
    engine, *_ = make_engine(VoiceConfig(), base_dir=tmp_path)
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: name not in ("piper_tts", "piper"))
    assert engine.output_problem() == MSG_NO_PIPER


def test_output_problem_sin_voz_descargada(monkeypatch, tmp_path):
    engine, *_ = make_engine(VoiceConfig(), base_dir=tmp_path)
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    mensaje = engine.output_problem()
    assert mensaje is not None
    assert "descargar_voz.sh" in mensaje
    assert "es_MX-claude-high.onnx" in mensaje


def test_output_problem_sin_archivo_json(monkeypatch, tmp_path):
    config = VoiceConfig(piper_voice="models/piper/voz.onnx")
    engine, *_ = make_engine(config, base_dir=tmp_path)
    onnx = tmp_path / "models" / "piper" / "voz.onnx"
    onnx.parent.mkdir(parents=True)
    onnx.write_bytes(b"x")
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    mensaje = engine.output_problem()
    assert mensaje is not None
    assert ".onnx.json" in mensaje
    assert "descargar_voz.sh" in mensaje


def test_output_problem_todo_listo(monkeypatch, tmp_path):
    config = VoiceConfig(piper_voice="models/piper/voz.onnx")
    engine, *_ = make_engine(config, base_dir=tmp_path)
    onnx = tmp_path / "models" / "piper" / "voz.onnx"
    onnx.parent.mkdir(parents=True)
    onnx.write_bytes(b"x")
    piper_config_path(onnx).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    assert engine.output_problem() is None


def test_startup_notices_lista_todo_lo_que_falta(monkeypatch, tmp_path):
    engine, *_ = make_engine(VoiceConfig(), base_dir=tmp_path)
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: name not in ("sounddevice", "piper_tts", "piper"))
    avisos = engine.startup_notices()
    assert avisos == [MSG_NO_SOUNDDEVICE, MSG_NO_PIPER]


def test_startup_notices_avisa_si_falta_el_modelo_de_whisper(monkeypatch, tmp_path):
    config = VoiceConfig(piper_voice="models/piper/voz.onnx")
    engine, *_ = make_engine(config, base_dir=tmp_path)
    onnx = tmp_path / "models" / "piper" / "voz.onnx"
    onnx.parent.mkdir(parents=True)
    onnx.write_bytes(b"x")
    piper_config_path(onnx).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    sd = FakeSounddevice()
    monkeypatch.setattr(voice_mod, "_import_sounddevice", lambda: sd)
    avisos = engine.startup_notices()
    assert len(avisos) == 1
    assert "base" in avisos[0]
    assert "descargar_voz.sh" in avisos[0]


def test_startup_notices_sin_avisos_cuando_todo_esta_listo(monkeypatch, tmp_path):
    config = VoiceConfig(piper_voice="models/piper/voz.onnx")
    engine, *_ = make_engine(config, base_dir=tmp_path)
    onnx = tmp_path / "models" / "piper" / "voz.onnx"
    onnx.parent.mkdir(parents=True)
    onnx.write_bytes(b"x")
    piper_config_path(onnx).write_text("{}", encoding="utf-8")
    model_dir = tmp_path / "models" / "whisper" / "base"
    model_dir.mkdir(parents=True)
    (model_dir / "model.bin").write_bytes(b"x")
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: True)
    monkeypatch.setattr(voice_mod, "_import_sounddevice", lambda: FakeSounddevice())
    assert engine.startup_notices() == []


def test_startup_notices_vacios_si_la_voz_esta_apagada(monkeypatch):
    engine, *_ = make_engine(VoiceConfig(enabled=False))
    monkeypatch.setattr(voice_mod, "_find_spec", lambda name: False)
    assert engine.startup_notices() == []


# ---------- WhisperTranscriber y PiperSpeaker con módulos simulados ----------


def test_whisper_usa_la_carpeta_local_y_une_los_segmentos(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    model_dir = tmp_path / "models" / "whisper" / "base"
    model_dir.mkdir(parents=True)
    (model_dir / "model.bin").write_bytes(b"x")

    calls = {}

    class FakeSegment:
        def __init__(self, text):
            self.text = text

    class FakeWhisperModel:
        def __init__(self, model, device="cpu", compute_type="int8", **kwargs):
            calls["init"] = {"model": model, "device": device, "compute_type": compute_type, **kwargs}

        def transcribe(self, audio, **kwargs):
            calls["transcribe"] = {"audio": audio, **kwargs}
            return iter([FakeSegment(" Hola, "), FakeSegment("parcero. ")]), None

    fake_module = types.ModuleType("faster_whisper")
    fake_module.WhisperModel = FakeWhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_module)

    config = VoiceConfig(whisper_model="base", whisper_language="es")
    transcriber = WhisperTranscriber(config, base_dir=tmp_path)

    # Una grabación a 8 kHz se convierte a 16 kHz antes de pasarla al modelo.
    samples = np.zeros(800, dtype="float32")
    texto = transcriber.transcribe(Recording(samples, 8000))

    assert texto == "Hola, parcero."
    assert calls["init"]["model"] == str(model_dir)
    assert calls["init"]["device"] == "cpu"
    assert calls["init"]["compute_type"] == "int8"
    assert calls["transcribe"]["language"] == "es"
    assert calls["transcribe"]["vad_filter"] is True
    assert len(calls["transcribe"]["audio"]) == 1600
    # El modelo se carga una sola vez.
    transcriber.transcribe(Recording(samples, 8000))
    assert "init" in calls


def test_whisper_sin_instalar_avisa_claro(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    real_import = __import__

    def fake_import(name, *args, **kwargs):
        if name == "faster_whisper":
            raise ImportError("No module named 'faster_whisper'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", fake_import)
    transcriber = WhisperTranscriber(VoiceConfig(), base_dir=tmp_path)
    with pytest.raises(VoiceError) as excinfo:
        transcriber.transcribe(Recording(np.zeros(10, dtype="float32"), 16000))
    assert str(excinfo.value) == MSG_NO_FASTER_WHISPER


def test_piper_sin_voz_descargada_avisa(monkeypatch, tmp_path):
    monkeypatch.setattr(voice_mod, "_load_piper", lambda: (object, None))
    speaker = voice_mod.PiperSpeaker(VoiceConfig(), base_dir=tmp_path)
    with pytest.raises(VoiceError) as excinfo:
        speaker.speak("hola")
    assert "descargar_voz.sh" in str(excinfo.value)


def test_piper_sin_instalar_avisa(monkeypatch, tmp_path):
    onnx = tmp_path / "models" / "piper" / "es_MX-claude-high.onnx"
    onnx.parent.mkdir(parents=True)
    onnx.write_bytes(b"x")
    piper_config_path(onnx).write_text("{}", encoding="utf-8")

    def sin_piper():
        raise VoiceError(MSG_NO_PIPER)

    monkeypatch.setattr(voice_mod, "_load_piper", sin_piper)
    speaker = voice_mod.PiperSpeaker(VoiceConfig(), base_dir=tmp_path)
    with pytest.raises(VoiceError) as excinfo:
        speaker.speak("hola")
    assert str(excinfo.value) == MSG_NO_PIPER


def test_piper_sintetiza_y_reproduce_con_modulos_simulados(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    onnx = tmp_path / "models" / "piper" / "es_MX-claude-high.onnx"
    onnx.parent.mkdir(parents=True)
    onnx.write_bytes(b"x")
    piper_config_path(onnx).write_text("{}", encoding="utf-8")

    wrote = []

    class FakeChunk:
        sample_rate = 22050
        audio_int16_bytes = np.arange(100, dtype=np.int16).tobytes()

    class FakeVoice:
        def synthesize(self, text, syn_config=None):
            assert text == "Hola, parcero."
            assert syn_config is not None
            # piper_speed = 1.25 -> length_scale = 1 / 1.25 = 0.8 (más rápido)
            assert abs(syn_config.length_scale - 0.8) < 1e-6
            return iter([FakeChunk(), FakeChunk()])

    class FakeSynthesisConfig:
        def __init__(self, length_scale=1.0):
            self.length_scale = length_scale

    class FakePiperVoice:
        @staticmethod
        def load(path):
            assert path == str(onnx)
            return FakeVoice()

    class FakeOutputStream:
        def __init__(self, samplerate, channels, dtype):
            self.samplerate = samplerate

        def start(self):
            wrote.append(("start", self.samplerate))

        def write(self, data):
            wrote.append(("write", len(data)))

        def stop(self):
            wrote.append(("stop", None))

        def close(self):
            wrote.append(("close", None))

        def abort(self):
            pass

    class FakeSd:
        OutputStream = FakeOutputStream

    monkeypatch.setattr(voice_mod, "_load_piper", lambda: (FakePiperVoice, FakeSynthesisConfig))
    monkeypatch.setattr(voice_mod, "_import_sounddevice", lambda: FakeSd())

    speaker = voice_mod.PiperSpeaker(VoiceConfig(piper_speed=1.25), base_dir=tmp_path)
    speaker.speak("Hola, parcero.")

    assert wrote[0] == ("start", 22050)
    assert ("start", 22050) in wrote
    assert ("stop", None) in wrote
    assert ("close", None) in wrote
    assert sum(item[1] for item in wrote if item[0] == "write") == 200
