"""聊天区：QWebEngineView + 本地 HTML/KaTeX。"""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

from PySide6.QtCore import QUrl, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView

ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "assets"
CHAT_HTML = ASSETS_DIR / "chat.html"

THEME_BG = {"light": "#f4f6fb", "dark": "#0b1220"}


class ChatView(QWebEngineView):
    example_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ready = False
        self._pending: list[str] = []
        self._theme = "light"
        self.setContextMenuPolicy(Qt.DefaultContextMenu)
        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.ShowScrollBars, False
        )
        self.page().setBackgroundColor(QColor(THEME_BG["light"]))
        self.loadFinished.connect(self._on_load_finished)
        self.titleChanged.connect(self._on_title_changed)
        self.load(QUrl.fromLocalFile(str(CHAT_HTML)))

    def _on_title_changed(self, title: str) -> None:
        prefix = "MATHMAP_EXAMPLE:"
        if not title.startswith(prefix):
            return
        try:
            text = urllib.parse.unquote(title[len(prefix) :])
        except Exception:  # noqa: BLE001
            text = ""
        if text.strip():
            self.example_clicked.emit(text)
        self.run_js("document.title = 'MathMap';")

    def _on_load_finished(self, ok: bool) -> None:
        self._ready = bool(ok)
        if not ok:
            return
        for script in self._pending:
            self.page().runJavaScript(script)
        self._pending.clear()

    def run_js(self, script: str) -> None:
        if self._ready:
            self.page().runJavaScript(script)
        else:
            self._pending.append(script)

    @staticmethod
    def _json(value) -> str:
        return json.dumps(value, ensure_ascii=False)

    def set_theme(self, theme: str) -> None:
        self._theme = "dark" if theme == "dark" else "light"
        self.page().setBackgroundColor(QColor(THEME_BG[self._theme]))
        self.run_js(f"window.MathMap && window.MathMap.setTheme({self._json(self._theme)});")

    def clear(self) -> None:
        self.run_js("window.MathMap && window.MathMap.clear();")

    def render_transcript(self, entries: list[dict]) -> None:
        self.run_js(
            f"window.MathMap && window.MathMap.renderTranscript({self._json(entries)});"
        )

    def add_user(self, content: str) -> None:
        self.run_js(f"window.MathMap && window.MathMap.addUser({self._json(content)});")

    def add_assistant(self, message_id: str, content: str = "") -> None:
        self.run_js(
            "window.MathMap && window.MathMap.addAssistant("
            f"{self._json(message_id)}, {self._json(content)}, true);"
        )

    def update_assistant(self, message_id: str, content: str, streaming: bool = True) -> None:
        self.run_js(
            "window.MathMap && window.MathMap.updateAssistant("
            f"{self._json(message_id)}, {self._json(content)}, "
            f"{'true' if streaming else 'false'});"
        )

    def finish_assistant(self, message_id: str, content: str) -> None:
        self.run_js(
            "window.MathMap && window.MathMap.finishAssistant("
            f"{self._json(message_id)}, {self._json(content)});"
        )

    def add_tool(self, call_id: str, name: str, args: str) -> None:
        self.run_js(
            "window.MathMap && window.MathMap.addTool("
            f"{self._json(call_id)}, {self._json(name)}, {self._json(args)});"
        )

    def update_tool(self, call_id: str, ok: bool, summary: str) -> None:
        self.run_js(
            "window.MathMap && window.MathMap.updateTool("
            f"{self._json(call_id)}, {'true' if ok else 'false'}, {self._json(summary)});"
        )

    def add_error(self, text: str) -> None:
        self.run_js(f"window.MathMap && window.MathMap.addError({self._json(text)});")
