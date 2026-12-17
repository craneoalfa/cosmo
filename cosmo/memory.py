"""Memoria local de Cosmo (etapa 3): datos importantes y conversación reciente.

Todo se guarda en un archivo JSON en la carpeta del usuario
(~/.local/share/cosmo/memory.json por defecto), fuera del repositorio.
No usa internet ni servicios nuevos: leer y escribir el archivo es gratis.

Comandos que entiende Cosmo (escritos o hablados):
- "qué recuerdas de mí" -> muestra los datos guardados.
- "olvida esto" / "olvídalo" -> borra el último dato guardado.
- "olvida <algo>" -> borra los datos (y mensajes) que hablen de eso.
- "olvida todo" -> borra todos los datos y la conversación guardada.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from .config import BASE_DIR, MemoryConfig

MSG_MEMORY_DISABLED = (
    "Tengo la memoria apagada (en config.toml, debajo de [memory], está "
    "enabled = false), así que no estoy guardando nada de lo que me cuentas."
)
MSG_NOTHING_TO_REMEMBER = (
    "Todavía no tengo datos guardados de ti. Cuéntame cómo te llamas, dónde "
    "vives o qué te gusta, y lo recuerdo para la próxima vez."
)
MSG_NOTHING_TO_FORGET = "No tengo datos guardados para olvidar. No borré nada."


class MemoryStoreError(Exception):
    """Falla al leer o escribir la memoria. El mensaje está listo para Gabriel."""


# ---------- Rutas y texto ----------


def resolve_memory_path(path: str) -> Path:
    """Convierte el valor de [memory] path en una ruta absoluta.

    ~ se cambia por la carpeta del usuario. Las rutas relativas se toman desde
    la carpeta de Cosmo (donde está main.py).
    """
    raw = (path or "").strip() or MemoryConfig.path
    expanded = Path(raw).expanduser()
    if not expanded.is_absolute():
        expanded = BASE_DIR / expanded
    return expanded


def normalize_text(text: str) -> str:
    """Minúsculas, sin acentos/ñ y sin puntuación, para comparar textos."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-z0-9\s]", " ", without_accents.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean_fact(text: str) -> str:
    """Deja el dato presentable: sin basura al inicio/final y con mayúscula inicial."""
    text = re.sub(r"\s+", " ", text or "").strip()
    text = text.strip(" .,;:-¡!¿?\"'")
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    if len(text) > 200:
        text = text[:197].rstrip() + "…"
    return text


# ---------- Extracción de datos importantes ----------


# Palabras clave que pueden empezar una frase nueva dentro de un mensaje.
_STARTERS = (
    "me|mi|mis|vivo|soy|tengo|no|trabajo|estudio|estoy|recuerda|acuerdate|"
    "naci|resido|prefiero|amo|puedes|odio|detesto|cumplo|vine|aprende|"
    "tambien|guardate|memoriza"
)

# Se parte el mensaje en frases: por signos, por comas y por " y / pero / aunque"
# cuando lo que sigue parece el comienzo de otro dato.
_CLAUSE_SPLIT_RE = re.compile(
    r"[;!\n]+|\.(?=\s|$)|,\s+"
    r"|(?<=\s)(?:y|e|pero|aunque|ademas|tambien)\s+(?=(?:" + _STARTERS + r")\b)",
    re.IGNORECASE,
)

# Patrones (sobre texto normalizado) de cosas que vale la pena recordar.
_FACT_PATTERNS = (
    re.compile(r"^(me llamo|mi nombre es|puedes llamarme|me dicen)\s+\S"),
    re.compile(
        r"^(vivo en|estoy viviendo en|resido en|soy de|naci en|vine de|"
        r"vivo aqui en|mi casa queda en)\s+\S"
    ),
    re.compile(r"^tengo\s+\d{1,3}\s+anos\b"),
    re.compile(r"^mi cumpleanos\b"),
    re.compile(r"^cumplo anos\b"),
    re.compile(
        r"^(me gusta|me gustan|me encanta|me encantan|amo|me fascina|me fascinan|"
        r"prefiero|me va mejor con|me cae bien|me caen bien)\s+\S"
    ),
    re.compile(r"^(no me gusta|no me gustan|odio|detesto|no soporto)\s+\S"),
    re.compile(r"^mi\s+.+\s+favorit[oa]\s+(es|son)\b"),
    re.compile(
        r"^(trabajo en|trabajo como|trabajo de|estudio|estoy estudiando|"
        r"soy estudiante|estudio en)\b"
    ),
    re.compile(r"^tengo (un|una)\s+\S"),
    re.compile(
        r"^mi (perro|perra|gato|gata|mascota|hijo|hija|novia|novio|esposa|esposo|"
        r"pareja|hermano|hermana|mama|papa|mejor amigo|mejor amiga|jefe|jefa|"
        r"profesor|profesora)\s+(se llama|es|esta|vive)\b"
    ),
    re.compile(r"^(mi correo es|mi telefono es|mi celular es|mi numero es)\b"),
)

