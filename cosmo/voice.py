"""Voz de Cosmo (etapa 2): micrófono con faster-whisper y voz con Piper, todo local.

- Entrada: graba del micrófono con sounddevice y pasa el audio a texto con
  faster-whisper (modelo local).
- Salida: lee las respuestas con Piper (voz local en español) y las reproduce
  con sounddevice.

Las librerías pesadas se importan solo cuando se usan. Así Cosmo arranca y se
puede usar por texto aunque falte algo de la voz; en ese caso se muestra un
aviso claro en español.
"""

from __future__ import annotations

import importlib.util
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from .config import BASE_DIR, VoiceConfig

# ---------- Mensajes para Gabriel ----------

MSG_NO_SOUNDDEVICE = (
    "Falta la librería de audio (sounddevice / PortAudio). Instala las dependencias: "
    "sudo apt install libportaudio2 y después .venv/bin/pip install -r requirements.txt."
)
MSG_NO_FASTER_WHISPER = (
    "Falta instalar faster-whisper para que pueda entender tu voz. "
    "Ejecuta: .venv/bin/pip install -r requirements.txt"
)
MSG_NO_PIPER = (
    "Falta instalar Piper para que Cosmo te hable. "
    "Ejecuta: .venv/bin/pip install -r requirements.txt"
)
MSG_NO_MIC = (
    "No encontré un micrófono disponible. Revisa que esté conectado y activado en la "
    "configuración de sonido de tu Linux."
)
MSG_MIC_OPEN = (
    "No pude abrir el micrófono. Revisa que esté conectado, que no lo esté usando otra app "
    "y que Cosmo tenga permiso para usarlo. Detalle: {detail}"
)
MSG_NO_VOICE_FILE = (
    'No encontré la voz de Piper en "{path}". Ejecuta "bash descargar_voz.sh" en la carpeta '
    "de Cosmo o cambia piper_voice en config.toml."
)
MSG_BAD_VOICE = (
    'No pude cargar la voz de Piper en "{path}". Revisa que el archivo .onnx y su .onnx.json '
    "estén completos (puedes descargarlos otra vez con: bash descargar_voz.sh). Detalle: {detail}"
)
MSG_MODEL_NOT_DOWNLOADED = (
    'Todavía no está descargado el modelo "{model}" de faster-whisper en "{path}". '
    'Ejecuta "bash descargar_voz.sh" (la primera vez necesita internet).'
)
MSG_MODEL_LOAD = (
    'No pude cargar el modelo "{model}" de faster-whisper. Revisa que esté descargado '
    '(bash descargar_voz.sh) y que haya internet la primera vez. Detalle: {detail}'
)
MSG_TRANSCRIBE = "No pude pasar tu voz a texto. Intenta otra vez. Detalle: {detail}"
MSG_PLAYBACK = (
    "No pude reproducir la voz de Cosmo. Revisa tu salida de sonido (parlantes o audífonos). "
    "Detalle: {detail}"
)
MSG_INPUT_DISABLED = (
    "La entrada de voz está desactivada. En config.toml, debajo de [voice], pon "
    "enabled = true e input_enabled = true."
)
MSG_OUTPUT_DISABLED = (
    "La voz de Cosmo está desactivada. En config.toml, debajo de [voice], pon "
    "enabled = true y output_enabled = true."
)

SAMPLE_RATE = 16000  # faster-whisper trabaja mejor con 16 kHz


class VoiceError(Exception):
    """Fallo de la voz. El mensaje está listo para mostrarle a Gabriel."""


@dataclass(frozen=True)
class Recording:
    """Audio grabado (muestras float32 mono) y su frecuencia."""

    samples: Any
    sample_rate: int = SAMPLE_RATE

    @property
    def is_empty(self) -> bool:
        try:
            return len(self.samples) == 0
        except TypeError:
            return True


