"""图层编辑表单：修改图层参数并应用到图表。"""

from __future__ import annotations

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..math_tools.base import ToolError
from ..math_tools.plotting import validate_layer
from ..plotspec import (
    CMAPS,
    LAYER_KINDS_2D,
    LAYER_KINDS_3D,
    LINE_STYLES,
    LayerSpec,
    default_layer,
)

KIND_NAMES = {
    "explicit": "显式函数 y=f(x)",
    "parametric": "参数曲线 (x(t), y(t))",
    "polar": "极坐标 r=f(θ)",
    "implicit": "隐函数 f(x,y)=0",
    "data": "数据点 / 折线",
    "surface": "曲面 z=f(x,y)",
}

_NUMBER_SPLIT = re.compile(r"[\s,;，；]+")


def _parse_numbers(text: str) -> list[float]:
    values: list[float] = []
    for token in _NUMBER_SPLIT.split(str(text or "").strip()):
        if not token:
            continue
        try:
            values.append(float(token))
        except ValueError as exc:
            raise ToolError(f"无法识别的数字：{token}") from exc
    return values


class LayerEditor(QWidget):
    """一个图层的编辑表单。通过 layer_applied 信号把校验后的图层交给父组件。"""

    layer_applied = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("layerEditor")
        self._dimension = "2d"
        self._index = 0
        self._color = ""
        self._loading = False

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 12)
        root.setSpacing(8)

        self.form_container = QWidget()
        self.form_container.setObjectName("layerForm")
        self.form = QFormLayout(self.form_container)
        self.form.setContentsMargins(0, 0, 6, 4)
        self.form.setSpacing(7)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.kind_combo = QComboBox()
        self.kind_combo.currentIndexChanged.connect(self._on_kind_changed)

        self.label_edit = QLineEdit()
        self.label_edit.setPlaceholderText("留空则自动生成")

        color_row = QWidget()
        color_layout = QHBoxLayout(color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(6)
        self.color_button = QPushButton("选择颜色")
        self.color_button.clicked.connect(self._pick_color)
        self.color_auto_button = QPushButton("自动")
        self.color_auto_button.setToolTip("使用主题调色板中的颜色")
        self.color_auto_button.clicked.connect(self._clear_color)
        self.color_value = QLabel("自动")
        self.color_value.setObjectName("mutedLabel")
        color_layout.addWidget(self.color_button)
        color_layout.addWidget(self.color_auto_button)
        color_layout.addWidget(self.color_value, 1)

        style_row = QWidget()
        style_layout = QHBoxLayout(style_row)
        style_layout.setContentsMargins(0, 0, 0, 0)
        style_layout.setSpacing(6)
        self.style_combo = QComboBox()
        for style, name in LINE_STYLES.items():
            self.style_combo.addItem(name, style)
        self.width_spin = QDoubleSpinBox()
        self.width_spin.setRange(0.5, 12.0)
        self.width_spin.setSingleStep(0.5)
        self.width_spin.setDecimals(1)
        self.width_spin.setSuffix(" px")
        self.width_spin.setValue(2.0)
        style_layout.addWidget(self.style_combo, 2)
        style_layout.addWidget(self.width_spin, 1)

        self.visible_check = QComboBox()
        self.visible_check.addItem("显示", True)
        self.visible_check.addItem("隐藏", False)

        self.expr_edit = QLineEdit()
        self.x_expr_edit = QLineEdit()
        self.y_expr_edit = QLineEdit()

        self.x_min_spin = self._number_spin(-1e6, 1e6, -10.0)
        self.x_max_spin = self._number_spin(-1e6, 1e6, 10.0)
        self.y_min_spin = self._number_spin(-1e6, 1e6, -10.0)
        self.y_max_spin = self._number_spin(-1e6, 1e6, 10.0)

        x_range_row = QWidget()
        x_range_layout = QHBoxLayout(x_range_row)
        x_range_layout.setContentsMargins(0, 0, 0, 0)
        x_range_layout.setSpacing(6)
        x_range_layout.addWidget(QLabel("从"))
        x_range_layout.addWidget(self.x_min_spin, 1)
        x_range_layout.addWidget(QLabel("到"))
        x_range_layout.addWidget(self.x_max_spin, 1)

        y_range_row = QWidget()
        y_range_layout = QHBoxLayout(y_range_row)
        y_range_layout.setContentsMargins(0, 0, 0, 0)
        y_range_layout.setSpacing(6)
        y_range_layout.addWidget(QLabel("从"))
        y_range_layout.addWidget(self.y_min_spin, 1)
        y_range_layout.addWidget(QLabel("到"))
        y_range_layout.addWidget(self.y_max_spin, 1)

        self.samples_spin = QSpinBox()
        self.samples_spin.setRange(100, 4000)
        self.samples_spin.setSingleStep(100)
        self.samples_spin.setValue(1200)

        self.data_x_edit = QPlainTextEdit()
        self.data_x_edit.setPlaceholderText("x 值，用逗号或空格分隔，如：0, 1, 2, 3\n也可以直接粘贴两列数据（x y）")
        self.data_x_edit.setFixedHeight(62)
        self.data_y_edit = QPlainTextEdit()
        self.data_y_edit.setPlaceholderText("y 值，与 x 一一对应")
        self.data_y_edit.setFixedHeight(62)

        self.cmap_combo = QComboBox()
        self.cmap_combo.addItems(CMAPS)
        self.alpha_spin = self._number_spin(0.05, 1.0, 0.9)
        self.alpha_spin.setSingleStep(0.05)
        self.alpha_spin.setDecimals(2)

        self._label_kind = QLabel("类型")
        self._label_label = QLabel("图例标签")
        self._label_color = QLabel("颜色")
        self._label_style = QLabel("线型 / 线宽")
        self._label_visible = QLabel("可见性")
        self._label_expr = QLabel("表达式")
        self._label_x_expr = QLabel("x(t)")
        self._label_y_expr = QLabel("y(t)")
        self._label_x_range = QLabel("范围")
        self._label_y_range = QLabel("y 范围")
        self._label_samples = QLabel("采样点")
        self._label_data_x = QLabel("x 数据")
        self._label_data_y = QLabel("y 数据")
        self._label_cmap = QLabel("配色")
        self._label_alpha = QLabel("透明度")

        self.form.addRow(self._label_kind, self.kind_combo)
        self.form.addRow(self._label_label, self.label_edit)
        self.form.addRow(self._label_color, color_row)
        self.form.addRow(self._label_style, style_row)
        self.form.addRow(self._label_visible, self.visible_check)
        self.form.addRow(self._label_expr, self.expr_edit)
        self.form.addRow(self._label_x_expr, self.x_expr_edit)
        self.form.addRow(self._label_y_expr, self.y_expr_edit)
        self.form.addRow(self._label_x_range, x_range_row)
        self.form.addRow(self._label_y_range, y_range_row)
        self.form.addRow(self._label_samples, self.samples_spin)
        self.form.addRow(self._label_data_x, self.data_x_edit)
        self.form.addRow(self._label_data_y, self.data_y_edit)
        self.form.addRow(self._label_cmap, self.cmap_combo)
        self.form.addRow(self._label_alpha, self.alpha_spin)

        scroll = QScrollArea()
        scroll.setObjectName("layerEditorScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.form_container)
        root.addWidget(scroll, 1)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        self.status_label = QLabel("")
        self.status_label.setObjectName("editorStatus")
        self.status_label.setWordWrap(True)
        self.apply_button = QPushButton("应用修改")
        self.apply_button.setObjectName("primaryButton")
        self.apply_button.clicked.connect(self.apply)
        action_row.addWidget(self.status_label, 1)
        action_row.addWidget(self.apply_button)
        root.addLayout(action_row)

    @staticmethod
    def _number_spin(lo: float, hi: float, value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(lo, hi)
        spin.setDecimals(4)
        spin.setSingleStep(0.5)
        spin.setValue(value)
        return spin

    # ------------------------------------------------------------------ state
    def set_layer(self, layer: LayerSpec | None, dimension: str, index: int) -> None:
        self._loading = True
        self._dimension = "3d" if dimension == "3d" else "2d"
        self._index = index
        kinds = LAYER_KINDS_3D if self._dimension == "3d" else LAYER_KINDS_2D
        self.kind_combo.blockSignals(True)
        self.kind_combo.clear()
        for kind in kinds:
            self.kind_combo.addItem(KIND_NAMES.get(kind, kind), kind)
        self.kind_combo.blockSignals(False)

        if layer is None:
            self.setEnabled(False)
            self.status_label.setText("")
            self._loading = False
            return
        self.setEnabled(True)
        self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(layer.kind)))
        self.label_edit.setText(layer.label)
        self._color = layer.color
        self._refresh_color()
        self.style_combo.setCurrentIndex(max(0, self.style_combo.findData(layer.line_style)))
        self.width_spin.setValue(layer.line_width)
        self.visible_check.setCurrentIndex(0 if layer.visible else 1)
        self.expr_edit.setText(layer.expr)
        self.x_expr_edit.setText(layer.x_expr)
        self.y_expr_edit.setText(layer.y_expr)
        self.x_min_spin.setValue(layer.x_min if layer.x_min is not None else -10.0)
        self.x_max_spin.setValue(layer.x_max if layer.x_max is not None else 10.0)
        self.y_min_spin.setValue(layer.y_min if layer.y_min is not None else -10.0)
        self.y_max_spin.setValue(layer.y_max if layer.y_max is not None else 10.0)
        self.samples_spin.setValue(layer.samples)
        self.data_x_edit.setPlainText(", ".join(f"{v:g}" for v in layer.data_x))
        self.data_y_edit.setPlainText(", ".join(f"{v:g}" for v in layer.data_y))
        self.cmap_combo.setCurrentText(layer.cmap if layer.cmap in CMAPS else "viridis")
        self.alpha_spin.setValue(layer.alpha)
        self.status_label.setText("")
        self._update_visibility(layer.kind)
        self._loading = False

    def clear(self) -> None:
        self.set_layer(None, self._dimension, 0)

    # ------------------------------------------------------------------- form
    def _on_kind_changed(self) -> None:
        if self._loading:
            return
        kind = self.kind_combo.currentData()
        if not kind:
            return
        defaults = default_layer(str(kind), self._dimension)
        self.expr_edit.setText(defaults.expr)
        self.x_expr_edit.setText(defaults.x_expr)
        self.y_expr_edit.setText(defaults.y_expr)
        if defaults.x_min is not None:
            self.x_min_spin.setValue(defaults.x_min)
        if defaults.x_max is not None:
            self.x_max_spin.setValue(defaults.x_max)
        if defaults.y_min is not None:
            self.y_min_spin.setValue(defaults.y_min)
        if defaults.y_max is not None:
            self.y_max_spin.setValue(defaults.y_max)
        self.samples_spin.setValue(defaults.samples)
        self.data_x_edit.setPlainText(", ".join(f"{v:g}" for v in defaults.data_x))
        self.data_y_edit.setPlainText(", ".join(f"{v:g}" for v in defaults.data_y))
        self.cmap_combo.setCurrentText(defaults.cmap)
        self.alpha_spin.setValue(defaults.alpha)
        self._update_visibility(str(kind))
        self.status_label.setText("已切换类型，记得点击「应用修改」")

    def _update_visibility(self, kind: str) -> None:
        show = {
            "expr": kind in {"explicit", "polar", "implicit", "surface"},
            "x_expr": kind == "parametric",
            "y_expr": kind == "parametric",
            "x_range": kind in {"explicit", "parametric", "polar", "implicit", "surface"},
            "y_range": kind in {"implicit", "surface"},
            "samples": kind in {"explicit", "parametric", "polar"},
            "data_x": kind == "data",
            "data_y": kind == "data",
            "cmap": kind == "surface",
            "alpha": kind == "surface",
            "style": kind != "surface",
            "color": kind != "surface",
        }
        rows = [
            (self._label_expr, show["expr"]),
            (self._label_x_expr, show["x_expr"]),
            (self._label_y_expr, show["y_expr"]),
            (self._label_x_range, show["x_range"]),
            (self._label_y_range, show["y_range"]),
            (self._label_samples, show["samples"]),
            (self._label_data_x, show["data_x"]),
            (self._label_data_y, show["data_y"]),
            (self._label_cmap, show["cmap"]),
            (self._label_alpha, show["alpha"]),
            (self._label_style, show["style"]),
            (self._label_color, show["color"]),
        ]
        for label, visible in rows:
            row = self.form.getWidgetPosition(label)[0]
            if row >= 0:
                self.form.setRowVisible(row, visible)

        if kind == "explicit":
            self._label_expr.setText("y = f(x)")
            self._label_x_range.setText("x 范围")
            self.expr_edit.setPlaceholderText("例如 sin(x)、x^2 - 3*x + 1")
        elif kind == "polar":
            self._label_expr.setText("r = f(θ)")
            self._label_x_range.setText("θ 范围")
            self.expr_edit.setPlaceholderText("例如 1 + cos(theta)")
        elif kind == "implicit":
            self._label_expr.setText("f(x, y) = 0")
            self._label_x_range.setText("x 范围")
            self.expr_edit.setPlaceholderText("例如 x^2 + y^2 - 1，也可写 x^2 + y^2 = 1")
        elif kind == "surface":
            self._label_expr.setText("z = f(x, y)")
            self._label_x_range.setText("x 范围")
            self.expr_edit.setPlaceholderText("例如 sin(x) * cos(y)")
        elif kind == "parametric":
            self._label_x_range.setText("t 范围")
            self.x_expr_edit.setPlaceholderText("例如 cos(t)")
            self.y_expr_edit.setPlaceholderText("例如 sin(t)")

    def _pick_color(self) -> None:
        initial = QColor(self._color) if self._color else QColor("#2563eb")
        color = QColorDialog.getColor(initial, self, "选择图层颜色")
        if color.isValid():
            self._color = color.name()
            self._refresh_color()

    def _clear_color(self) -> None:
        self._color = ""
        self._refresh_color()

    def _refresh_color(self) -> None:
        if self._color and QColor(self._color).isValid():
            self.color_button.setStyleSheet(
                f"background-color: {self._color}; color: #ffffff; border: 1px solid {self._color};"
            )
            self.color_value.setText(self._color)
        else:
            self.color_button.setStyleSheet("")
            self.color_value.setText("自动")

    # ------------------------------------------------------------------ apply
    def _read_data(self) -> tuple[list[float], list[float]]:
        x_text = self.data_x_edit.toPlainText().strip()
        y_text = self.data_y_edit.toPlainText().strip()
        if not x_text and not y_text:
            raise ToolError("请填写 x 与 y 数据")
        if not y_text:
            lines = [line for line in x_text.splitlines() if line.strip()]
            if len(lines) >= 2:
                pairs: list[tuple[float, float]] = []
                for line in lines:
                    values = _parse_numbers(line)
                    if len(values) != 2:
                        pairs = []
                        break
                    pairs.append((values[0], values[1]))
                if pairs:
                    return [p[0] for p in pairs], [p[1] for p in pairs]
        xs = _parse_numbers(x_text)
        ys = _parse_numbers(y_text)
        if not xs or not ys:
            raise ToolError("x 与 y 数据都不能为空")
        if len(xs) != len(ys):
            raise ToolError(f"x 有 {len(xs)} 个数，y 有 {len(ys)} 个数，长度必须相同")
        return xs, ys

    def apply(self) -> None:
        if self._loading:
            return
        kind = str(self.kind_combo.currentData() or "explicit")
        raw = {
            "kind": kind,
            "expr": self.expr_edit.text().strip(),
            "x_expr": self.x_expr_edit.text().strip(),
            "y_expr": self.y_expr_edit.text().strip(),
            "x_min": self.x_min_spin.value(),
            "x_max": self.x_max_spin.value(),
            "y_min": self.y_min_spin.value(),
            "y_max": self.y_max_spin.value(),
            "color": self._color,
            "label": self.label_edit.text().strip(),
            "line_width": self.width_spin.value(),
            "line_style": self.style_combo.currentData(),
            "visible": bool(self.visible_check.currentData()),
            "samples": self.samples_spin.value(),
            "cmap": self.cmap_combo.currentText(),
            "alpha": self.alpha_spin.value(),
        }
        try:
            if kind == "data":
                raw["data_x"], raw["data_y"] = self._read_data()
            layer = validate_layer(raw, self._index, self._dimension)
        except ToolError as exc:
            self.status_label.setText(f"⚠ {exc}")
            return
        except Exception as exc:  # noqa: BLE001
            self.status_label.setText(f"⚠ 参数有误：{exc}")
            return
        self.status_label.setText("✓ 已应用")
        self.layer_applied.emit(layer)
