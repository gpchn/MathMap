"""matplotlib 画布与工具栏。"""

from __future__ import annotations

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from ..plotspec import PlotSpec
from ..render import render_plot


class PlotCanvas(FigureCanvasQTAgg):
    def __init__(self, parent=None):
        self.figure = Figure(figsize=(6, 4.5), dpi=100, layout="constrained")
        super().__init__(self.figure)
        self.setParent(parent)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(360, 260)
        self.figure.patch.set_facecolor("#ffffff")

    def render_spec(self, spec: PlotSpec) -> list[str]:
        try:
            errors = render_plot(self.figure, spec)
        except Exception as exc:  # noqa: BLE001
            errors = [str(exc)]
        self.draw_idle()
        return errors

    def save(self, path: str) -> None:
        self.figure.savefig(
            path,
            dpi=200,
            bbox_inches="tight",
            facecolor="white",
            edgecolor="none",
        )


class PlotToolbar(NavigationToolbar2QT):
    def __init__(self, canvas: PlotCanvas, parent=None):
        super().__init__(canvas, parent)
        self.setObjectName("mplToolbar")
        self.setIconSize(QSize(18, 18))
        for action in list(self.actions()):
            text = action.text().strip().lower()
            if (
                "subplot" in text
                or "子图" in text
                or text in {"save", "保存"}
                or "保存" in text
            ):
                self.removeAction(action)


class PlotWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.canvas = PlotCanvas(self)
        self.toolbar = PlotToolbar(self.canvas, self)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.canvas, 1)