def _find_spec(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


def resolve_models_dir(value: str, base_dir: Path = BASE_DIR) -> Path:
    """Carpeta de modelos de faster-whisper. Si es relativa, cuelga de la carpeta de Cosmo."""
    path = Path(value).expanduser()
    return path if path.is_absolute() else base_dir / path


def resolve_piper_voice(value: str, base_dir: Path = BASE_DIR) -> Path:
    """Ruta del archivo .onnx de la voz de Piper.

    Acepta una ruta completa, una ruta relativa a la carpeta de Cosmo, o solo el
    nombre de la voz (por ejemplo "es_MX-claude-high"), que se busca en
    models/piper/.
    """
    path = Path(value).expanduser()
    if path.is_absolute():
        return path
    if path.parent == Path("."):
        if path.suffix.lower() != ".onnx":
            path = path.with_name(path.name + ".onnx")
        return base_dir / "models" / "piper" / path
    return base_dir / path


def piper_config_path(voice_path: Path) -> Path:
    """Piper guarda la configuración al lado del modelo: voz.onnx.json."""
    return Path(str(voice_path) + ".json")


def _resolve_whisper_local(config: VoiceConfig, base_dir: Path) -> Path | None:
    """Devuelve la carpeta local del modelo si ya está descargado (tiene model.bin)."""
    raw = config.whisper_model.strip()
    path = Path(raw).expanduser()
    candidates: list[Path] = []
    if path.is_absolute():
        candidates.append(path)
    else:
        candidates.append(base_dir / path)
        candidates.append(resolve_models_dir(config.whisper_models_dir, base_dir) / path)
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "model.bin").is_file():
            return candidate
    return None


def whisper_model_downloaded(config: VoiceConfig, base_dir: Path = BASE_DIR) -> bool:
    """True si el modelo de faster-whisper ya está descargado en la carpeta configurada."""
    if _resolve_whisper_local(config, base_dir) is not None:
        return True
    # También sirve si quedó en la caché de Hugging Face que usa faster-whisper.
    name = config.whisper_model.strip()
    if not name:
        return False
    repo = name if "/" in name else f"Systran/faster-whisper-{name}"
    cache_name = "models--" + repo.replace("/", "--")
    models_dir = resolve_models_dir(config.whisper_models_dir, base_dir)
    return (models_dir / cache_name).is_dir()


def _import_sounddevice():
    try:
        import sounddevice as sd  # type: ignore

        return sd
    except Exception as exc:  # Falta el paquete o la librería PortAudio del sistema
        raise VoiceError(MSG_NO_SOUNDDEVICE) from exc


def _import_numpy():
    try:
        import numpy as np  # type: ignore

        return np
    except Exception as exc:
        raise VoiceError(
            "Falta la librería numpy para procesar el audio. "
            "Ejecuta: .venv/bin/pip install -r requirements.txt"
        ) from exc


def _load_piper():
    """Devuelve (PiperVoice, SynthesisConfig) según la versión instalada de piper-tts."""
    try:
        from piper_tts import PiperVoice, SynthesisConfig  # type: ignore

        return PiperVoice, SynthesisConfig
    except Exception:
        pass
    try:
        from piper import PiperVoice  # type: ignore
    except Exception as exc:
        raise VoiceError(MSG_NO_PIPER) from exc
    SynthesisConfig = None
    try:
        from piper import SynthesisConfig  # type: ignore
    except Exception:
        try:
            from piper.config import SynthesisConfig  # type: ignore
        except Exception:
            SynthesisConfig = None
    return PiperVoice, SynthesisConfig


def _resample(np, samples, source_rate: int, target_rate: int = SAMPLE_RATE):
    audio = np.asarray(samples, dtype="float32").reshape(-1)
    if source_rate == target_rate or audio.size == 0:
        return audio
    duration = audio.size / float(source_rate)
    target_size = max(1, int(round(duration * target_rate)))
    source_positions = np.linspace(0.0, duration, num=audio.size, endpoint=False)
    target_positions = np.linspace(0.0, duration, num=target_size, endpoint=False)
    return np.interp(target_positions, source_positions, audio).astype("float32")


