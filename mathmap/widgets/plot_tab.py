"""单个绘图标签页：画布 + 图层列表 + 图层编辑器。"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..config import DATA_DIR, ensure_dirs
from ..plotspec import (
    LAYER_KINDS_2D,
    LAYER_KINDS_3D,
    PLOT_COLORS,
    LayerSpec,
    PlotSpec,
    default_layer,
    layer_label,
)
from .layer_editor import KIND_NAMES, LayerEditor
from .plot_canvas import PlotWidget


def _color_icon(color: str) -> QIcon:
    pixmap = QPixmap(14, 14)
    pixmap.fill(QColor(color if color else "#9ca3af"))
    return QIcon(pixmap)


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", text or "").strip(" .")
    return cleaned[:60] or "plot"


class PlotTab(QWidget):
    changed = Signal()
    title_changed = Signal(str)

    def __init__(self, spec: PlotSpec | None = None, parent=None):
        super().__init__(parent)
        self.spec = spec or PlotSpec(title="新建图表", dimension="2d", layers=[])
        self._updating_list = False
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(40)
        self._render_timer.timeout.connect(self._render_now)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        header = QWidget()
        header.setObjectName("plotHeader")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(10, 7, 10, 7)
        header_layout.setSpacing(8)

        self.title_edit = QLineEdit(self.spec.title)
        self.title_edit.setObjectName("plotTitle")
        self.title_edit.setToolTip("图表标题，也可用于重命名标签页")
        self.title_edit.setMinimumWidth(120)
        self.title_edit.editingFinished.connect(self._on_title_edited)

        self.dimension_label = QLabel()
        self.dimension_label.setObjectName("dimensionBadge")

        self.export_png_button = QPushButton("PNG")
        self.export_png_button.setToolTip("导出 PNG 图片")
        self.export_png_button.clicked.connect(lambda: self.export_image("png"))
        self.export_svg_button = QPushButton("SVG")
        self.export_svg_button.setToolTip("导出 SVG 矢量图")
        self.export_svg_button.clicked.connect(lambda: self.export_image("svg"))
        self.reset_button = QPushButton("重置视图")
        self.reset_button.clicked.connect(self.reset_view)

        self.grid_check = QCheckBox("网格")
        self.grid_check.setChecked(self.spec.show_grid)
        self.grid_check.toggled.connect(self._on_view_option)
        self.legend_check = QCheckBox("图例")
        self.legend_check.setChecked(self.spec.show_legend)
        self.legend_check.toggled.connect(self._on_view_option)
        self.aspect_check = QCheckBox("等比例")
        self.aspect_check.setChecked(self.spec.aspect == "equal")
        self.aspect_check.toggled.connect(self._on_view_option)

        header_layout.addWidget(self.title_edit, 1)
        header_layout.addWidget(self.dimension_label)
        header_layout.addWidget(self.grid_check)
        header_layout.addWidget(self.legend_check)
        header_layout.addWidget(self.aspect_check)
        header_layout.addWidget(self.reset_button)
        header_layout.addWidget(self.export_png_button)
        header_layout.addWidget(self.export_svg_button)
        root.addWidget(header)

        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)
        body.setHandleWidth(1)

        layer_panel = QWidget()
        layer_panel.setObjectName("layerPanel")
        layer_panel.setMinimumWidth(150)
        layer_panel.setMaximumWidth(240)
        layer_layout = QVBoxLayout(layer_panel)
        layer_layout.setContentsMargins(8, 8, 8, 8)
        layer_layout.setSpacing(6)

        layer_header = QHBoxLayout()
        layer_title = QLabel("图层")
        layer_title.setObjectName("panelTitle")
        self.layer_count_label = QLabel("0")
        self.layer_count_label.setObjectName("mutedLabel")
        layer_header.addWidget(layer_title)
        layer_header.addStretch(1)
        layer_header.addWidget(self.layer_count_label)
        layer_layout.addLayout(layer_header)

        self.layer_list = QListWidget()
        self.layer_list.setObjectName("layerList")
        self.layer_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.layer_list.currentRowChanged.connect(self._on_layer_selected)
        self.layer_list.itemChanged.connect(self._on_item_changed)
        layer_layout.addWidget(self.layer_list, 1)

        button_row = QHBoxLayout()
        button_row.setSpacing(4)
        self.add_button = QToolButton()
        self.add_button.setText("＋")
        self.add_button.setToolTip("添加图层")
        self.add_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.add_menu = QMenu(self.add_button)
        self.add_button.setMenu(self.add_menu)
        self.delete_button = QToolButton()
        self.delete_button.setText("－")
        self.delete_button.setToolTip("删除选中图层")
        self.delete_button.clicked.connect(self.delete_layer)
        self.up_button = QToolButton()
        self.up_button.setText("↑")
        self.up_button.setToolTip("上移")
        self.up_button.clicked.connect(lambda: self.move_layer(-1))
        self.down_button = QToolButton()
        self.down_button.setText("↓")
        self.down_button.setToolTip("下移")
        self.down_button.clicked.connect(lambda: self.move_layer(1))
        for button in (
            self.add_button,
            self.delete_button,
            self.up_button,
            self.down_button,
        ):
            button.setObjectName("layerToolButton")
            button.setFixedSize(QSize(30, 26))
            button_row.addWidget(button)
        button_row.addStretch(1)
        layer_layout.addLayout(button_row)
        body.addWidget(layer_panel)

        right = QSplitter(Qt.Vertical)
        right.setChildrenCollapsible(False)
        right.setHandleWidth(1)
        self.plot_widget = PlotWidget()
        right.addWidget(self.plot_widget)

        self.editor = LayerEditor()
        self.editor.setMinimumHeight(160)
        right.addWidget(self.editor)
        right.setSizes([520, 250])
        right.setStretchFactor(0, 1)
        right.setStretchFactor(1, 0)
        body.addWidget(right)
        body.setSizes([180, 760])
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        root.addWidget(body, 1)

        footer = QWidget()
        footer.setObjectName("plotFooter")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(10, 3, 10, 3)
        self.status_label = QLabel("")
        self.status_label.setObjectName("plotStatus")
        footer_layout.addWidget(self.status_label, 1)
        root.addWidget(footer)

        self.editor.layer_applied.connect(self._on_layer_applied)
        self._rebuild_add_menu()
        self.set_spec(self.spec, emit_changed=False)

    # ------------------------------------------------------------------ setup
    def _rebuild_add_menu(self) -> None:
        self.add_menu.clear()
        kinds = LAYER_KINDS_3D if self.spec.dimension == "3d" else LAYER_KINDS_2D
        for kind in kinds:
            action = self.add_menu.addAction(KIND_NAMES.get(kind, kind))
            action.triggered.connect(lambda checked=False, k=kind: self.add_layer(k))

    def set_spec(self, spec: PlotSpec, emit_changed: bool = True) -> None:
        self.spec = spec
        self.title_edit.setText(spec.title)
        self.dimension_label.setText("3D" if spec.dimension == "3d" else "2D")
        self.grid_check.blockSignals(True)
        self.legend_check.blockSignals(True)
        self.aspect_check.blockSignals(True)
        self.grid_check.setChecked(spec.show_grid)
        self.legend_check.setChecked(spec.show_legend)
        self.aspect_check.setChecked(spec.aspect == "equal")
        self.grid_check.blockSignals(False)
        self.legend_check.blockSignals(False)
        self.aspect_check.blockSignals(False)
        self.legend_check.setEnabled(spec.dimension != "3d")
        self.aspect_check.setEnabled(spec.dimension != "3d")
        self._rebuild_add_menu()
        self._refresh_list(select=0 if spec.layers else -1)
        self.render()
        if emit_changed:
            self.changed.emit()

    def append_layers(self, layers: list[LayerSpec]) -> None:
        if not layers:
            return
        start = len(self.spec.layers)
        self.spec.layers.extend(layers)
        self._refresh_list(select=start)
        self.render()
        self.changed.emit()

    # ----------------------------------------------------------------- layers
    def _refresh_list(self, select: int = -1) -> None:
        self._updating_list = True
        self.layer_list.clear()
        for index, layer in enumerate(self.spec.layers):
            color = layer.color or PLOT_COLORS[index % len(PLOT_COLORS)]
            item = QListWidgetItem(_color_icon(color), layer_label(layer, index))
            item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
                | Qt.ItemFlag.ItemIsUserCheckable
            )
            item.setCheckState(
                Qt.CheckState.Checked if layer.visible else Qt.CheckState.Unchecked
            )
            item.setData(Qt.ItemDataRole.UserRole, index)
            item.setToolTip(layer_label(layer, index))
            self.layer_list.addItem(item)
        self._updating_list = False
        self.layer_count_label.setText(str(len(self.spec.layers)))
        if 0 <= select < len(self.spec.layers):
            self.layer_list.setCurrentRow(select)
        elif self.spec.layers:
            self.layer_list.setCurrentRow(0)
        else:
            self.editor.clear()
        self._update_buttons()

    def _update_buttons(self) -> None:
        has_selection = self.layer_list.currentRow() >= 0
        self.delete_button.setEnabled(has_selection)
        self.up_button.setEnabled(has_selection and self.layer_list.currentRow() > 0)
        self.down_button.setEnabled(
            has_selection and self.layer_list.currentRow() < len(self.spec.layers) - 1
        )

    def _on_layer_selected(self, row: int) -> None:
        if 0 <= row < len(self.spec.layers):
            self.editor.set_layer(self.spec.layers[row], self.spec.dimension, row)
        else:
            self.editor.clear()
        self._update_buttons()

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._updating_list:
            return
        index = self.layer_list.row(item)
        if not (0 <= index < len(self.spec.layers)):
            return
        visible = item.checkState() == Qt.CheckState.Checked
        if self.spec.layers[index].visible == visible:
            return
        self.spec.layers[index].visible = visible
        self.render()
        self.changed.emit()

    def _on_layer_applied(self, layer: object) -> None:
        if not isinstance(layer, LayerSpec):
            return
        row = self.layer_list.currentRow()
        if not (0 <= row < len(self.spec.layers)):
            return
        self.spec.layers[row] = layer
        self._refresh_list(select=row)
        self.render()
        self.changed.emit()

    def add_layer(self, kind: str) -> None:
        layer = default_layer(kind, self.spec.dimension)
        layer.color = PLOT_COLORS[len(self.spec.layers) % len(PLOT_COLORS)]
        self.spec.layers.append(layer)
        self._refresh_list(select=len(self.spec.layers) - 1)
        self.render()
        self.changed.emit()

    def delete_layer(self) -> None:
        row = self.layer_list.currentRow()
        if not (0 <= row < len(self.spec.layers)):
            return
        del self.spec.layers[row]
        self._refresh_list(select=min(row, len(self.spec.layers) - 1))
        self.render()
        self.changed.emit()

    def move_layer(self, delta: int) -> None:
        row = self.layer_list.currentRow()
        target = row + delta
        if not (0 <= row < len(self.spec.layers)) or not (
            0 <= target < len(self.spec.layers)
        ):
            return
        layers = self.spec.layers
        layers[row], layers[target] = layers[target], layers[row]
        self._refresh_list(select=target)
        self.render()
        self.changed.emit()

    # ------------------------------------------------------------------ view
    def _on_title_edited(self) -> None:
        title = self.title_edit.text().strip() or "未命名图表"
        if title != self.title_edit.text():
            self.title_edit.setText(title)
        if title != self.spec.title:
            self.spec.title = title
            self.render()
            self.title_changed.emit(title)
            self.changed.emit()

    def _on_view_option(self) -> None:
        self.spec.show_grid = self.grid_check.isChecked()
        self.spec.show_legend = self.legend_check.isChecked()
        self.spec.aspect = "equal" if self.aspect_check.isChecked() else "auto"
        self.render()
        self.changed.emit()

    def reset_view(self) -> None:
        self.spec.view = None
        self.render()
        self.changed.emit()

    def render(self) -> None:
        self._render_timer.start()

    def _render_now(self) -> None:
        errors = self.plot_widget.canvas.render_spec(self.spec)
        count = len(self.spec.layers)
        if errors:
            self.status_label.setText("⚠ " + "；".join(errors[:2]))
            self.status_label.setProperty("hasError", True)
        else:
            self.status_label.setText(
                f"{count} 个图层 · {'3D' if self.spec.dimension == '3d' else '2D'}"
            )
            self.status_label.setProperty("hasError", False)
        style = self.status_label.style()
        style.unpolish(self.status_label)
        style.polish(self.status_label)

    # ---------------------------------------------------------------- export
    def export_image(self, fmt: str) -> None:
        ensure_dirs()
        out_dir = DATA_DIR / "exports"
        out_dir.mkdir(parents=True, exist_ok=True)
        default = out_dir / f"{_safe_filename(self.spec.title)}.{fmt}"
        label = "PNG 图片 (*.png)" if fmt == "png" else "SVG 矢量图 (*.svg)"
        path, _ = QFileDialog.getSaveFileName(
            self, f"导出 {fmt.upper()}", str(default), label
        )
        if not path:
            return
        if not Path(path).suffix:
            path += f".{fmt}"
        try:
            self.plot_widget.canvas.save(path)
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"⚠ 导出失败：{exc}")
            self.status_label.setProperty("hasError", True)
            return
        self.status_label.setText(f"✓ 已导出到 {path}")
        self.status_label.setProperty("hasError", False)
        style = self.status_label.style()
        style.unpolish(self.status_label)
        style.polish(self.status_label)

    def to_dict(self) -> dict:
        return self.spec.to_dict()

    def plot_id(self) -> str:
        return self.spec.id
