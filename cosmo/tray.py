"""Ícono de Cosmo en la bandeja del sistema (pystray + Pillow)."""

from __future__ import annotations

import threading
from typing import Callable

from PIL import Image, ImageDraw


class TrayError(Exception):
    """No se pudo mostrar el ícono de la bandeja."""


def make_icon_image(size: int = 64) -> Image.Image:
    """Dibuja el ícono de Cosmo: un círculo oscuro con una "C" celeste."""
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    margin = max(2, size // 20)
    draw.ellipse(
        (margin, margin, size - margin - 1, size - margin - 1),
        fill=(17, 24, 39, 255),
        outline=(56, 189, 248, 255),
        width=max(3, size // 14),
    )
    gap = int(size * 0.28)
    draw.arc(
        (gap, gap, size - gap - 1, size - gap - 1),
        start=40,
        end=320,
        fill=(56, 189, 248, 255),
        width=max(4, size // 9),
    )
    return image


class TrayIcon:
    """Ícono en la bandeja con menú "Abrir Cosmo" y "Salir"."""

    def __init__(self, on_open: Callable[[], None], on_quit: Callable[[], None]):
        self._on_open = on_open
        self._on_quit = on_quit
        self._icon = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._error: Exception | None = None

    def _on_open_clicked(self, icon, item) -> None:
        try:
            self._on_open()
        except Exception:
            pass

    def _on_quit_clicked(self, icon, item) -> None:
        try:
            self._on_quit()
        except Exception:
            pass

    def _setup(self, icon) -> None:
        icon.visible = True
        self._ready.set()

    def _run(self) -> None:
        try:
            self._icon.run(setup=self._setup)
        except Exception as exc:
            self._error = exc
            self._ready.set()  # despierta a start() para que muestre el error

    def start(self) -> None:
        """Muestra el ícono. Si algo falla, lanza TrayError."""
        try:
            import pystray
        except Exception as exc:
            raise TrayError(
                f"No pude cargar la bandeja del sistema ({exc}). "
                "Si estás en Linux, instala las librerías de GTK/AppIndicator que "
                "aparecen en el README."
            ) from exc

        menu = pystray.Menu(
            pystray.MenuItem("Abrir Cosmo", self._on_open_clicked, default=True),
            pystray.MenuItem("Salir", self._on_quit_clicked),
        )
        try:
            self._icon = pystray.Icon("cosmo", make_icon_image(), "Cosmo", menu)
        except Exception as exc:
            raise TrayError(
                f"No pude crear el ícono de la bandeja ({exc}). "
                "En Linux necesita una sesión gráfica X11."
            ) from exc

        self._thread = threading.Thread(target=self._run, name="cosmo-tray", daemon=True)
        self._thread.start()

        # Espera a que el ícono quede visible; si algo falló, avisa.
        ready = self._ready.wait(timeout=3)
        if not ready or self._error is not None:
            self._icon = None
            detalle = f" ({self._error})" if self._error is not None else ""
            raise TrayError(
                f"No pude mostrar el ícono en la bandeja del sistema{detalle}. "
                "En Linux instala las librerías de GTK/AppIndicator que aparecen en el README."
            )

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
            self._icon = None