class MicrophoneRecorder:
    """Graba del micrófono por defecto con sounddevice."""

    def __init__(self, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self._stream = None
        self._chunks: list[Any] = []
        self._lock = threading.Lock()
        self._recording = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    def start(self) -> None:
        if self._recording:
            return
        sd = _import_sounddevice()
        try:
            sd.query_devices(kind="input")
        except Exception as exc:
            raise VoiceError(MSG_NO_MIC) from exc

        self._chunks = []

        def callback(indata, frames, time_info, status):  # noqa: ANN001
            with self._lock:
                self._chunks.append(indata.copy())

        try:
            stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                callback=callback,
            )
            stream.start()
        except Exception as exc:
            raise VoiceError(MSG_MIC_OPEN.format(detail=exc)) from exc
        self._stream = stream
        self._recording = True

    def _close_stream(self) -> None:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass

    def stop(self) -> Recording:
        was_recording = self._recording
        self._recording = False
        self._close_stream()
        if not was_recording:
            raise VoiceError("No estaba grabando. Pulsa el micrófono para hablar.")
        np = _import_numpy()
        with self._lock:
            chunks = self._chunks
            self._chunks = []
        if not chunks:
            return Recording(np.zeros(0, dtype="float32"), self.sample_rate)
        audio = np.concatenate([c.reshape(-1) for c in chunks]).astype("float32")
        return Recording(audio, self.sample_rate)

    def cancel(self) -> None:
        self._recording = False
        self._close_stream()
        with self._lock:
            self._chunks = []


class WhisperTranscriber:
    """Pasa el audio a texto con faster-whisper (local, sin internet)."""

    def __init__(self, config: VoiceConfig, base_dir: Path = BASE_DIR):
        self._config = config
        self._base_dir = base_dir
        self._model = None
        self._lock = threading.Lock()

    def _load_model(self):
        try:
            from faster_whisper import WhisperModel  # type: ignore
        except Exception as exc:
            raise VoiceError(MSG_NO_FASTER_WHISPER) from exc

        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            config = self._config
            local = _resolve_whisper_local(config, self._base_dir)
            models_dir = resolve_models_dir(config.whisper_models_dir, self._base_dir)
            try:
                if local is not None:
                    model = WhisperModel(
                        str(local),
                        device=config.whisper_device,
                        compute_type=config.whisper_compute_type,
                    )
                else:
                    models_dir.mkdir(parents=True, exist_ok=True)
                    model = WhisperModel(
                        config.whisper_model.strip(),
                        device=config.whisper_device,
                        compute_type=config.whisper_compute_type,
                        download_root=str(models_dir),
                    )
            except Exception as exc:
                raise VoiceError(
                    MSG_MODEL_LOAD.format(model=config.whisper_model, detail=exc)
                ) from exc
            self._model = model
            return model

    def transcribe(self, recording: Recording) -> str:
        if recording.is_empty:
            return ""
        model = self._load_model()
        np = _import_numpy()
        audio = _resample(np, recording.samples, recording.sample_rate)
        language = self._config.whisper_language.strip()
        language_arg = None if language in ("", "auto") else language
        try:
            segments, _info = model.transcribe(
                audio,
                language=language_arg,
                beam_size=5,
                vad_filter=True,
            )
            pieces = [getattr(segment, "text", "").strip() for segment in segments]
        except Exception as exc:
            raise VoiceError(MSG_TRANSCRIBE.format(detail=exc)) from exc
        return " ".join(piece for piece in pieces if piece).strip()


