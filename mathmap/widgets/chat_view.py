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

class ChatView(QWebEngineView):
    example_clicked = Signal(str)
    plot_clicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ready = False
        self._pending: list[str] = []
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
        self.page().setBackgroundColor(QColor("#ffffff"))
        self.loadFinished.connect(self._on_load_finished)
        self.titleChanged.connect(self._on_title_changed)
        self.load(QUrl.fromLocalFile(str(CHAT_HTML)))

    def _on_title_changed(self, title: str) -> None:
        if title.startswith("MATHMAP_PLOT:"):
            plot_id = title[len("MATHMAP_PLOT:") :].strip()
            if plot_id:
                self.plot_clicked.emit(plot_id)
            self.run_js("document.title = 'MathMap';")
            return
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

    def show_thinking(self) -> None:
        self.run_js("window.MathMap && window.MathMap.showThinking();")

    def hide_thinking(self) -> None:
        self.run_js("window.MathMap && window.MathMap.hideThinking();")

    def clear(self) -> None:
        self.run_js("window.MathMap && window.MathMap.clear();")

    def render_transcript(self, entries: list[dict]) -> None:
        self.run_js(
            f"window.MathMap && window.MathMap.renderTranscript({self._json(entries)});"
        )

    def add_figure(
        self, plot_id: str, title: str, dimension: str, thumb: str = ""
    ) -> None:
        self.run_js(
            "window.MathMap && window.MathMap.addFigure("
            f"{self._json({'plot_id': plot_id, 'title': title, 'dimension': dimension, 'thumb': thumb})}"
            ");"
        )

    def update_figure(self, plot_id: str, thumb: str, title: str = "") -> None:
        self.run_js(
            "window.MathMap && window.MathMap.updateFigure("
            f"{self._json(plot_id)}, {self._json(thumb)}, {self._json(title)}"
            ");"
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