# Frases (ya normalizadas, sin acentos) con las que Gabriel pide guardar algo.
_EXPLICIT_PREFIXES = (
    "quiero que recuerdes que",
    "ten en cuenta que",
    "acuerdate de que",
    "no olvides que",
    "guardate esto",
    "guardate que",
    "memoriza esto",
    "memoriza que",
    "aprende que",
    "acuerdate que",
    "recuerda que",
    "recuerda",
    "guardate",
    "memoriza",
)
_EXPLICIT_RE = re.compile(
    r"^(?:" + "|".join(re.escape(p) for p in _EXPLICIT_PREFIXES) + r")\s+(.+)$"
)


def extract_facts(text: str) -> list[str]:
    """Saca de un mensaje los datos que Gabriel cuenta sobre sí mismo.

    Es local y sencillo (sin IA): reconoce frases como "me llamo Gabriel",
    "vivo en Bogotá", "me gusta el café" o "recuerda que...". Devuelve los
    datos ya limpios y sin repetidos.
    """
    facts: list[str] = []
    seen: set[str] = set()
    for clause in _CLAUSE_SPLIT_RE.split(text or ""):
        clause = clause.strip()
        if not clause:
            continue
        normalized = normalize_text(clause)
        if not normalized:
            continue

        # "recuerda que ..." / "acuérdate de que ...": guardar el resto tal cual.
        explicit = _EXPLICIT_RE.match(normalized)
        if explicit:
            # Se recorta la frase original contando las palabras del prefijo, para
            # conservar los acentos de lo que Gabriel dijo.
            prefix_len = 0
            for prefix in _EXPLICIT_PREFIXES:
                if normalized.startswith(prefix + " "):
                    prefix_len = len(prefix.split())
                    break
            words = clause.split()
            if prefix_len and len(words) > prefix_len:
                fact = _clean_fact(" ".join(words[prefix_len:]))
            else:
                fact = _clean_fact(explicit.group(1))
            key = normalize_text(fact)
            if len(key) >= 3 and key not in seen:
                seen.add(key)
                facts.append(fact)
            continue

        if any(pattern.search(normalized) for pattern in _FACT_PATTERNS):
            fact = _clean_fact(clause)
            key = normalize_text(fact)
            if len(key) >= 3 and key not in seen:
                seen.add(key)
                facts.append(fact)
    return facts


# ---------- Comandos de memoria ----------


_STATUS_PHRASES = {
    "que recuerdas de mi",
    "que sabes de mi",
    "que recuerdas sobre mi",
    "que sabes sobre mi",
    "que recuerdas",
    "que sabes",
    "que tienes guardado de mi",
    "que has guardado de mi",
    "que tienes guardado",
    "que memoria tienes",
    "que hay en tu memoria",
    "muestrame tu memoria",
    "muestrame la memoria",
    "muestrame tu memoria de mi",
    "dime que recuerdas de mi",
    "dime que sabes de mi",
    "dime que recuerdas",
    "cuentame que recuerdas de mi",
    "recuerdas algo de mi",
    "que tengo en tu memoria",
    "que recuerdas tu de mi",
}
_STATUS_RE = re.compile(
    r"^(que|dime que|cuentame que|decime que) (recuerdas|sabes)( de mi| sobre mi)?$"
)

_FORGET_ALL_PHRASES = {
    "olvida todo",
    "olvidalo todo",
    "olvida todo de mi",
    "olvida todo sobre mi",
    "olvidate de todo",
    "olvidate todo",
    "olvida toda mi memoria",
    "olvida toda la memoria",
    "olvida tu memoria",
    "olvida lo que sabes de mi",
    "olvida lo que recuerdas de mi",
    "olvida lo que recuerdas",
    "borra toda mi memoria",
    "borra la memoria",
    "borra tu memoria",
    "borra todo lo que recuerdas",
    "borra todo lo que recuerdas de mi",
    "borra todo lo que sabes de mi",
    "borra todo lo que sabes",
    "elimina toda mi memoria",
    "elimina todo lo que sabes de mi",
    "elimina todo lo que recuerdas de mi",
}