class PiperSpeaker:
    """Lee un texto con Piper y lo reproduce por los parlantes (todo local)."""

    def __init__(self, config: VoiceConfig, base_dir: Path = BASE_DIR):
        self._config = config
        self._base_dir = base_dir
        self._voice = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._stream = None
        self._stream_lock = threading.Lock()

    @property
    def voice_path(self) -> Path:
        return resolve_piper_voice(self._config.piper_voice, self._base_dir)

    def _load_voice(self):
        voice_path = self.voice_path
        if not voice_path.is_file():
            raise VoiceError(MSG_NO_VOICE_FILE.format(path=voice_path))
        if self._voice is not None:
            return self._voice
        PiperVoice, _SynthesisConfig = _load_piper()
        with self._lock:
            if self._voice is not None:
                return self._voice
            try:
                self._voice = PiperVoice.load(str(voice_path))
            except Exception as exc:
                raise VoiceError(
                    MSG_BAD_VOICE.format(path=voice_path, detail=exc)
                ) from exc
            return self._voice

    def speak(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            return
        _PiperVoice, SynthesisConfig = _load_piper()
        voice = self._load_voice()
        np = _import_numpy()
        sd = _import_sounddevice()

        self._stop_event.clear()
        syn_config = None
        if SynthesisConfig is not None:
            speed = max(0.5, min(2.0, float(self._config.piper_speed or 1.0)))
            try:
                syn_config = SynthesisConfig(length_scale=1.0 / speed)
            except Exception:
                syn_config = None

        stream = None
        try:
            chunks = voice.synthesize(text, syn_config=syn_config)
            for chunk in chunks:
                if self._stop_event.is_set():
                    break
                data = getattr(chunk, "audio_int16_bytes", b"") or b""
                if not data:
                    continue
                audio = np.frombuffer(data, dtype=np.int16)
                if audio.size == 0:
                    continue
                if stream is None:
                    stream = sd.OutputStream(
                        samplerate=int(chunk.sample_rate),
                        channels=1,
                        dtype="int16",
                    )
                    stream.start()
                    with self._stream_lock:
                        self._stream = stream
                for start in range(0, audio.size, 4096):
                    if self._stop_event.is_set():
                        break
                    stream.write(audio[start : start + 4096])
        except VoiceError:
            raise
        except Exception as exc:
            raise VoiceError(MSG_PLAYBACK.format(detail=exc)) from exc
        finally:
            with self._stream_lock:
                self._stream = None
            if stream is not None:
                try:
                    stream.stop()
                except Exception:
                    pass
                try:
                    stream.close()
                except Exception:
                    pass

    def stop(self) -> None:
        self._stop_event.set()
        with self._stream_lock:
            stream = self._stream
        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass


class Transcriber(Protocol):
    def transcribe(self, recording: Recording) -> str: ...


class Speaker(Protocol):
    def speak(self, text: str) -> None: ...

    def stop(self) -> None: ...


class VoiceEngine:
    """Junta micrófono, transcripción y voz. En pruebas se le pasan dobles."""

    def __init__(
        self,
        config: VoiceConfig,
        *,
        recorder: Any = None,
        transcriber: Transcriber | None = None,
        speaker: Speaker | None = None,
        base_dir: Path = BASE_DIR,
    ):
        self.config = config
        self.base_dir = base_dir
        self.recorder = recorder if recorder is not None else MicrophoneRecorder()
        self.transcriber = (
            transcriber if transcriber is not None else WhisperTranscriber(config, base_dir)
        )
        self.speaker = speaker if speaker is not None else PiperSpeaker(config, base_dir)
        self._recording = False

    # ---------- Estado ----------

    @property
    def is_recording(self) -> bool:
        return self._recording

    def input_problem(self) -> str | None:
        """Primer motivo por el que no se puede escuchar, o None si todo está listo."""
        if not self.config.enabled:
            return "La voz está desactivada en config.toml ([voice] enabled = false)."
        if not self.config.input_enabled:
            return "La entrada de voz está desactivada en config.toml ([voice] input_enabled = false)."
        if not _find_spec("sounddevice"):
            return MSG_NO_SOUNDDEVICE
        if not _find_spec("faster_whisper"):
            return MSG_NO_FASTER_WHISPER
        try:
            sd = _import_sounddevice()
            sd.query_devices(kind="input")
        except VoiceError as exc:
            return str(exc)
        except Exception:
            return MSG_NO_MIC
        return None

    def output_problem(self) -> str | None:
        """Primer motivo por el que no se puede hablar, o None si todo está listo."""
        if not self.config.enabled:
            return "La voz está desactivada en config.toml ([voice] enabled = false)."
        if not self.config.output_enabled:
            return "La voz de salida está desactivada en config.toml ([voice] output_enabled = false)."
        if not (_find_spec("piper_tts") or _find_spec("piper")):
            return MSG_NO_PIPER
        voice_path = resolve_piper_voice(self.config.piper_voice, self.base_dir)
        if not voice_path.is_file():
            return MSG_NO_VOICE_FILE.format(path=voice_path)
        if not piper_config_path(voice_path).is_file():
            return (
                f'Falta el archivo de configuración de la voz: "{piper_config_path(voice_path)}". '
                'Ejecuta "bash descargar_voz.sh" para descargarlo.'
            )
        if not _find_spec("sounddevice"):
            return MSG_NO_SOUNDDEVICE
        return None

    def input_model_downloaded(self) -> bool:
        return whisper_model_downloaded(self.config, self.base_dir)

    def startup_notices(self) -> list[str]:
        """Avisos claros para mostrar al abrir Cosmo si falta algo de la voz."""
        notices: list[str] = []
        if not self.config.enabled:
            return notices
        if self.config.input_enabled:
            problem = self.input_problem()
            if problem:
                notices.append(problem)
            elif not self.input_model_downloaded():
                notices.append(
                    MSG_MODEL_NOT_DOWNLOADED.format(
                        model=self.config.whisper_model,
                        path=str(
                            resolve_models_dir(self.config.whisper_models_dir, self.base_dir)
                            / self.config.whisper_model
                        ),
                    )
                )
        if self.config.output_enabled:
            problem = self.output_problem()
            if problem:
                notices.append(problem)
        return notices

    # ---------- Acciones ----------

    def start_recording(self) -> None:
        if not self.config.enabled or not self.config.input_enabled:
            raise VoiceError(MSG_INPUT_DISABLED)
        if self._recording:
            return
        self.stop_speaking()
        try:
            self.recorder.start()
        except VoiceError:
            raise
        except Exception as exc:
            raise VoiceError(MSG_MIC_OPEN.format(detail=exc)) from exc
        self._recording = True

    def stop_recording(self) -> Recording:
        if not self._recording:
            raise VoiceError("No estaba grabando. Pulsa el micrófono para hablar.")
        self._recording = False
        try:
            recording = self.recorder.stop()
        except VoiceError:
            raise
        except Exception as exc:
            raise VoiceError(MSG_MIC_OPEN.format(detail=exc)) from exc
        return recording

    def cancel_recording(self) -> None:
        self._recording = False
        cancel = getattr(self.recorder, "cancel", None)
        if callable(cancel):
            try:
                cancel()
            except Exception:
                pass

    def transcribe(self, recording: Recording) -> str:
        try:
            return (self.transcriber.transcribe(recording) or "").strip()
        except VoiceError:
            raise
        except Exception as exc:
            raise VoiceError(MSG_TRANSCRIBE.format(detail=exc)) from exc

    def speak(self, text: str) -> None:
        if not self.config.enabled or not self.config.output_enabled:
            raise VoiceError(MSG_OUTPUT_DISABLED)
        try:
            self.speaker.speak(text)
        except VoiceError:
            raise
        except Exception as exc:
            raise VoiceError(MSG_PLAYBACK.format(detail=exc)) from exc

    def stop_speaking(self) -> None:
        try:
            self.speaker.stop()
        except Exception:
            pass
