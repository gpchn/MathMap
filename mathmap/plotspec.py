"""绘图数据模型：图层与图表规格，可 JSON 序列化。"""

from __future__ import annotations

import math
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

TWO_PI = 6.283185307179586

LAYER_KINDS_2D = ["explicit", "parametric", "polar", "implicit", "data"]
LAYER_KINDS_3D = ["surface", "scatter3d", "contour3d"]
KIND_NAMES = {
    "explicit": "显式函数 y=f(x)",
    "parametric": "参数曲线 (x(t), y(t))",
    "polar": "极坐标 r=f(θ)",
    "implicit": "隐函数 f(x,y)=0",
    "data": "数据点 / 折线",
    "surface": "曲面 z=f(x,y)",
    "scatter3d": "三维散点",
    "contour3d": "截面曲线",
}
LINE_STYLES = {"-": "实线", "--": "虚线", ":": "点线", "-.": "点划线"}
CMAPS = ["viridis", "plasma", "inferno", "magma", "cividis", "coolwarm", "Spectral"]

PLOT_COLORS = [
    "#7c3aed",
    "#0891b2",
    "#d97706",
    "#db2777",
    "#059669",
    "#4f46e5",
    "#ea580c",
    "#64748b",
]


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _as_float(value: Any, default: float | None = None) -> float | None:
    try:
        result = float(value)
        if not math.isfinite(result):
            return default
        return result
    except (TypeError, ValueError):
        return default


def _as_float_list(value: Any) -> list[float]:
    if not isinstance(value, (list, tuple)):
        return []
    result: list[float] = []
    for item in value:
        number = _as_float(item)
        if number is None:
            continue
        result.append(number)
    return result


@dataclass
class LayerSpec:
    kind: str = "explicit"
    expr: str = ""
    x_expr: str = ""
    y_expr: str = ""
    x_min: float | None = None
    x_max: float | None = None
    y_min: float | None = None
    y_max: float | None = None
    data_x: list[float] = field(default_factory=list)
    data_y: list[float] = field(default_factory=list)
    data_z: list[float] = field(default_factory=list)
    marker_size: float = 6.0
    z_level: float | None = None
    color: str = ""
    label: str = ""
    line_width: float = 2.0
    line_style: str = "-"
    visible: bool = True
    cmap: str = "viridis"
    alpha: float = 0.9
    samples: int = 1200

    @classmethod
    def from_dict(cls, raw: Any) -> "LayerSpec | None":
        if not isinstance(raw, dict):
            return None
        aliases = {
            "scatter": "scatter3d",
            "points": "scatter3d",
            "point": "scatter3d",
            "contour": "contour3d",
        }
        kind = aliases.get(str(raw.get("kind") or "explicit"), str(raw.get("kind") or "explicit"))
        if kind not in LAYER_KINDS_2D + LAYER_KINDS_3D:
            return None
        layer = cls(
            kind=kind,
            expr=str(raw.get("expr") or ""),
            x_expr=str(raw.get("x_expr") or ""),
            y_expr=str(raw.get("y_expr") or ""),
            x_min=_as_float(raw.get("x_min")),
            x_max=_as_float(raw.get("x_max")),
            y_min=_as_float(raw.get("y_min")),
            y_max=_as_float(raw.get("y_max")),
            data_x=_as_float_list(raw.get("data_x")),
            data_y=_as_float_list(raw.get("data_y")),
            data_z=_as_float_list(raw.get("data_z")),
            marker_size=_as_float(raw.get("marker_size"), 6.0) or 6.0,
            z_level=_as_float(raw.get("z_level", raw.get("z"))),
            color=str(raw.get("color") or ""),
            label=str(raw.get("label") or ""),
            line_width=_as_float(raw.get("line_width"), 2.0) or 2.0,
            line_style=str(raw.get("line_style") or "-"),
            visible=bool(raw.get("visible", True)),
            cmap=str(raw.get("cmap") or "viridis"),
            alpha=_as_float(raw.get("alpha"), 0.9) or 0.9,
            samples=int(_as_float(raw.get("samples"), 1200) or 1200),
        )
        if layer.line_style not in LINE_STYLES:
            layer.line_style = "-"
        layer.line_width = min(max(layer.line_width, 0.5), 12.0)
        layer.alpha = min(max(layer.alpha, 0.05), 1.0)
        layer.samples = min(max(layer.samples, 100), 5000)
        layer.marker_size = min(max(layer.marker_size, 1.0), 30.0)
        if layer.kind == "data" and len(layer.data_x) != len(layer.data_y):
            layer.data_y = layer.data_y[: len(layer.data_x)]
        if layer.kind == "scatter3d":
            count = min(len(layer.data_x), len(layer.data_y), len(layer.data_z))
            layer.data_x = layer.data_x[:count]
            layer.data_y = layer.data_y[:count]
            layer.data_z = layer.data_z[:count]
        return layer

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PlotSpec:
    id: str = field(default_factory=new_id)
    title: str = "未命名图表"
    dimension: str = "2d"
    layers: list[LayerSpec] = field(default_factory=list)
    view: list[float] | None = None
    show_grid: bool = True
    show_legend: bool = True
    aspect: str = "auto"
    annotate: bool = True

    @classmethod
    def from_dict(cls, raw: Any) -> "PlotSpec | None":
        if not isinstance(raw, dict):
            return None
        layers: list[LayerSpec] = []
        for item in raw.get("layers") or []:
            layer = LayerSpec.from_dict(item)
            if layer is not None:
                layers.append(layer)
        dimension = str(raw.get("dimension") or "2d")
        if dimension not in ("2d", "3d"):
            dimension = "2d"
        view = _as_float_list(raw.get("view"))
        spec = cls(
            id=str(raw.get("id") or new_id()),
            title=str(raw.get("title") or "未命名图表"),
            dimension=dimension,
            layers=layers,
            view=view or None,
            show_grid=bool(raw.get("show_grid", True)),
            show_legend=bool(raw.get("show_legend", True)),
            aspect="equal" if raw.get("aspect") == "equal" else "auto",
            annotate=bool(raw.get("annotate", True)),
        )
        return spec

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "dimension": self.dimension,
            "layers": [layer.to_dict() for layer in self.layers],
            "view": self.view,
            "show_grid": self.show_grid,
            "show_legend": self.show_legend,
            "aspect": self.aspect,
            "annotate": self.annotate,
        }

    def summary(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "dimension": self.dimension,
            "layer_count": len(self.layers),
        }