_FORGET_LAST_PHRASES = {
    "olvida",
    "olvida esto",
    "olvidalo",
    "olvida eso",
    "olvida esto ultimo",
    "olvida lo ultimo",
    "olvida lo ultimo que te dije",
    "olvida lo que te dije",
    "olvida lo que acabo de decir",
    "olvida lo que dije",
    "olvidate de esto",
    "olvidate de eso",
    "olvidate de lo ultimo",
    "borra esto",
    "borra eso",
    "borra lo ultimo",
}

# Prefijos (ya normalizados, sin acentos) de "olvida <algo>", "olvídate de <algo>",
# "borra lo que recuerdas sobre <algo>", etc. Se revisan del más largo al más corto.
_FORGET_TEXT_PREFIXES = (
    "borra lo que recuerdas sobre",
    "borra lo que recuerdas de",
    "borra lo que sabes sobre",
    "borra lo que sabes de",
    "elimina lo que recuerdas sobre",
    "elimina lo que sabes sobre",
    "borra de tu memoria",
    "elimina de tu memoria",
    "olvidate de",
    "olvidate",
    "olvida",
    "borra",
    "elimina",
)

_STOPWORDS = {
    "que", "que", "mi", "mis", "tu", "tus", "el", "la", "los", "las", "un", "una",
    "unos", "unas", "de", "del", "al", "a", "en", "con", "por", "para", "sobre",
    "lo", "le", "se", "me", "te", "y", "o", "u", "es", "son", "era", "fue",
    "esto", "eso", "esta", "este", "ese", "esa", "muy", "mas", "ya", "si", "no",
    "cuando", "donde", "como", "porque", "todo", "toda", "todos", "todas",
}


def _query_terms(query: str) -> list[str]:
    words = [w for w in normalize_text(query).split() if w and w not in _STOPWORDS]
    return words


def parse_memory_command(text: str) -> tuple[str, str] | None:
    """Reconoce un comando de memoria.

    Devuelve ("status", ""), ("forget_all", ""), ("forget_last", "") o
    ("forget", "<lo que Gabriel quiere olvidar>"), o None si no es un comando.
    """
    raw = (text or "").strip()
    if not raw:
        return None
    norm = normalize_text(raw)
    if not norm:
        return None
    if norm in _STATUS_PHRASES or _STATUS_RE.match(norm):
        return ("status", "")
    if norm in _FORGET_ALL_PHRASES:
        return ("forget_all", "")
    if norm in _FORGET_LAST_PHRASES:
        return ("forget_last", "")
    cleaned = raw.strip(" .,;:¡!¿?")
    for prefix in _FORGET_TEXT_PREFIXES:
        if norm == prefix:
            return ("forget_last", "")
        if not norm.startswith(prefix + " "):
            continue
        # Se recorta la frase original contando palabras, para conservar acentos.
        words = cleaned.split()
        prefix_len = len(prefix.split())
        if len(words) <= prefix_len:
            return ("forget_last", "")
        query = " ".join(words[prefix_len:]).strip(" .,;:¡!¿?\"'")
        query_norm = normalize_text(query)
        if not query_norm:
            return ("forget_last", "")
        if query_norm in _FORGET_ALL_PHRASES or query_norm in (
            "todo",
            "todo de mi",
            "todo sobre mi",
            "toda mi memoria",
            "lo que sabes de mi",
            "lo que recuerdas de mi",
        ):
            return ("forget_all", "")
        if query_norm in (
            "esto",
            "eso",
            "lo ultimo",
            "lo que te dije",
            "lo que acabo de decir",
        ):
            return ("forget_last", "")
        return ("forget", query)
    return None


