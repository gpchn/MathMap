"""单个绘图视图：画布 + 图层列表。"""

from __future__ import annotations

import base64
import json
import re
import urllib.parse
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

from ..colors import is_color_like
from ..config import DATA_DIR, ensure_dirs
from ..plotspec import (
    KIND_NAMES,
    LAYER_KINDS_2D,
    LAYER_KINDS_3D,
    PLOT_COLORS,
    LayerSpec,
    PlotSpec,
    default_layer,
    layer_label,
)
from .plot_canvas import PlotWidget


def _color_icon(color: str) -> QIcon:
    fill = QColor(color) if color and is_color_like(color) else QColor("#9ca3af")
    if not fill.isValid():
        fill = QColor("#9ca3af")
    pixmap = QPixmap(14, 14)
    pixmap.fill(fill)
    return QIcon(pixmap)


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", text or "").strip(" .")
    return cleaned[:60] or "plot"


def _decode_data_url(url: str) -> bytes:
    if not url or not url.startswith("data:"):
        raise ValueError("导出数据格式不正确")
    header, _, data = url.partition(",")
    if not data:
        raise ValueError("导出数据为空")
    if ";base64" in header:
        return base64.b64decode(data)
    return urllib.parse.unquote_to_bytes(data)


class PlotTab(QWidget):
    changed = Signal()
    title_changed = Signal(str)
    figure_ready = Signal(str, str)

    def __init__(self, spec: PlotSpec | None = None, parent=None):
        super().__init__(parent)
        self.spec = spec or PlotSpec(title="新建图表", dimension="2d", layers=[])
        self._updating_list = False
        self._needs_render = True
        self._pending_export: tuple[str, str] | None = None
        self._thumb_queue: list[tuple[str, str]] = []
        self._thumb_signatures: dict[str, str] = {}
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
        header_layout.setContentsMargins(12, 6, 12, 6)
        header_layout.setSpacing(8)

        self.title_edit = QLineEdit(self.spec.title)
        self.title_edit.setObjectName("plotTitle")
        self.title_edit.setToolTip("图表标题")
        self.title_edit.setMinimumWidth(120)
        self.title_edit.editingFinished.connect(self._on_title_edited)

        self.dimension_label = QLabel()
        self.dimension_label.setObjectName("dimensionBadge")

        self.export_button = QPushButton("导出")
        self.export_button.setObjectName("ghostButton")
        self.export_button.setToolTip("导出当前图表")
        export_menu = QMenu(self.export_button)
        self.export_png_action = export_menu.addAction("导出 PNG")
        self.export_png_action.triggered.connect(lambda: self.export_image("png"))
        self.export_svg_action = export_menu.addAction("导出 SVG（仅 2D）")
        self.export_svg_action.triggered.connect(lambda: self.export_image("svg"))
        self.export_button.setMenu(export_menu)
        self.reset_button = QPushButton("重置视图")
        self.reset_button.setObjectName("ghostButton")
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

        view_options = QWidget()
        view_options.setObjectName("viewOptions")
        view_options.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        view_options_layout = QHBoxLayout(view_options)
        view_options_layout.setContentsMargins(9, 2, 9, 2)
        view_options_layout.setSpacing(10)
        view_options_layout.addWidget(self.grid_check)
        view_options_layout.addWidget(self.legend_check)
        view_options_layout.addWidget(self.aspect_check)

        header_layout.addWidget(self.title_edit, 1)
        header_layout.addWidget(self.dimension_label)
        header_layout.addWidget(view_options)
        header_layout.addWidget(self.reset_button)
        header_layout.addWidget(self.export_button)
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
        layer_header.setSpacing(6)
        layer_title = QLabel("图层")
        layer_title.setObjectName("panelTitle")
        self.layer_count_label = QLabel("0")
        self.layer_count_label.setObjectName("countBadge")
        self.layer_count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.layer_count_label.setFixedHeight(18)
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

        self.plot_widget = PlotWidget()
        self.plot_widget.export_ready.connect(self._on_export_ready)
        self.plot_widget.thumbnail_ready.connect(self._on_thumbnail)
        self.plot_widget.render_error.connect(self._on_render_error)
        body.addWidget(self.plot_widget)
        body.setSizes([180, 760])
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        root.addWidget(body, 1)

        self.footer = QWidget()
        self.footer.setObjectName("plotFooter")
        footer_layout = QHBoxLayout(self.footer)
        footer_layout.setContentsMargins(12, 3, 12, 3)
        self.status_label = QLabel("")
        self.status_label.setObjectName("plotStatus")
        footer_layout.addWidget(self.status_label, 1)
        self.footer.hide()
        root.addWidget(self.footer)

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
        self.export_svg_action.setEnabled(spec.dimension != "3d")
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
            color = (
                layer.color
                if layer.color and is_color_like(layer.color)
                else PLOT_COLORS[index % len(PLOT_COLORS)]
            )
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
        self._update_buttons()

    def _update_buttons(self) -> None:
        row = self.layer_list.currentRow()
        has_selection = row >= 0
        self.delete_button.setVisible(has_selection)
        self.up_button.setVisible(has_selection and row > 0)
        self.down_button.setVisible(
            has_selection and row < len(self.spec.layers) - 1
        )

    def _on_layer_selected(self, row: int) -> None:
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
        self._needs_render = True
        if self.isVisible():
            self._render_timer.start()

    def _render_now(self) -> None:
        if not self.isVisible():
            return
        self._needs_render = False
        errors = self.plot_widget.set_spec(self.spec)
        if errors:
            self._set_status("⚠ " + "；".join(errors[:2]), True)
        else:
            self._set_status("")
            if self.spec.layers:
                plot_id = self.spec.id
                QTimer.singleShot(
                    1500, lambda: self._capture_thumbnail(plot_id)
                )

    def _capture_thumbnail(self, plot_id: str) -> None:
        if plot_id != self.spec.id or not self.isVisible() or not self.spec.layers:
            return
        try:
            signature = json.dumps(
                self.spec.to_dict(), sort_keys=True, ensure_ascii=False
            )
        except (TypeError, ValueError):
            signature = ""
        path = DATA_DIR / "thumbnails" / f"{plot_id}.png"
        if (
            signature
            and path.exists()
            and self._thumb_signatures.get(plot_id) == signature
        ):
            return
        if any(queued == (plot_id, signature) for queued in self._thumb_queue):
            return
        self._thumb_queue.append((plot_id, signature))
        self.plot_widget.thumbnail()

    def _on_thumbnail(self, data_url: str) -> None:
        if self._thumb_queue:
            plot_id, signature = self._thumb_queue.pop(0)
        else:
            plot_id, signature = self.spec.id, ""
        if not data_url or not plot_id:
            return
        try:
            data = _decode_data_url(data_url)
            target = DATA_DIR / "thumbnails"
            target.mkdir(parents=True, exist_ok=True)
            (target / f"{plot_id}.png").write_bytes(data)
        except Exception:  # noqa: BLE001
            return
        if signature:
            self._thumb_signatures[plot_id] = signature
        self.figure_ready.emit(plot_id, data_url)

    def refresh_canvas(self) -> None:
        if self._needs_render:
            self._render_now()
        else:
            self.plot_widget.refresh()

    def showEvent(self, event):  # noqa: N802 - Qt 命名
        super().showEvent(event)
        QTimer.singleShot(0, self.refresh_canvas)

    def _set_status(self, text: str, error: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setProperty("hasError", bool(error))
        self.footer.setVisible(bool(text.strip()))
        style = self.status_label.style()
        style.unpolish(self.status_label)
        style.polish(self.status_label)

    def _on_render_error(self, message: str) -> None:
        self._thumb_queue.clear()
        self._pending_export = None
        self._set_status("⚠ " + message, True)

    # ---------------------------------------------------------------- export
    def export_image(self, fmt: str) -> None:
        if fmt == "svg" and self.spec.dimension == "3d":
            self._set_status("⚠ 3D 图不支持 SVG 导出，请使用 PNG", True)
            return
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
        self._pending_export = (fmt, path)
        self.plot_widget.export_image(fmt)
        # export_ready 在异步回调里完成写入

    def _on_export_ready(self, fmt: str, data_url: str) -> None:
        pending = self._pending_export
        self._pending_export = None
        if pending is None:
            return
        expected_fmt, path = pending
        if fmt != expected_fmt:
            self._set_status(f"⚠ 导出格式不匹配：{fmt}", True)
            return
        try:
            data = _decode_data_url(data_url)
            Path(path).write_bytes(data)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"⚠ 导出失败：{exc}", True)
            return
        self._set_status(f"✓ 已导出到 {path}")

    def to_dict(self) -> dict:
        return self.spec.to_dict()

    def plot_id(self) -> str:
        return self.spec.id
