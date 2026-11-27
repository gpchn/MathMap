"""绘图工作区：单画布，图由聊天卡片切换。"""

from __future__ import annotations

from PySide6.QtCore import QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..app import make_logo_pixmap
from ..plotspec import PlotSpec, new_id
from .plot_tab import PlotTab


class PlotWorkspace(QWidget):
    changed = Signal()
    current_changed = Signal()
    figure_ready = Signal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("plotCard")
        self.setMinimumWidth(460)
        self.plots: dict[str, PlotSpec] = {}
        self.current_id = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(0)

        self.stack = QStackedWidget()
        self.empty = self._build_empty()
        self.view = PlotTab(PlotSpec(title="", layers=[]))
        self.view.changed.connect(self._on_view_changed)
        self.view.title_changed.connect(self._on_title_changed)
        self.view.figure_ready.connect(self.figure_ready)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.view)
        root.addWidget(self.stack)
        self._update_stack()

    # ---------------------------------------------------------------- empty UI
    def _build_empty(self) -> QWidget:
        widget = QWidget()
        widget.setObjectName("plotEmpty")
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(0)
        layout.addStretch(1)

        card = QFrame()
        card.setObjectName("emptyCard")
        card.setMinimumWidth(400)
        card.setMaximumWidth(480)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(30, 26, 30, 26)
        card_layout.setSpacing(10)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(56))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(56, 56)

        title = QLabel("绘图工作区")
        title.setObjectName("emptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        hint = QLabel(
            "在左侧提问，图会显示在这里。\n"
            "例如：画出 sin(x) 与 cos(x)，标出交点。"
        )
        hint.setObjectName("emptyHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMinimumWidth(320)

        card_layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        card_layout.addSpacing(6)
        card_layout.addWidget(title)
        card_layout.addWidget(hint)
        layout.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        return widget

    # ------------------------------------------------------------------- pages
    def _update_stack(self) -> None:
        has_plot = bool(self.current_id)
        self.stack.setCurrentWidget(self.view if has_plot else self.empty)

    def _show(self, plot_id: str) -> None:
        spec = self.plots.get(plot_id)
        if spec is None:
            return
        self.current_id = plot_id
        self.stack.setCurrentWidget(self.view)
        self.view.set_spec(spec, emit_changed=False)
        self.current_changed.emit()

    def show_plot(self, plot_id: str) -> None:
        if plot_id in self.plots and plot_id != self.current_id:
            self._show(plot_id)

    def new_tab(
        self,
        spec: PlotSpec | None = None,
        dimension: str = "2d",
        select: bool = True,
    ) -> PlotTab:
        if spec is None:
            spec = PlotSpec(
                id=new_id(),
                title="新建 3D 曲面" if dimension == "3d" else "新建图表",
                dimension="3d" if dimension == "3d" else "2d",
                layers=[],
            )
        self.plots[spec.id] = spec
        self._show(spec.id)
        self.changed.emit()
        return self.view

    # --------------------------------------------------------------- agent IO
    def find_plot(self, plot_id: str) -> PlotSpec | None:
        return self.plots.get(plot_id)

    def open_plot(self, payload: dict) -> PlotTab | None:
        raw_spec = payload.get("spec") if isinstance(payload, dict) else None
        spec = PlotSpec.from_dict(raw_spec)
        if spec is None:
            return None
        mode = str(payload.get("mode") or "new")
        if mode == "append":
            target = self.plots.get(spec.id)
            if target is None:
                self.plots[spec.id] = spec
            else:
                target.layers.extend(spec.layers)
                if spec.title:
                    target.title = spec.title
                if spec.view:
                    target.view = spec.view
                target.show_grid = spec.show_grid
                target.show_legend = spec.show_legend
                target.aspect = spec.aspect
                target.annotate = spec.annotate
        else:
            self.plots[spec.id] = spec
        self._show(spec.id)
        self.changed.emit()
        return self.view

    def restore(self, plots: list[dict], current_id: str = "") -> None:
        self.plots = {}
        for raw in plots:
            spec = PlotSpec.from_dict(raw)
            if spec is not None:
                self.plots[spec.id] = spec
        if current_id in self.plots:
            selected = current_id
        else:
            selected = next(iter(self.plots), "")
        if selected:
            self._show(selected)
        else:
            self.current_id = ""
            self._update_stack()
        self.current_changed.emit()

    def current_tab(self) -> PlotTab | None:
        return self.view if self.current_id else None

    def current_info(self) -> dict | None:
        spec = self.plots.get(self.current_id)
        if spec is None:
            return None
        return {
            "id": spec.id,
            "title": spec.title,
            "dimension": spec.dimension,
        }

    def plots_info(self) -> list[dict]:
        return [
            {"id": spec.id, "title": spec.title, "dimension": spec.dimension}
            for spec in self.plots.values()
        ]

    def specs(self) -> list[dict]:
        return [spec.to_dict() for spec in self.plots.values()]

    def clear(self) -> None:
        self.plots = {}
        self.current_id = ""
        self._update_stack()
        self.current_changed.emit()

    # ---------------------------------------------------------------- signals
    def _on_view_changed(self) -> None:
        if self.current_id and self.current_id in self.plots:
            self.plots[self.current_id] = self.view.spec
        self.changed.emit()

    def _on_title_changed(self, title: str) -> None:
        if self.current_id in self.plots:
            self.plots[self.current_id].title = title
        self.changed.emit()

    def refresh_canvas(self) -> None:
        if self.current_id:
            QTimer.singleShot(0, self.view.refresh_canvas)