def _fact_matches(fact_norm: str, query_norm: str, terms: list[str]) -> bool:
    """True si el dato habla de lo que Gabriel pidió olvidar."""
    if not query_norm or not fact_norm:
        return False
    if query_norm in fact_norm:
        return True
    if not terms:
        return False
    # Palabras sencillas que en la memoria pueden estar escritas de otra forma.
    synonyms = {
        "nombre": ("me llamo", "mi nombre"),
        "llamo": ("me llamo",),
        "vivo": ("vivo", "viviendo", "resido", "soy de"),
        "vives": ("vivo",),
        "vivienda": ("vivo", "resido", "casa"),
        "gusta": ("me gusta", "me gustan", "me encanta", "me encantan"),
        "gustan": ("me gusta", "me gustan", "me encanta", "me encantan"),
        "cumpleanos": ("cumpleanos", "cumplo anos"),
        "edad": ("tengo", "anos"),
    }
    for term in terms:
        options = synonyms.get(term, (term,))
        if not any(option in fact_norm for option in options):
            return False
    return True


def _message_matches(message_norm: str, query_norm: str, terms: list[str]) -> bool:
    if not query_norm or not message_norm:
        return False
    if query_norm in message_norm:
        return True
    return bool(terms) and all(term in message_norm for term in terms)


# ---------- Motor de memoria ----------


