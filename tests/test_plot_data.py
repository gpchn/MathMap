"""PlotSpec → Plotly 数据转换的单元测试（无 GUI）。"""

from __future__ import annotations

import json

import pytest

from mathmap.colors import is_color_like
from mathmap.plot_data import build_figure
from mathmap.plotspec import LayerSpec, PlotSpec, default_layer


def _figure(spec: PlotSpec) -> dict:
    figure, errors = build_figure(spec)
    assert errors == []
    return figure


def test_explicit_layer():
    figure = _figure(PlotSpec(layers=[default_layer("explicit")]))
    trace = figure["data"][0]
    assert trace["type"] == "scatter"
    assert trace["mode"] == "lines"
    assert len(trace["x"]) >= 300
    assert trace["x"][0] == -10.0
    assert trace["x"][-1] == 10.0
    assert all(y is None or isinstance(y, float) for y in trace["y"])


def test_parametric_layer_closes_circle():
    figure = _figure(PlotSpec(layers=[default_layer("parametric")]))
    trace = figure["data"][0]
    assert trace["mode"] == "lines"
    assert trace["x"][0] == pytest.approx(1.0)
    assert trace["y"][0] == pytest.approx(0.0, abs=1e-6)


def test_polar_layer():
    figure = _figure(PlotSpec(layers=[default_layer("polar")]))
    trace = figure["data"][0]
    assert trace["mode"] == "lines"
    assert max(trace["x"]) == pytest.approx(2.0, abs=0.02)


def test_implicit_layer_contour():
    figure = _figure(PlotSpec(layers=[default_layer("implicit")]))
    trace = figure["data"][0]
    points = list(zip(trace["x"], trace["y"]))
    for x, y in points:
        if x is None:
            continue
        assert x**2 + y**2 == pytest.approx(1.0, abs=0.05)


def test_tan_keeps_full_data_but_starts_with_robust_range():
    spec = PlotSpec(
        layers=[LayerSpec(kind="explicit", expr="tan(x)", x_min=-10, x_max=10)]
    )
    figure = _figure(spec)
    y = figure["data"][0]["y"]
    finite = [value for value in y if value is not None]
    assert None in y
    assert max(abs(value) for value in finite) > 200
    limits = figure["layout"]["yaxis"]["range"]
    assert limits[1] - limits[0] < 100


def test_explicit_annotations_mark_points():
    spec = PlotSpec(
        layers=[
            LayerSpec(kind="explicit", expr="sin(x)", x_min=-10, x_max=10),
            LayerSpec(kind="explicit", expr="cos(x)", x_min=-10, x_max=10),
        ]
    )
    figure = _figure(spec)
    points = figure["data"][-1]
    assert points["mode"] == "markers"
    assert len(points["x"]) > 0
    labels = set(points["customdata"])
    assert "零点" in labels or "交点" in labels


def test_annotations_can_be_disabled():
    spec = PlotSpec(
        layers=[default_layer("explicit")],
        annotate=False,
    )
    figure = _figure(spec)
    assert len(figure["data"]) == 1


def test_data_layer():
    figure = _figure(PlotSpec(layers=[default_layer("data")]))
    trace = figure["data"][0]
    assert trace["mode"] == "lines+markers"
    assert trace["x"] == [0.0, 1.0, 2.0, 3.0, 4.0]
    assert "marker" in trace


def test_scatter3d_layer():
    layer = LayerSpec(
        kind="scatter3d",
        data_x=[0.0, 1.0, 2.0],
        data_y=[0.0, 1.0, 0.0],
        data_z=[1.0, 2.0, 3.0],
        marker_size=8,
    )
    figure = _figure(PlotSpec(dimension="3d", layers=[layer]))
    trace = figure["data"][0]
    assert trace["type"] == "scatter3d"
    assert trace["mode"] == "markers"
    assert trace["z"] == [1.0, 2.0, 3.0]
    assert trace["marker"]["size"] == 8.0


def test_contour3d_layer_at_height():
    layer = LayerSpec(
        kind="contour3d",
        expr="x^2 + y^2 - 1",
        z_level=2.0,
        x_min=-2,
        x_max=2,
        y_min=-2,
        y_max=2,
    )
    figure = _figure(PlotSpec(dimension="3d", layers=[layer]))
    trace = figure["data"][0]
    assert trace["type"] == "scatter3d"
    assert trace["mode"] == "lines"
    z_values = {value for value in trace["z"] if value is not None}
    assert z_values == {2.0}


def test_validate_3d_scatter_aliases():
    from mathmap.math_tools.plotting import validate_layer

    layer = validate_layer(
        {"kind": "scatter", "expr": "[0, 0, 0]", "label": "顶点"},
        0,
        "3d",
    )
    assert layer.kind == "scatter3d"
    assert layer.data_x == [0.0]
    assert layer.data_y == [0.0]
    assert layer.data_z == [0.0]

    many = validate_layer(
        {"kind": "points", "points": [[0, 0, 0], [1, 1, 1]]},
        0,
        "3d",
    )
    assert many.data_x == [0.0, 1.0]
    assert many.data_z == [0.0, 1.0]


def test_surface_layer_and_own_export_button():
    spec = PlotSpec(dimension="3d", layers=[default_layer("surface")])
    figure = _figure(spec)
    trace = figure["data"][0]
    assert trace["type"] == "surface"
    assert len(trace["z"]) == 80
    assert figure["layout"]["scene"]
    # Plotly 自带的下载按钮隐藏，导出统一走顶部 PNG/SVG 按钮。
    assert "toImage" in figure["config"]["modeBarButtonsToRemove"]


def test_hidden_and_invalid_layers_are_skipped():
    hidden = default_layer("explicit")
    hidden.visible = False
    broken = LayerSpec(kind="explicit", expr="sin(")
    figure, errors = build_figure(PlotSpec(layers=[hidden, broken]))
    assert figure["data"] == []
    assert len(errors) == 1
    assert "图层 2" in errors[0]


def test_empty_plot_has_hint():
    figure = _figure(PlotSpec(layers=[]))
    assert figure["data"] == []
    assert figure["layout"]["annotations"]


def test_figure_is_json_safe():
    spec = PlotSpec(
        layers=[
            default_layer("explicit"),
            default_layer("parametric"),
            default_layer("polar"),
            default_layer("implicit"),
            default_layer("data"),
        ]
    )
    figure = _figure(spec)
    text = json.dumps(figure, ensure_ascii=False, allow_nan=False)
    assert "NaN" not in text and "Infinity" not in text


@pytest.mark.parametrize(
    "value,expected",
    [
        ("#2563eb", True),
        ("#fff", True),
        ("#2563eb80", True),
        ("rgb(37, 99, 235)", True),
        ("steelblue", True),
        ("not-a-color", False),
        ("", False),
        ("rgb(1,2", False),
    ],
)
def test_color_validation(value, expected):
    assert is_color_like(value) is expected
