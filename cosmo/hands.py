"""Manos de Cosmo (etapa 4): acciones en el computador con lista blanca.

El cerebro NO ejecuta nada. Solo pide una acción (una "herramienta") y esta
parte la valida antes de ejecutar:

- "abrir_app": abre un programa de la lista permitida en [hands.apps].
- "buscar_archivos": busca archivos por nombre (solo lectura), con límite de
  resultados y de tiempo.

Reglas de seguridad:
- Solo se ejecutan herramientas de la lista blanca. Nunca se corre un comando
  de shell inventado por el modelo: los comandos salen de la configuración y se
  lanzan sin shell (subprocess.Popen con lista de argumentos, shell=False).
- Cualquier acción que abra algo, cierre, borre o envíe algo pide confirmación
  primero ("¿Abro la calculadora? (sí o no)") y solo se ejecuta si Gabriel dice
  que sí. Buscar archivos es solo lectura y no abre nada, así que no pregunta.
- Si la acción no está permitida o falta un dato, se responde en español claro
  sin ejecutar nada.

Camino para después:
- Correo (etapa 5): agregar aquí una herramienta "enviar_correo" que siempre
  pida confirmación y que use el cliente de correo del sistema; nunca mandar
  nada sin un "sí" explícito de Gabriel.
- Windows: ver TODO_WINDOWS en _launch_process y en resolve/search_dirs.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .config import BASE_DIR, HandsConfig
from .memory import normalize_text

MSG_HANDS_DISABLED = (
    "Tengo las manos apagadas. Si quieres que pueda abrir programas y buscar "
    "archivos, pon enabled = true debajo de [hands] en config.toml y vuelve a abrir Cosmo."
)

# Nombres cariñosos para los programas más comunes. "musica" es el reproductor.
APP_DISPLAY = {
    "calculadora": "la calculadora",
    "navegador": "el navegador",
    "musica": "el reproductor de música",
    "editor": "el editor de texto",
}

# Alias que Gabriel puede decir (sin tildes, en minúsculas) para cada programa.
# El primero es el nombre canónico que se usa por defecto en [hands.apps].
APP_ALIASES: dict[str, tuple[str, ...]] = {
    "calculadora": ("calculadora", "calcu", "calculator"),
    "navegador": ("navegador", "navegador web", "navegador de internet", "explorador", "browser"),
    "musica": ("musica", "reproductor de musica", "reproductor", "player"),
    "editor": ("editor", "editor de texto", "bloc de notas", "bloc", "libreta", "notas"),
}

ARTICLE_RE = re.compile(r"^(?:el|la|los|las|un|una|unos|unas|mi)\s+")
OPEN_RE = re.compile(
    r"^(?:abre|abreme|abrir|lanza|lanzame|inicia|iniciar|ejecuta|ejecutar)\s+(?P<target>.+)$"
)
SEARCH_RE = re.compile(
    r"^(?:busca|buscame|buscar|encuentra|encontrame|localiza|localizame)\s+"
    r"(?:(?:el|los|las|un|una|unos|unas)\s+)?"
    r"(?:archivos?|documentos?|carpetas?)"
    r"(?:\s+(?P<q>.+))?$"
)
MUSIC_RE = re.compile(
    r"^(?:pon|ponme|reproduce|reprod[uú]?ceme|toca|tocame|inicia|iniciar)\s+"
    r"(?:algo de\s+|un poco de\s+|la\s+|mi\s+|unas?\s+)?(?:musica|el reproductor)(?:\s+.*)?$"
)

TRAILING_TEXT_RE = re.compile(
    r"\s+(?:por favor|porfa|gracias|ya|ahora|en mi computador|en el computador|en mi pc|en el pc)$"
)
SEARCH_PREFIX_RE = re.compile(
    r"^(?:que\s+se\s+llame(?:n)?|que\s+se\s+llama(?:n)?|que\s+contenga(?:n)?|que\s+tenga(?:n)?|"
    r"llamados?|llamadas?|de\s+nombre|del|de\s+la|de\s+los|de\s+las|de)\s+"
)

# Lo que se acepta como "sí" o "no" cuando Cosmo está esperando confirmación.
YES_WORDS = {
    "si", "sip", "claro", "dale", "hazlo", "hagale", "listo", "afirmativo",
    "ok", "okay", "perfecto", "deacuerdo", "de una", "porfa si", "si senor",
}
NO_WORDS = {"no", "nel", "nop", "cancela", "cancelar", "cancelo", "cancelalo", "dejalo"}
NO_PHRASES = {
    "no gracias", "no por ahora", "mejor no", "no lo hagas", "no hazlo",
    "no, gracias", "no, por ahora", "dejalo asi", "no la abras", "no lo abras",
}

TOOL_ALIASES = {
    "abrir_app": "abrir_app",
    "abrir app": "abrir_app",
    "open_app": "abrir_app",
    "abrir_programa": "abrir_app",
    "buscar_archivos": "buscar_archivos",
    "buscar archivos": "buscar_archivos",
    "search_files": "buscar_archivos",
    "buscar": "buscar_archivos",
}

# Caracteres que no se aceptan en los comandos de [hands.apps]: nunca queremos
# que un comando pase por el shell.
_FORBIDDEN_COMMAND_CHARS = re.compile(r"[;|&`$<>\n\r]")


@dataclass(frozen=True)
class ActionRequest:
    """Una acción pedida por el cerebro o por un comando directo de Gabriel."""

    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class _PendingAction:
    app: str
    argv: tuple[str, ...]


def split_command(command: str) -> list[str] | None:
    """Separa un comando de [hands.apps] en argumentos, sin pasar por el shell.

    Devuelve None si el comando está vacío, tiene caracteres peligrosos o está
    mal escrito.
    """
    if not isinstance(command, str):
        return None
    text = command.strip()
    if not text or _FORBIDDEN_COMMAND_CHARS.search(text):
        return None
    try:
        argv = shlex.split(text, posix=True)
    except ValueError:
        return None
    if not argv:
        return None
    return argv


def normalize_app_name(name: str) -> str:
    """Pasa a minúsculas, sin tildes, sin artículo inicial ("la calculadora")."""
    norm = normalize_text(name).strip()
    norm = re.sub(r"\s+", " ", norm)
    norm = ARTICLE_RE.sub("", norm).strip()
    return norm


def _alias_group(name: str) -> str | None:
    for canonical, aliases in APP_ALIASES.items():
        if name == canonical or name in aliases:
            return canonical
    return None


def resolve_app(name: str, configured_keys: Any = ()) -> str:
    """Convierte lo que dice Gabriel ("la calculadora") en el nombre de la lista."""
    norm = normalize_app_name(name)
    keys = [str(k).strip() for k in configured_keys]
    keys_norm = {normalize_text(k): k for k in keys}
    if norm in keys:
        return norm
    if norm in keys_norm:
        return keys_norm[norm]
    group = _alias_group(norm)
    if group is not None:
        if group in keys:
            return group
        for alias in APP_ALIASES[group]:
            if alias in keys:
                return alias
            if normalize_text(alias) in keys_norm:
                return keys_norm[normalize_text(alias)]
        return group
    return norm


def _clean_target(target: str) -> str:
    target = TRAILING_TEXT_RE.sub("", target).strip()
    target = ARTICLE_RE.sub("", target).strip()
    return target


def _clean_query(query: str) -> str:
    q = query.strip().strip(" :")
    q = TRAILING_TEXT_RE.sub("", q).strip()
    q = re.sub(r"\s+(?:por favor|porfa|gracias)$", "", q).strip()
    if q in ("por favor", "porfa", "gracias"):
        return ""
    q = SEARCH_PREFIX_RE.sub("", q).strip()
    q = q.strip("\"'")
    return q


def parse_hands_command(text: str, app_names: Any = None) -> ActionRequest | None:
    """Reconoce pedidos directos como "abre la calculadora" o "busca el archivo X".

    Devuelve la acción pedida o None si el texto es charla normal (en ese caso
    sigue su camino al cerebro). No ejecuta nada.
    """
    norm = normalize_text(text).strip()
    if not norm:
        return None

    if MUSIC_RE.match(norm):
        return ActionRequest("abrir_app", {"app": "musica"})

    found = SEARCH_RE.match(norm)
    if found:
        query = _clean_query(found.group("q") or "")
        return ActionRequest("buscar_archivos", {"texto": query})

    found = OPEN_RE.match(norm)
    if found:
        target = _clean_target(found.group("target"))
        if not target:
            return None
        keys = [str(k).strip() for k in app_names] if app_names is not None else []
        group = _alias_group(target)
        if target in keys or normalize_text(target) in {normalize_text(k) for k in keys}:
            return ActionRequest("abrir_app", {"app": target})
        if group is not None:
            return ActionRequest("abrir_app", {"app": group})
        if app_names is None and target in APP_ALIASES:
            return ActionRequest("abrir_app", {"app": target})
        return None
    return None


def parse_yes_no(text: str) -> bool | None:
    """True si Gabriel dijo que sí, False si dijo que no, None si es otra cosa."""
    norm = normalize_text(text).strip()
    if not norm:
        return None
    words = norm.split()
    if norm in NO_PHRASES:
        return False
    if words[0] in NO_WORDS:
        return False if len(words) <= 5 else None
    if words[0] in YES_WORDS or norm in YES_WORDS:
        return True
    if len(words) <= 4 and words[0] == "si":
        return True
    if len(words) <= 5 and norm.startswith("si, "):
        return True
    return None


def _normalize_tool(tool: str) -> str:
    norm = normalize_text(tool).replace("-", "_")
    norm = re.sub(r"_+", "_", norm).strip("_")
    return TOOL_ALIASES.get(norm, norm)


def _first_text(args: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _extract_json_dict(text: str) -> tuple[dict[str, Any], int, int] | None:
    """Busca el primer objeto JSON con "tool" (o "herramienta") dentro de text."""
    decoder = json.JSONDecoder()
    index = 0
    while True:
        start = text.find("{", index)
        if start == -1:
            return None
        try:
            obj, end = decoder.raw_decode(text, start)
        except ValueError:
            index = start + 1
            continue
        if isinstance(obj, dict) and ("tool" in obj or "herramienta" in obj):
            return obj, start, end
        index = end


def parse_brain_action(text: str) -> tuple[ActionRequest | None, str]:
    """Lee una acción pedida por el cerebro en el formato ACCION: {...}.

    Devuelve (acción, texto_limpio). Si el cerebro no pidió ninguna acción,
    devuelve (None, texto original).
    """
    if not text:
        return None, text
    stripped = text.strip()
    upper = stripped.upper()
    has_marker = "ACCION" in upper or "ACCIÓN" in upper
    looks_like_json = stripped.startswith("{") or stripped.startswith("```")
    mentions_tool = '"tool"' in stripped or '"herramienta"' in stripped
    if not (has_marker or looks_like_json or mentions_tool):
        return None, text

    found = _extract_json_dict(stripped)
    if found is None:
        return None, text
    obj, start, end = found
    tool = obj.get("tool", obj.get("herramienta"))
    if not isinstance(tool, str) or not tool.strip():
        return None, text
    args = obj.get("args", obj.get("argumentos", obj.get("datos")))
    if not isinstance(args, dict):
        args = {}
        for key in ("app", "programa", "nombre", "aplicacion", "aplicación", "texto", "query", "busqueda", "búsqueda"):
            if key in obj and isinstance(obj[key], str):
                args[key] = obj[key]
    cleaned = (stripped[:start] + stripped[end:]).strip()
    # Quita el "ACCION:" suelto y las cercas de código que queden.
    cleaned = re.sub(r"(?i)\bacci[oó]n\s*:?", "", cleaned).strip()
    cleaned = re.sub(r"```[a-zA-Z]*", "", cleaned).strip()
    cleaned = cleaned.strip("`").strip()
    if cleaned.lower() in ("json", ""):
        cleaned = ""
    return ActionRequest(tool.strip(), {str(k): v for k, v in args.items()}), cleaned


def looks_like_brain_action(text: str) -> bool:
    """Mientras el cerebro escribe, ¿lo que va parece una acción?

    Se usa para no mostrar el JSON de la acción en el chat mientras llega.
    """
    stripped = text.lstrip()
    if not stripped:
        return True
    upper = stripped.upper()
    return upper.startswith("ACCION") or upper.startswith("ACCIÓN") or stripped.startswith("{") or stripped.startswith("```")


def _launch_process(argv: list[str]) -> None:
    """Lanza un programa permitido sin pasar por el shell."""
    if sys.platform == "win32":
        # TODO_WINDOWS: cuando llegue la etapa de Windows, usar os.startfile o
        # subprocess con CREATE_NEW_PROCESS_GROUP. Por ahora no se ha probado.
        pass
    subprocess.Popen(
        argv,
        shell=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        close_fds=True,
    )


def resolve_search_dirs(search_dirs: Any) -> list[Path]:
    """Convierte las carpetas de búsqueda en rutas reales (~ = carpeta personal)."""
    result: list[Path] = []
    for raw in search_dirs or ():
        if not isinstance(raw, str) or not raw.strip():
            continue
        path = Path(os.path.expanduser(raw.strip()))
        if not path.is_absolute():
            path = BASE_DIR / path
        result.append(path)
    return result


def search_files(
    query: str,
    dirs: list[Path],
    *,
    max_results: int = 10,
    timeout: float = 4.0,
    clock: Callable[[], float] = time.monotonic,
) -> tuple[list[Path], bool]:
    """Busca archivos por nombre (solo lectura). Devuelve (resultados, ¿se acabó el tiempo?).

    - No entra en carpetas ocultas (las que empiezan con punto) ni sigue enlaces.
    - No distingue mayúsculas ni tildes.
    - Se detiene al llegar a max_results o al pasar timeout segundos.
    """
    needle = normalize_text(query)
    results: list[Path] = []
    if not needle:
        return results, False
    timed_out = False
    deadline = clock() + timeout

    def out_of_time() -> bool:
        return clock() >= deadline

    for base in dirs:
        if timed_out:
            break
        try:
            if not base.is_dir():
                continue
        except OSError:
            continue
        try:
            walker = os.walk(base, followlinks=False)
            for root, dirnames, filenames in walker:
                if out_of_time():
                    timed_out = True
                    break
                dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
                for filename in sorted(filenames):
                    if filename.startswith("."):
                        continue
                    if out_of_time():
                        timed_out = True
                        break
                    if needle in normalize_text(filename):
                        results.append(Path(root) / filename)
                        if len(results) >= max_results:
                            return results, False
                if timed_out:
                    break
        except OSError:
            continue
    return results, timed_out


class HandsEngine:
    """Ejecuta (con permiso de Gabriel) las herramientas de la lista blanca."""

    def __init__(
        self,
        config: HandsConfig,
        *,
        launcher: Callable[[list[str]], None] | None = None,
        which: Callable[[str], str | None] = shutil.which,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._config = config
        self._launcher = launcher or _launch_process
        self._which = which
        self._clock = clock
        self._pending: _PendingAction | None = None

    @property
    def config(self) -> HandsConfig:
        return self._config

    @property
    def enabled(self) -> bool:
        return bool(self._config.enabled)

    @property
    def has_pending(self) -> bool:
        return self._pending is not None

    # ---------- Avisos de arranque ----------

    def startup_notices(self) -> list[str]:
        """Avisos claros si falta un programa o una carpeta de búsqueda."""
        if not self._config.enabled:
            return []
        notices: list[str] = []
        for name, command in self._config.apps.items():
            argv = split_command(command)
            if argv is None:
                notices.append(
                    f'El comando de "{name}" en [hands.apps] no es válido: "{command}". '
                    'Escribe solo el programa y sus argumentos, sin ; | & > < ni $.'
                )
                continue
            if self._which(argv[0]) is None:
                notices.append(
                    f'No encontré el programa "{argv[0]}" para abrir {self._display(name)}. '
                    'Revisa [hands.apps] en config.toml; mientras tanto no podré abrir ese programa.'
                )
        dirs = resolve_search_dirs(self._config.search_dirs)
        if self._config.search_dirs and not any(_is_dir(path) for path in dirs):
            carpetas = ", ".join(str(path) for path in dirs)
            notices.append(
                f"Ninguna de las carpetas de búsqueda de [hands] existe ({carpetas}). "
                'Revisa search_dirs en config.toml; mientras tanto no podré buscar archivos.'
            )
        return notices

    # ---------- Lo que se le muestra al cerebro ----------

    def tool_description(self) -> str:
        """Texto corto para la personalidad del cerebro con las herramientas permitidas."""
        if not self._config.enabled:
            return ""
        apps = ", ".join(self._config.apps.keys()) or "ninguna"
        return (
            "Herramientas para actuar en el computador (etapa 4):\n"
            "Puedes pedirle a la aplicación que haga algo en el computador, pero tú no lo "
            "haces: propones la acción y la aplicación la revisa, pide permiso a Gabriel y "
            "la ejecuta (o no).\n"
            "Cuando Gabriel te pida abrir un programa, poner música o buscar un archivo, "
            "responde ÚNICAMENTE con una línea con este formato, sin texto extra y sin "
            "cercas de código:\n"
            'ACCION: {"tool": "abrir_app", "args": {"app": "calculadora"}}\n'
            "Herramientas permitidas:\n"
            f'- "abrir_app": abre un programa de la lista permitida. "args" lleva '
            '{"app": "<nombre>"}. Programas permitidos: ' + apps + ".\n"
            '- "buscar_archivos": busca archivos por nombre en las carpetas permitidas '
            '(solo lectura). "args" lleva {"texto": "<nombre o parte del nombre>"}.\n'
            "Reglas:\n"
            "- No inventes herramientas, programas ni argumentos que no estén aquí.\n"
            "- Nunca digas que ya abriste o buscaste algo: la aplicación se encarga y te "
            "dirá qué responder. Si la aplicación no lo hizo, no lo hiciste.\n"
            "- Si Gabriel solo conversa o pregunta algo que no es una acción, responde "
            "normal (sin ACCION).\n"
        )

    # ---------- Entrada de Gabriel ----------

    def handle_user_text(self, text: str) -> str | None:
        """Atiende confirmaciones ("sí"/"no") y pedidos directos ("abre ...").

        Devuelve la respuesta de Cosmo, o None si el texto no es para las manos
        (en ese caso sigue su camino normal al cerebro).
        """
        if not self._config.enabled:
            return None
        stripped = (text or "").strip()
        if not stripped:
            return None

        if self._pending is not None:
            answer = parse_yes_no(stripped)
            if answer is not None:
                return self.answer_confirmation(answer)
            # Cambió de tema: se cancela la pregunta y se sigue normal.
            self._pending = None

        request = parse_hands_command(stripped, self._config.apps.keys())
        if request is None:
            return None
        return self.request_action(request.tool, request.args)

    def answer_confirmation(self, affirmative: bool) -> str | None:
        """Responde al "sí" o "no" de Gabriel sobre la acción pendiente."""
        pending = self._pending
        self._pending = None
        if pending is None:
            return None
        if not affirmative:
            return f"Listo, no abrí {self._display(pending.app)}."
        return self._execute_open(pending.app, list(pending.argv))

    def cancel_pending(self) -> None:
        self._pending = None

    def request_action(self, tool: str, args: dict[str, Any] | None = None) -> str:
        """Valida una acción pedida por el cerebro o por un comando directo."""
        if not self._config.enabled:
            return MSG_HANDS_DISABLED
        name = _normalize_tool(str(tool or ""))
        if not name:
            return "No entendí qué acción quieres que haga."
        if name == "abrir_app":
            return self._request_open_app(dict(args or {}))
        if name == "buscar_archivos":
            return self._request_search(dict(args or {}))
        return (
            f'No puedo hacer eso: "{tool}" no es una herramienta permitida. '
            "Solo puedo abrir programas de la lista permitida y buscar archivos por nombre."
        )

    # ---------- Herramienta: abrir programa ----------

    def _display(self, app: str) -> str:
        return APP_DISPLAY.get(app, f'"{app}"')

    def _allowed_list(self) -> str:
        names = list(self._config.apps.keys())
        if not names:
            return "ninguno (revisa [hands.apps] en config.toml)"
        return ", ".join(names)

    def _request_open_app(self, args: dict[str, Any]) -> str:
        raw_app = _first_text(args, ("app", "programa", "nombre", "aplicacion", "aplicación"))
        if raw_app is None:
            return (
                "¿Qué programa quieres que abra? Puedo abrir: "
                f"{self._allowed_list()}."
            )
        app = resolve_app(raw_app, self._config.apps.keys())
        if app not in self._config.apps:
            return (
                f"No puedo abrir \"{raw_app}\": no está en la lista de programas permitidos. "
                f"Puedo abrir: {self._allowed_list()}. Si quieres agregarlo, escríbelo en "
                "[hands.apps] de config.toml."
            )
        command = self._config.apps[app]
        argv = split_command(command)
        if argv is None:
            return (
                f'No puedo abrir {self._display(app)}: el comando de "{app}" en [hands.apps] '
                "no es válido. Revisa config.toml."
            )
        if self._which(argv[0]) is None:
            return (
                f'No encontré el programa "{argv[0]}" para abrir {self._display(app)}. '
                "Revisa [hands.apps] en config.toml y mira que esté instalado en tu computador."
            )
        if self._config.confirm:
            self._pending = _PendingAction(app=app, argv=tuple(argv))
            return f"¿Abro {self._display(app)}? (sí o no)"
        return self._execute_open(app, argv)

    def _execute_open(self, app: str, argv: list[str]) -> str:
        try:
            self._launcher(list(argv))
        except FileNotFoundError:
            return (
                f'No encontré el programa "{argv[0]}" para abrir {self._display(app)}. '
                "Revisa [hands.apps] en config.toml."
            )
        except PermissionError:
            return (
                f'No tengo permiso para ejecutar "{argv[0]}" y abrir {self._display(app)}. '
                "Revisa [hands.apps] en config.toml."
            )
        except Exception as exc:  # Red de seguridad: la app nunca se cae
            return (
                f"No pude abrir {self._display(app)}: {exc}. "
                "Revisa [hands.apps] en config.toml."
            )
        return f"Listo, abrí {self._display(app)}."

    # ---------- Herramienta: buscar archivos ----------

    def _request_search(self, args: dict[str, Any]) -> str:
        query = _first_text(args, ("texto", "query", "nombre", "busqueda", "búsqueda", "archivo"))
        if query is None:
            return (
                "¿Qué archivo quieres que busque? Dime el nombre o una parte, "
                "por ejemplo: busca el archivo del arriendo."
            )
        query = query.strip().strip("\"'")
        if not query:
            return (
                "¿Qué archivo quieres que busque? Dime el nombre o una parte, "
                "por ejemplo: busca el archivo del arriendo."
            )
        dirs = resolve_search_dirs(self._config.search_dirs)
        existing = [path for path in dirs if _is_dir(path)]
        if not existing:
            if dirs:
                carpetas = ", ".join(str(path) for path in dirs)
                return (
                    f"No encontré las carpetas de búsqueda ({carpetas}). "
                    "Revisa search_dirs en [hands] de config.toml."
                )
            return (
                "No tengo carpetas configuradas para buscar. "
                "Agrega search_dirs en [hands] de config.toml, por ejemplo: search_dirs = [\"~\"]."
            )
        try:
            results, timed_out = search_files(
                query,
                existing,
                max_results=self._config.max_results,
                timeout=self._config.search_timeout,
                clock=self._clock,
            )
        except Exception as exc:  # Red de seguridad
            return f"No pude buscar el archivo: {exc}."
        return self._format_search(query, results, timed_out)

    def _format_search(self, query: str, results: list[Path], timed_out: bool) -> str:
        query = query.strip().strip("\"'")
        seconds = self._config.search_timeout
        if not results:
            reply = f"No encontré ningún archivo que se llame «{query}» en las carpetas permitidas."
            if timed_out:
                reply += (
                    f" (Busqué hasta {_seconds_text(seconds)}; si crees que sí existe, "
                    "prueba con un nombre más corto.)"
                )
            return reply
        count = len(results)
        if count == 1:
            reply = f"Encontré 1 archivo que coincide con «{query}»:"
        else:
            reply = f"Encontré {count} archivos que coinciden con «{query}»:"
        lines = [reply] + [f"• {path}" for path in results]
        if timed_out:
            lines.append(f"(Me detuve a los {_seconds_text(seconds)}; puede haber más.)")
        elif count >= self._config.max_results:
            lines.append(
                f"(Mostré solo los primeros {self._config.max_results}. "
                "Si quieres, dime un nombre más completo.)"
            )
        return "\n".join(lines)


def _is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def _seconds_text(seconds: float) -> str:
    value = float(seconds)
    if value.is_integer():
        return f"{int(value)} segundos"
    return f"{value:g} segundos"
