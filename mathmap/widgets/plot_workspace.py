"""绘图工作区：多标签页，每个标签页是一套独立图层栈。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QStackedWidget,
    QTabBar,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..plotspec import PlotSpec, new_id
from .plot_tab import PlotTab


class PlotWorkspace(QWidget):
    changed = Signal()
    current_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(460)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.stack = QStackedWidget()
        self.empty = self._build_empty()
        self.tabs = QTabWidget()
        self.tabs.setObjectName("plotTabs")
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight)
        self.tabs.tabBar().setUsesScrollButtons(True)
        self.tabs.tabBar().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self._tab_context_menu)
        self.tabs.currentChanged.connect(self._on_current_changed)

        corner = QToolButton()
        corner.setText("＋")
        corner.setToolTip("新建图表")
        corner.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        corner.setObjectName("newPlotButton")
        menu = QMenu(corner)
        menu.addAction("新建 2D 图表", lambda: self.new_tab(dimension="2d"))
        menu.addAction("新建 3D 图表", lambda: self.new_tab(dimension="3d"))
        corner.setMenu(menu)
        self.tabs.setCornerWidget(corner, Qt.Corner.TopRightCorner)

        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.tabs)
        root.addWidget(self.stack)
        self._update_stack()

    def _build_empty(self) -> QWidget:
        widget = QWidget()
        widget.setObjectName("plotEmpty")
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(0)
        layout.addStretch(1)

        card = QFrame()
        card.setObjectName("emptyCard")
        card.setMaximumWidth(480)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(34, 30, 34, 30)
        card_layout.setSpacing(10)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        logo = QLabel("∑")
        logo.setObjectName("emptyLogo")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(56, 56)

        title = QLabel("绘图工作区")
        title.setObjectName("emptyTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        hint = QLabel("让左侧 Agent 画图，或直接新建图表。")
        hint.setObjectName("emptyHint")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)

        buttons = QWidget()
        button_layout = QHBoxLayout(buttons)
        button_layout.setContentsMargins(0, 10, 0, 0)
        button_layout.setSpacing(10)
        button_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        new2d = QPushButton("新建 2D 图表")
        new2d.setObjectName("primaryButton")
        new2d.setFixedWidth(150)
        new2d.clicked.connect(lambda: self.new_tab(dimension="2d"))
        new3d = QPushButton("新建 3D 曲面")
        new3d.setFixedWidth(150)
        new3d.clicked.connect(lambda: self.new_tab(dimension="3d"))
        button_layout.addWidget(new2d)
        button_layout.addWidget(new3d)

        card_layout.addWidget(logo, 0, Qt.AlignmentFlag.AlignHCenter)
        card_layout.addSpacing(6)
        card_layout.addWidget(title)
        card_layout.addWidget(hint)
        card_layout.addWidget(buttons)
        layout.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        return widget

    # ------------------------------------------------------------------ tabs
    def _add_tab_widget(self, tab: PlotTab) -> int:
        index = self.tabs.addTab(tab, tab.spec.title)
        self.tabs.setTabToolTip(
            index, f"{tab.spec.title} · {'3D' if tab.spec.dimension == '3d' else '2D'}"
        )
        close_button = QToolButton()
        close_button.setObjectName("tabCloseButton")
        close_button.setText("×")
        close_button.setToolTip("关闭标签")
        close_button.setFixedSize(18, 18)
        close_button.clicked.connect(
            lambda checked=False, widget=tab: self._close_tab_widget(widget)
        )
        self.tabs.tabBar().setTabButton(
            index, QTabBar.ButtonPosition.RightSide, close_button
        )
        return index

    def _close_tab_widget(self, tab: PlotTab) -> None:
        index = self.tabs.indexOf(tab)
        if index >= 0:
            self.close_tab(index)

    def new_tab(self, spec: PlotSpec | None = None, dimension: str = "2d", select: bool = True) -> PlotTab:
        if spec is None:
            spec = PlotSpec(
                id=new_id(),
                title="新建 3D 曲面" if dimension == "3d" else "新建图表",
                dimension="3d" if dimension == "3d" else "2d",
                layers=[],
            )
        tab = PlotTab(spec)
        tab.changed.connect(self.changed)
        tab.title_changed.connect(lambda title, t=tab: self._on_title_changed(t, title))
        self._add_tab_widget(tab)
        if select:
            self.tabs.setCurrentWidget(tab)
            QTimer.singleShot(0, tab.refresh_canvas)
        self._update_stack()
        self.changed.emit()
        return tab

    def close_tab(self, index: int) -> None:
        if index < 0 or index >= self.tabs.count():
            return
        widget = self.tabs.widget(index)
        self.tabs.removeTab(index)
        if widget is not None:
            widget.deleteLater()
        self._update_stack()
        self.changed.emit()

    def close_current_tab(self) -> None:
        self.close_tab(self.tabs.currentIndex())

    def close_other_tabs(self, keep: PlotTab) -> None:
        for index in range(self.tabs.count() - 1, -1, -1):
            if self.tabs.widget(index) is not keep:
                self.close_tab(index)

    def _on_title_changed(self, tab: PlotTab, title: str) -> None:
        index = self.tabs.indexOf(tab)
        if index >= 0:
            self.tabs.setTabText(index, title)
            self.tabs.setTabToolTip(
                index, f"{title} · {'3D' if tab.spec.dimension == '3d' else '2D'}"
            )

    def _tab_context_menu(self, point: QPoint) -> None:
        index = self.tabs.tabBar().tabAt(point)
        if index < 0:
            return
        tab = self.tabs.widget(index)
        if not isinstance(tab, PlotTab):
            return
        menu = QMenu(self)
        rename = menu.addAction("重命名…")
        menu.addSeparator()
        close = menu.addAction("关闭")
        close_others = menu.addAction("关闭其他标签")
        chosen = menu.exec(self.tabs.tabBar().mapToGlobal(point))
        if chosen is rename:
            title, ok = QInputDialog.getText(
                self, "重命名图表", "图表标题：", text=tab.spec.title
            )
            title = title.strip()
            if ok and title:
                tab.title_edit.setText(title)
                tab._on_title_edited()
        elif chosen is close:
            self.close_tab(index)
        elif chosen is close_others:
            self.close_other_tabs(tab)

    def _on_current_changed(self, index: int) -> None:
        self._update_stack()
        tab = self.current_tab()
        if tab is not None:
            QTimer.singleShot(0, tab.refresh_canvas)
        self.current_changed.emit()

    def _update_stack(self) -> None:
        self.stack.setCurrentWidget(self.tabs if self.tabs.count() else self.empty)

    def find_plot(self, plot_id: str) -> PlotTab | None:
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, PlotTab) and tab.spec.id == plot_id:
                return tab
        return None

    def _select(self, tab: PlotTab) -> None:
        self.tabs.setCurrentWidget(tab)

    # --------------------------------------------------------------- agent IO
    def open_plot(self, payload: dict) -> PlotTab | None:
        raw_spec = payload.get("spec") if isinstance(payload, dict) else None
        spec = PlotSpec.from_dict(raw_spec)
        if spec is None:
            return None
        mode = str(payload.get("mode") or "new")
        if mode == "append":
            tab = self.find_plot(spec.id)
            if tab is None:
                return self.new_tab(spec, select=True)
            tab.append_layers(spec.layers)
            self._select(tab)
            return tab
        existing = self.find_plot(spec.id)
        if existing is not None:
            existing.set_spec(spec)
            self._select(existing)
            return existing
        return self.new_tab(spec, select=True)

    def restore(self, plots: list[dict], current_id: str = "") -> None:
        self.tabs.blockSignals(True)
        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            if widget is not None:
                widget.deleteLater()
        selected: PlotTab | None = None
        for raw in plots:
            spec = PlotSpec.from_dict(raw)
            if spec is None:
                continue
            tab = PlotTab(spec)
            tab.changed.connect(self.changed)
            tab.title_changed.connect(
                lambda title, t=tab: self._on_title_changed(t, title)
            )
            self._add_tab_widget(tab)
            if spec.id == current_id:
                selected = tab
        if selected is None and self.tabs.count():
            selected = self.tabs.widget(0)  # type: ignore[assignment]
        if selected is not None:
            self.tabs.setCurrentWidget(selected)
            QTimer.singleShot(0, selected.refresh_canvas)
        self.tabs.blockSignals(False)
        self._update_stack()
        self.current_changed.emit()

    def current_tab(self) -> PlotTab | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, PlotTab) else None

    def current_info(self) -> dict | None:
        tab = self.current_tab()
        if tab is None:
            return None
        return {
            "id": tab.spec.id,
            "title": tab.spec.title,
            "dimension": tab.spec.dimension,
        }

    def plots_info(self) -> list[dict]:
        items: list[dict] = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, PlotTab):
                items.append(
                    {
                        "id": tab.spec.id,
                        "title": tab.spec.title,
                        "dimension": tab.spec.dimension,
                    }
                )
        return items

    def specs(self) -> list[dict]:
        items: list[dict] = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, PlotTab):
                items.append(tab.to_dict())
        return items

    def clear(self) -> None:
        self.restore([], "")
