"""Plotly WebView 画布：QWebEngineView + QWebChannel 桥接。"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from ..plot_data import build_figure
from ..plotspec import PlotSpec

ASSETS_DIR = Path(__file__).resolve().parent.parent.parent / "assets"
PLOT_HTML = ASSETS_DIR / "plot.html"


class PlotBridge(QObject):
    """JS -> Python 的回调对象，通过 QWebChannel 暴露为 plotBridge。"""

    ready = Signal()
    export_ready = Signal(str, str)
    render_error = Signal(str)
    view_changed = Signal(str)

    @Slot()
    def notifyReady(self) -> None:  # noqa: N802 - QWebChannel 方法名
        self.ready.emit()

    @Slot(str, str)
    def exportReady(self, fmt: str, data_url: str) -> None:  # noqa: N802
        self.export_ready.emit(fmt, data_url)

    @Slot(str)
    def reportError(self, message: str) -> None:  # noqa: N802
        self.render_error.emit(message)

    @Slot(str)
    def viewChanged(self, payload: str) -> None:  # noqa: N802
        self.view_changed.emit(payload)


class PlotWebView(QWebEngineView):
    """单个 Plotly 画布。Python 只负责推送 figure 数据，交互由 Plotly 完成。"""

    export_ready = Signal(str, str)
    thumbnail_ready = Signal(str)
    render_error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ready = False
        self._pending_scripts: list[str] = []
        self._ready_checks = 0
        self._bridge = PlotBridge(self)
        self._channel = QWebChannel(self.page())
        self._channel.registerObject("plotBridge", self._bridge)
        self.page().setWebChannel(self._channel)
        self.page().setBackgroundColor(QColor("#ffffff"))

        settings = self.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, True
        )
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False
        )
        settings.setAttribute(QWebEngineSettings.WebAttribute.ShowScrollBars, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.WebGLEnabled, True)

        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(360, 260)

        self._bridge.ready.connect(self._on_ready)
        self._bridge.export_ready.connect(self._on_export)
        self._bridge.render_error.connect(self.render_error)
        self.loadFinished.connect(self._on_load_finished)
        self.load(QUrl.fromLocalFile(str(PLOT_HTML)))

    # ------------------------------------------------------------- lifecycle
    def _on_load_finished(self, ok: bool) -> None:
        if not ok:
            self.render_error.emit("绘图页面加载失败")
            return
        self._ready_checks = 0
        QTimer.singleShot(0, self._poll_ready)

    def _poll_ready(self) -> None:
        if self._ready:
            return
        self.page().runJavaScript(
            "typeof window.MathMapPlot === 'object'"
            " && typeof window.Plotly !== 'undefined'",
            self._on_ready_check,
        )

    def _on_ready_check(self, value: object) -> None:
        if self._ready:
            return
        if value:
            self._on_ready()
            return
        self._ready_checks += 1
        if self._ready_checks > 100:
            self.render_error.emit("绘图页面初始化超时")
            return
        QTimer.singleShot(150, self._poll_ready)

    def _on_ready(self) -> None:
        if self._ready:
            return
        self._ready = True
        if self._pending_scripts:
            script = "\n".join(self._pending_scripts)
            self._pending_scripts.clear()
            self.page().runJavaScript(script)

    # ------------------------------------------------------------------- api
    def run_script(self, script: str) -> None:
        if self._ready:
            self.page().runJavaScript(script)
        else:
            self._pending_scripts.append(script)

    def _on_export(self, fmt: str, data_url: str) -> None:
        if fmt == "thumb":
            self.thumbnail_ready.emit(data_url)
        else:
            self.export_ready.emit(fmt, data_url)

    def export_image(self, fmt: str) -> None:
        self.run_script(
            "window.MathMapPlot && window.MathMapPlot.toImage("
            f"{json.dumps(fmt)}, 2);"
        )

    def thumbnail(self) -> None:
        self.run_script("window.MathMapPlot && window.MathMapPlot.thumbnail();")

    def reset_view(self) -> None:
        self.run_script("window.MathMapPlot && window.MathMapPlot.resetView();")

    def refresh(self) -> None:
        self.run_script("window.MathMapPlot && window.MathMapPlot.resize();")


class PlotWidget(QWidget):
    """PlotTab 使用的画布容器。首次可见时才创建 QWebEngineView，避免隐藏标签占用内存。"""

    export_ready = Signal(str, str)
    thumbnail_ready = Signal(str)
    render_error = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._layout = layout
        self._view: PlotWebView | None = None
        self._pending_scripts: list[str] = []

    def _ensure_view(self) -> PlotWebView:
        if self._view is None:
            self._view = PlotWebView(self)
            self._view.export_ready.connect(self.export_ready)
            self._view.thumbnail_ready.connect(self.thumbnail_ready)
            self._view.render_error.connect(self.render_error)
            self._layout.addWidget(self._view, 1)
            if self._pending_scripts:
                scripts = self._pending_scripts
                self._pending_scripts = []
                for script in scripts:
                    self._view.run_script(script)
        return self._view

    def set_spec(self, spec: PlotSpec) -> list[str]:
        figure, errors = build_figure(spec)
        try:
            payload = json.dumps(figure, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            return errors + [f"绘图数据无法序列化：{exc}"]
        script = f"window.MathMapPlot && window.MathMapPlot.setSpec({payload});"
        if self.isVisible():
            self._ensure_view().run_script(script)
        else:
            self._pending_scripts.append(script)
        return errors

    def reset_view(self) -> None:
        if self._view is not None:
            self._view.reset_view()

    def export_image(self, fmt: str) -> None:
        self._ensure_view().export_image(fmt)

    def thumbnail(self) -> None:
        self._ensure_view().thumbnail()

    def refresh(self) -> None:
        if self._view is not None:
            self._view.refresh()