class MemoryEngine:
    """Lee, guarda y consulta la memoria de Cosmo en un archivo JSON local."""

    def __init__(self, config: MemoryConfig | None = None, *, path: Path | str | None = None):
        self._config = config or MemoryConfig()
        self._path = Path(path) if path is not None else resolve_memory_path(self._config.path)
        self._facts: list[dict[str, str]] = []
        self._conversation: list[dict[str, str]] = []
        self._notices: list[str] = []
        self._loaded = False
        self._warned_write = False

    # ----- Propiedades -----

    @property
    def enabled(self) -> bool:
        return self._config.enabled

    @property
    def path(self) -> Path:
        return self._path

    @property
    def facts(self) -> list[str]:
        if not self._config.enabled:
            return []
        self.load()
        return [fact["text"] for fact in self._facts]

    @property
    def conversation(self) -> list[dict[str, str]]:
        if not self._config.enabled:
            return []
        self.load()
        return list(self._conversation)

    # ----- Cargar y guardar -----

    def startup_notices(self) -> list[str]:
        """Avisos claros para mostrar al abrir Cosmo (archivo dañado, sin permiso...)."""
        self.load()
        return list(self._notices)

    def load(self) -> None:
        """Lee el archivo de memoria. Nunca lanza error: deja un aviso si falla."""
        if self._loaded:
            return
        self._loaded = True
        self._notices = []

        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self._notices.append(
                f"No pude crear la carpeta de mi memoria ({self._path.parent}): {exc}. "
                "Seguiré conversando, pero no podré recordar entre sesiones. Revisa el "
                "valor de \"path\" en [memory] de config.toml."
            )
            return

        if not self._path.exists():
            return

        try:
            raw = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            self._notices.append(
                f"No pude leer mi memoria en {self._path}: {exc}. Seguiré conversando, "
                "pero no podré recordar lo de antes hasta que se pueda leer ese archivo."
            )
            return

        try:
            data = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError as exc:
            self._backup_corrupt_file()
            self._notices.append(
                f"No pude leer mi memoria en {self._path} porque el archivo estaba dañado "
                f"({exc.msg}). Guardé una copia de respaldo y empecé una memoria nueva."
            )
            return

        if not isinstance(data, dict):
            self._backup_corrupt_file()
            self._notices.append(
                f"No pude leer mi memoria en {self._path} porque el archivo no tiene el "
                "formato esperado. Guardé una copia de respaldo y empecé una memoria nueva."
            )
            return

        facts_raw = data.get("facts")
        conversation_raw = data.get("conversation")
        facts: list[dict[str, str]] = []
        if isinstance(facts_raw, list):
            for item in facts_raw:
                if isinstance(item, dict) and isinstance(item.get("text"), str):
                    text = item["text"].strip()
                    if text:
                        facts.append(
                            {
                                "text": text,
                                "added": str(item.get("added") or ""),
                            }
                        )
                elif isinstance(item, str) and item.strip():
                    facts.append({"text": item.strip(), "added": ""})
        conversation: list[dict[str, str]] = []
        if isinstance(conversation_raw, list):
            for item in conversation_raw:
                if (
                    isinstance(item, dict)
                    and item.get("role") in ("user", "assistant")
                    and isinstance(item.get("text"), str)
                    and item["text"].strip()
                ):
                    conversation.append(
                        {
                            "role": item["role"],
                            "text": item["text"],
                            "time": str(item.get("time") or ""),
                        }
                    )

        self._facts = self._trim_facts(facts)
        self._conversation = self._trim_conversation(conversation)

    def _backup_corrupt_file(self) -> None:
        """Guarda una copia del archivo dañado antes de empezar de cero."""
        try:
            backup = self._path.with_name(self._path.name + ".bak")
            shutil.copyfile(self._path, backup)
        except OSError:
            pass

    def _trim_facts(self, facts: list[dict[str, str]]) -> list[dict[str, str]]:
        limit = max(1, self._config.max_facts)
        return facts[-limit:]

    def _trim_conversation(
        self, conversation: list[dict[str, str]]
    ) -> list[dict[str, str]]:
        limit = max(0, self._config.conversation_messages)
        if limit == 0:
            return []
        return conversation[-limit:]

    def _save(self) -> str | None:
        """Escribe la memoria en disco. Devuelve un aviso si no se pudo."""
        payload = {
            "version": 1,
            "facts": self._facts,
            "conversation": self._conversation,
        }
        tmp = self._path.with_name(self._path.name + ".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            os.replace(tmp, self._path)
        except OSError as exc:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            return (
                f"No pude guardar tu memoria en {self._path}: {exc}. Lo que me "
                "cuentes ahora no quedará guardado para la próxima vez. Revisa el "
                "valor de \"path\" en [memory] de config.toml y los permisos de esa carpeta."
            )
        return None

    def _warn_write_once(self, warning: str | None) -> str | None:
        if not warning or self._warned_write:
            return None
        self._warned_write = True
        return warning

    # ----- Recordar -----

    def _add_fact(self, text: str) -> bool:
        fact = _clean_fact(text)
        key = normalize_text(fact)
        if len(key) < 3:
            return False
        if any(normalize_text(existing["text"]) == key for existing in self._facts):
            return False
        self._facts.append({"text": fact, "added": _now()})
        self._facts = self._trim_facts(self._facts)
        return True

    def remember_user_text(self, text: str) -> str | None:
        """Guarda los datos importantes del mensaje y lo agrega a la conversación.

        Devuelve un aviso en español si no se pudo escribir el archivo (una sola vez).
        """
        if not self._config.enabled:
            return None
        self.load()
        changed = False
        for fact in extract_facts(text):
            if self._add_fact(fact):
                changed = True

        if self._config.conversation_messages > 0:
            self._conversation.append(
                {"role": "user", "text": text, "time": _now()}
            )
            self._conversation = self._trim_conversation(self._conversation)
            changed = True
        elif self._conversation:
            self._conversation = []
            changed = True

        if not changed:
            return None
        return self._warn_write_once(self._save())

    def remember_assistant_text(self, text: str) -> str | None:
        """Agrega la respuesta de Cosmo a la conversación guardada."""
        if not self._config.enabled:
            return None
        self.load()
        if self._config.conversation_messages <= 0 or not (text or "").strip():
            return None
        self._conversation.append(
            {"role": "assistant", "text": text, "time": _now()}
        )
        self._conversation = self._trim_conversation(self._conversation)
        return self._warn_write_once(self._save())

    # ----- Usar los recuerdos -----

    def context(self, max_chars: int | None = None) -> str:
        """Bloque corto con los recuerdos para el cerebro (con límite de tamaño).

        Si no hay datos guardados, devuelve "" (no se agrega nada al contexto).
        """
        if not self._config.enabled:
            return ""
        self.load()
        if not self._facts:
            return ""
        limit = self._config.max_context_chars if max_chars is None else max_chars
        limit = max(0, int(limit))
        header = (
            "Memoria de Cosmo: datos que Gabriel te contó antes. Úsalos cuando "
            "vengan al caso, sin repetirlos de más:"
        )
        if limit <= len(header) + 3:
            return header[:limit]
        used = len(header)
        lines: list[str] = []
        # Primero los más recientes; si no caben todos, se dejan los últimos.
        for fact in reversed(self._facts[-max(1, self._config.max_facts):]):
            line = f"\n- {fact['text']}"
            if used + len(line) > limit:
                continue
            lines.append(line)
            used += len(line)
        if not lines:
            return header
        lines.reverse()
        return header + "".join(lines)

    def load_conversation(self) -> list[tuple[str, str]]:
        """Conversación reciente guardada, como pares (rol, texto)."""
        if not self._config.enabled:
            return []
        self.load()
        limit = max(0, self._config.conversation_messages)
        if limit == 0:
            return []
        return [
            (item["role"], item["text"]) for item in self._conversation[-limit:]
        ]

    # ----- Comandos -----

    def describe(self) -> str:
        """Respuesta para \"qué recuerdas de mí\"."""
        self.load()
        facts = [fact["text"] for fact in self._facts]
        messages = (
            len(self._conversation)
            if self._config.conversation_messages > 0
            else 0
        )
        if not facts and not messages:
            return MSG_NOTHING_TO_REMEMBER
        parts: list[str] = []
        if facts:
            listed = "\n".join(f"• {fact}" for fact in facts)
            parts.append(f"Esto es lo que recuerdo de ti:\n{listed}")
        else:
            parts.append("Todavía no tengo datos fijos de ti.")
        if messages:
            parts.append(
                f"También recuerdo los últimos {messages} mensajes de nuestra conversación."
                if messages != 1
                else "También recuerdo el último mensaje de nuestra conversación."
            )
        return "\n\n".join(parts)

    def forget_last(self) -> str:
        """Borra el último dato guardado. Dice claramente qué borró."""
        self.load()
        if not self._facts:
            return MSG_NOTHING_TO_FORGET
        removed = self._facts.pop()
        warning = self._warn_write_once(self._save())
        reply = f"Listo, olvidé esto: «{removed['text']}»."
        if warning:
            reply += f"\nAviso: {warning}"
        return reply

    def forget_matching(self, query: str) -> str:
        """Borra los datos (y mensajes) que hablen de lo que Gabriel pidió olvidar."""
        self.load()
        query = (query or "").strip()
        query_norm = normalize_text(query)
        terms = _query_terms(query)
        if not query_norm:
            return MSG_NOTHING_TO_FORGET

        kept_facts: list[dict[str, str]] = []
        removed_facts: list[str] = []
        for fact in self._facts:
            if _fact_matches(normalize_text(fact["text"]), query_norm, terms):
                removed_facts.append(fact["text"])
            else:
                kept_facts.append(fact)

        kept_messages: list[dict[str, str]] = []
        removed_messages = 0
        for item in self._conversation:
            if _message_matches(normalize_text(item["text"]), query_norm, terms):
                removed_messages += 1
            else:
                kept_messages.append(item)

        if not removed_facts and not removed_messages:
            return (
                f"No encontré nada sobre «{query}» en mi memoria. No borré nada. "
                "Dime «qué recuerdas de mí» para ver lo que tengo guardado."
            )

        self._facts = kept_facts
        self._conversation = kept_messages
        warning = self._warn_write_once(self._save())

        if removed_facts:
            listed = "\n".join(f"• {fact}" for fact in removed_facts)
            lines = [f"Listo, olvidé esto:\n{listed}"]
        else:
            lines = [
                f"No tenía un dato fijo sobre «{query}», pero borré lo que había en la conversación."
            ]
        if removed_messages == 1:
            lines.append("También borré 1 mensaje de la conversación donde lo mencionabas.")
        elif removed_messages > 1:
            lines.append(
                f"También borré {removed_messages} mensajes de la conversación donde lo mencionabas."
            )
        reply = "\n".join(lines)
        if warning:
            reply += f"\nAviso: {warning}"
        return reply

    def forget_all(self) -> str:
        """Borra todos los datos y la conversación guardada."""
        self.load()
        n_facts = len(self._facts)
        n_messages = len(self._conversation)
        if not n_facts and not n_messages:
            return MSG_NOTHING_TO_FORGET
        self._facts = []
        self._conversation = []
        warning = self._warn_write_once(self._save())
        if n_facts and n_messages:
            detail = f"{n_facts} dato(s) y {n_messages} mensaje(s) de la conversación"
        elif n_facts:
            detail = f"{n_facts} dato(s)"
        else:
            detail = f"{n_messages} mensaje(s) de la conversación"
        reply = f"Listo. Borré toda mi memoria de ti: {detail}."
        if warning:
            reply += f"\nAviso: {warning}"
        return reply

    def handle_command(self, text: str) -> str | None:
        """Si el texto es un comando de memoria, lo hace y devuelve la respuesta."""
        parsed = parse_memory_command(text)
        if parsed is None:
            return None
        if not self._config.enabled:
            return MSG_MEMORY_DISABLED
        action, argument = parsed
        if action == "status":
            return self.describe()
        if action == "forget_all":
            return self.forget_all()
        if action == "forget_last":
            return self.forget_last()
        return self.forget_matching(argument)
