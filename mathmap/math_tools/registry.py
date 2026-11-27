"""工具注册表、JSON Schema 与统一调度。"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from .base import ToolOutcome, error_outcome
from .linear import tool_matrix
from .plotting import PlotContext, tool_plot, tool_plot3d
from .python_tool import tool_python
from .stats_tool import tool_stats
from .symbolic import tool_calculus, tool_simplify, tool_solve

MAX_TOOL_ROUNDS = 8


@dataclass
class ToolContext:
    plot: PlotContext = field(default_factory=PlotContext)
    confirm_python: Callable[[str, str], bool] | None = None
    cancel_event: threading.Event | None = None


TOOL_FUNCTIONS: dict[str, Callable[[dict, Any], ToolOutcome]] = {
    "solve": tool_solve,
    "calculus": tool_calculus,
    "simplify": tool_simplify,
    "matrix": tool_matrix,
    "stats": tool_stats,
    "plot": tool_plot,
    "plot3d": tool_plot3d,
    "python": tool_python,
}


def _obj(properties: dict, required: list[str] | None = None, description: str = "") -> dict:
    schema = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        schema["required"] = required
    if description:
        schema["description"] = description
    return schema


_LAYER_2D = {
    "type": "object",
    "properties": {
        "kind": {
            "type": "string",
            "enum": ["explicit", "parametric", "polar", "implicit", "data"],
            "description": "图层类型",
        },
        "expr": {
            "type": "string",
            "description": "显式函数 y=f(x)、极坐标 r=f(theta) 或隐函数 f(x,y)=0 的表达式",
        },
        "x_expr": {"type": "string", "description": "参数方程的 x(t)"},
        "y_expr": {"type": "string", "description": "参数方程的 y(t)"},
        "x_min": {
            "type": "number",
            "description": "显式函数的 x 下限；参数/极坐标的 t 或 theta 下限；隐函数的 x 下限",
        },
        "x_max": {
            "type": "number",
            "description": "显式函数的 x 上限；参数/极坐标的 t 或 theta 上限；隐函数的 x 上限",
        },
        "y_min": {"type": "number", "description": "隐函数的 y 下限"},
        "y_max": {"type": "number", "description": "隐函数的 y 上限"},
        "data_x": {"type": "array", "items": {"type": "number"}, "description": "数据图层的 x 值"},
        "data_y": {"type": "array", "items": {"type": "number"}, "description": "数据图层的 y 值"},
        "color": {"type": "string", "description": "颜色，如 #2563eb 或 red；可省略"},
        "label": {"type": "string", "description": "图例标签"},
        "line_width": {"type": "number", "description": "线宽，默认 2"},
        "line_style": {"type": "string", "enum": ["-", "--", ":", "-."], "description": "线型"},
        "visible": {"type": "boolean"},
    },
    "required": ["kind"],
    "additionalProperties": False,
}

_LAYER_3D = {
    "type": "object",
    "properties": {
        "kind": {
            "type": "string",
            "enum": [
                "surface",
                "scatter3d",
                "scatter",
                "points",
                "contour3d",
                "contour",
            ],
            "description": "surface 曲面 / scatter3d 三维散点 / contour3d 截面曲线",
        },
        "expr": {
            "type": "string",
            "description": "surface 的 z=f(x,y)；contour3d 的 f(x,y)=0；散点也可用 [x,y,z] 表示单个点",
        },
        "x_min": {"type": "number"},
        "x_max": {"type": "number"},
        "y_min": {"type": "number"},
        "y_max": {"type": "number"},
        "z": {
            "type": "number",
            "description": "contour3d 必填：截面高度，例如 z=1",
        },
        "data_x": {
            "type": "array",
            "items": {"type": "number"},
            "description": "散点的 x 坐标数组",
        },
        "data_y": {
            "type": "array",
            "items": {"type": "number"},
            "description": "散点的 y 坐标数组",
        },
        "data_z": {
            "type": "array",
            "items": {"type": "number"},
            "description": "散点的 z 坐标数组",
        },
        "points": {
            "type": "array",
            "items": {"type": "array"},
            "description": "散点列表，每项 [x, y, z]",
        },
        "marker_size": {"type": "number", "description": "散点大小，默认 6"},
        "color": {"type": "string", "description": "颜色，如 #7c3aed 或 red；可省略"},
        "cmap": {
            "type": "string",
            "enum": ["viridis", "plasma", "inferno", "magma", "cividis", "coolwarm", "Spectral"],
            "description": "曲面颜色映射",
        },
        "alpha": {"type": "number", "description": "透明度 0.05-1"},
        "line_width": {"type": "number", "description": "截面曲线线宽，默认 2"},
        "label": {"type": "string"},
        "visible": {"type": "boolean"},
    },
    "required": ["kind"],
    "additionalProperties": False,
}

TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "solve",
            "description": "解方程、方程组或不等式。表达式用 ^ 表示幂、* 表示乘；方程用 =，不等式用 < <= > >=。",
            "parameters": _obj(
                {
                    "equations": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "方程/不等式列表，如 ['x^2-5*x+6=0'] 或 ['x+y=3','x-y=1']",
                    },
                    "variables": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "未知数，如 ['x','y']；省略时自动识别",
                    },
                    "domain": {
                        "type": "string",
                        "enum": ["real", "complex", "integer", "positive"],
                        "description": "解域，默认 real",
                    },
                    "numeric": {"type": "boolean", "description": "是否同时返回数值近似"},
                },
                ["equations"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculus",
            "description": "微积分运算：求导、积分（不定/定积分）、极限、级数展开、求和。角度用弧度。",
            "parameters": _obj(
                {
                    "operation": {
                        "type": "string",
                        "enum": ["derivative", "integral", "limit", "series", "sum"],
                    },
                    "expression": {"type": "string", "description": "被运算的表达式"},
                    "variable": {"type": "string", "description": "变量，默认 x；求和时常用 n"},
                    "order": {
                        "type": "integer",
                        "description": "导数阶数（默认 1）或级数项数（默认 6）",
                    },
                    "lower": {"type": "string", "description": "定积分/求和下限，可写 -oo 或 1"},
                    "upper": {"type": "string", "description": "定积分/求和上限，可写 oo"},
                    "point": {"type": "string", "description": "极限点或级数展开点，默认 0"},
                    "direction": {
                        "type": "string",
                        "enum": ["+", "-", "both"],
                        "description": "极限方向，默认 both",
                    },
                },
                ["operation", "expression"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "simplify",
            "description": "化简、展开、因式分解、通分、部分分式、三角化简、约分。",
            "parameters": _obj(
                {
                    "expression": {"type": "string"},
                    "operation": {
                        "type": "string",
                        "enum": [
                            "simplify",
                            "expand",
                            "factor",
                            "together",
                            "apart",
                            "trigsimp",
                            "cancel",
                            "ratsimp",
                        ],
                    },
                    "variable": {"type": "string", "description": "部分分式等操作使用的变量，默认 x"},
                },
                ["expression"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "matrix",
            "description": "线性代数：行列式、逆、秩、特征值、特征向量、线性方程组、矩阵乘法、转置、行最简形。",
            "parameters": _obj(
                {
                    "operation": {
                        "type": "string",
                        "enum": [
                            "det",
                            "inverse",
                            "rank",
                            "eigenvalues",
                            "eigenvectors",
                            "solve",
                            "multiply",
                            "transpose",
                            "rref",
                        ],
                    },
                    "matrix": {
                        "type": "array",
                        "description": "二维数组，如 [[1,2],[3,4]]；元素可为数字或字符串表达式",
                        "items": {"type": "array"},
                    },
                    "matrix_b": {
                        "type": "array",
                        "description": "solve 时是列向量（如 [5,1] 或 [[5],[1]]）；multiply 时是第二个矩阵",
                        "items": {},
                    },
                },
                ["operation", "matrix"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stats",
            "description": "统计与概率：描述统计、线性回归、相关、概率分布、t 检验、卡方检验、正态性检验。",
            "parameters": _obj(
                {
                    "operation": {
                        "type": "string",
                        "enum": [
                            "describe",
                            "linear_regression",
                            "correlation",
                            "distribution",
                            "ttest",
                            "chi2",
                            "normality",
                        ],
                    },
                    "data": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "主数据数组",
                    },
                    "data_y": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "第二组数据（回归/相关/双样本检验）",
                    },
                    "distribution": {
                        "type": "string",
                        "enum": [
                            "normal",
                            "uniform",
                            "exponential",
                            "binomial",
                            "poisson",
                            "t",
                            "chi2",
                            "f",
                            "beta",
                            "gamma",
                        ],
                    },
                    "params": {
                        "type": "object",
                        "description": "分布参数，如 {'loc':0,'scale':1} 或 {'n':10,'p':0.5}",
                    },
                    "x": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "分布求值点（pdf/pmf 与 cdf）",
                    },
                    "test": {
                        "type": "string",
                        "enum": ["one_sample", "two_sample", "paired"],
                    },
                    "popmean": {"type": "number", "description": "单样本 t 检验的原假设均值"},
                    "table": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "number"}},
                        "description": "卡方检验的二维列联表",
                    },
                    "alpha": {"type": "number", "description": "显著性水平，默认 0.05"},
                },
                ["operation"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plot",
            "description": "绘制 2D 图像：显式函数、参数曲线、极坐标、隐函数、数据点。mode=new 新建并显示；在同一张图上追加时用 mode=append 并传当前 plot_id。显式函数会自动标注零点、极值、交点。",
            "parameters": _obj(
                {
                    "title": {"type": "string", "description": "图表标题"},
                    "mode": {
                        "type": "string",
                        "enum": ["new", "append"],
                        "description": "new 新建一张图并显示；append 追加到当前图",
                    },
                    "plot_id": {
                        "type": "string",
                        "description": "append 时可选；默认使用当前图 id",
                    },
                    "layers": {"type": "array", "items": _LAYER_2D, "description": "图层列表"},
                    "view": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "可选视图范围 [xmin,xmax,ymin,ymax]",
                    },
                    "show_grid": {"type": "boolean"},
                    "show_legend": {"type": "boolean"},
                    "aspect": {"type": "string", "enum": ["auto", "equal"]},
                    "annotate": {
                        "type": "boolean",
                        "description": "是否自动标注零点/极值/交点，默认 true；图太密时可设为 false",
                    },
                },
                ["layers"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "plot3d",
            "description": "绘制 3D 图像：曲面 z=f(x,y)、三维散点、截面曲线。mode=new 新建并显示；在同一张图上叠加时用 mode=append 并传当前 plot_id。",
            "parameters": _obj(
                {
                    "title": {"type": "string"},
                    "mode": {"type": "string", "enum": ["new", "append"]},
                    "plot_id": {"type": "string"},
                    "layers": {"type": "array", "items": _LAYER_3D},
                    "view": {
                        "type": "array",
                        "items": {"type": "number"},
                        "description": "可选 [xmin,xmax,ymin,ymax,zmin,zmax]",
                    },
                    "show_grid": {"type": "boolean"},
                },
                ["layers"],
            ),
        },
    },
    {
        "type": "function",
        "function": {
            "name": "python",
            "description": "在受限子进程中执行 Python 代码，用于其他数学工具无法完成的计算。用户会先看到代码并确认。代码可 print 或给 result 变量赋值；不要用它画图。",
            "parameters": _obj(
                {
                    "code": {"type": "string", "description": "要执行的 Python 代码"},
                    "description": {"type": "string", "description": "一句话说明这段代码要做什么"},
                },
                ["code"],
            ),
        },
    },
]


def dispatch_tool(name: str, args: dict, ctx: ToolContext | None = None) -> ToolOutcome:
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return error_outcome(f"未知工具：{name}")
    if not isinstance(args, dict):
        return error_outcome("工具参数必须是 JSON 对象")
    try:
        if name in {"plot", "plot3d"}:
            context = ctx.plot if ctx is not None else PlotContext()
            return func(args, context)
        return func(args, ctx)
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"工具 {name} 执行异常：{exc}")