def default_layer(kind: str, dimension: str = "2d") -> LayerSpec:
    if kind == "explicit":
        return LayerSpec(kind="explicit", expr="sin(x)", x_min=-10, x_max=10)
    if kind == "parametric":
        return LayerSpec(
            kind="parametric",
            x_expr="cos(t)",
            y_expr="sin(t)",
            x_min=0,
            x_max=TWO_PI,
        )
    if kind == "polar":
        return LayerSpec(
            kind="polar", expr="1 + cos(theta)", x_min=0, x_max=TWO_PI
        )
    if kind == "implicit":
        return LayerSpec(
            kind="implicit",
            expr="x^2 + y^2 - 1",
            x_min=-2,
            x_max=2,
            y_min=-2,
            y_max=2,
        )
    if kind == "data":
        return LayerSpec(
            kind="data",
            data_x=[0, 1, 2, 3, 4],
            data_y=[0, 1, 4, 9, 16],
        )
    if kind == "surface":
        return LayerSpec(
            kind="surface",
            expr="sin(x) * cos(y)",
            x_min=-5,
            x_max=5,
            y_min=-5,
            y_max=5,
            cmap="viridis",
            alpha=0.9,
        )
    if kind == "scatter3d":
        return LayerSpec(
            kind="scatter3d",
            data_x=[0, 1, 2, 3],
            data_y=[0, 1, 0, 1],
            data_z=[0, 1, 2, 3],
            label="三维散点",
        )
    if kind == "contour3d":
        return LayerSpec(
            kind="contour3d",
            expr="x^2 + y^2 - 1",
            z_level=1.0,
            x_min=-2,
            x_max=2,
            y_min=-2,
            y_max=2,
            label="z = 1 截面",
        )
    return LayerSpec(kind=kind)


def layer_label(layer: LayerSpec, index: int = 0) -> str:
    if layer.label:
        return layer.label[:80]
    kind = layer.kind
    if kind == "explicit":
        text = f"y = {layer.expr}"
    elif kind == "parametric":
        text = f"({layer.x_expr}, {layer.y_expr})"
    elif kind == "polar":
        text = f"r = {layer.expr}"
    elif kind == "implicit":
        text = f"{layer.expr} = 0"
    elif kind == "data":
        text = f"数据 {index + 1}"
    elif kind == "surface":
        text = f"z = {layer.expr}"
    elif kind == "scatter3d":
        text = f"三维散点 {index + 1}（{len(layer.data_x)} 个）"
    elif kind == "contour3d":
        text = f"z = {layer.z_level if layer.z_level is not None else 0:g} 截面"
    else:
        text = kind
    return text[:80]
