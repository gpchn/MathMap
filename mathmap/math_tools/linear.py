"""线性代数工具。"""

from __future__ import annotations

import json
from typing import Any

import sympy as sp

from .base import ToolError, ToolOutcome, error_outcome, ok_outcome
from .common import parse_math, safe_complex, to_latex, to_text


def _parse_scalar(value: Any) -> sp.Expr:
    if isinstance(value, bool):
        raise ToolError("矩阵元素不能是布尔值")
    if isinstance(value, (int, float)):
        return sp.sympify(value)
    if isinstance(value, str):
        return parse_math(value)
    raise ToolError(f"无法识别的矩阵元素：{value!r}")


def _parse_matrix(value: Any, name: str, vector_as_column: bool = False) -> sp.Matrix:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise ToolError(f"{name} 需要二维数组，例如 [[1,2],[3,4]]") from exc
    if not isinstance(value, list) or not value:
        raise ToolError(f"{name} 不能为空，需要二维数组")
    if not isinstance(value[0], (list, tuple)):
        if vector_as_column:
            rows = [[item] for item in value]
        else:
            rows = [value]
    else:
        rows = value
    width = None
    parsed_rows: list[list[sp.Expr]] = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or not row:
            raise ToolError(f"{name} 的每一行都必须是非空数组")
        if width is None:
            width = len(row)
        elif len(row) != width:
            raise ToolError(f"{name} 的每一行长度必须相同")
        parsed_rows.append([_parse_scalar(item) for item in row])
    try:
        return sp.Matrix(parsed_rows)
    except Exception as exc:  # noqa: BLE001
        raise ToolError(f"{name} 不是合法矩阵：{exc}") from exc


def _matrix_payload(matrix: sp.Matrix, label: str = "result") -> dict:
    return {
        f"{label}": to_text(matrix),
        f"{label}_latex": sp.latex(matrix),
        f"{label}_shape": [matrix.rows, matrix.cols],
    }


def _format_solution_set(solution: sp.Set, variables: list[sp.Symbol]) -> dict:
    if solution is sp.EmptySet:
        return {"text": "无解", "latex": r"\varnothing", "values": []}
    if isinstance(solution, sp.FiniteSet):
        entries = []
        for item in solution:
            if isinstance(item, (tuple, list)):
                mapping = {str(var): to_text(val) for var, val in zip(variables, item)}
                mapping["latex"] = sp.latex(
                    sp.Tuple(*item) if len(item) > 1 else item[0]
                )
                entries.append(mapping)
            else:
                entries.append({"value": to_text(item), "latex": to_latex(item)})
        if len(entries) == 1 and "value" in entries[0]:
            return {
                "text": entries[0]["value"],
                "latex": entries[0]["latex"],
                "values": entries,
            }
        return {
            "text": to_text(solution),
            "latex": to_latex(solution),
            "values": entries,
        }
    return {"text": to_text(solution), "latex": to_latex(solution), "values": []}


def tool_matrix(args: dict, ctx: Any = None) -> ToolOutcome:
    try:
        operation = str(args.get("operation") or "").strip()
        allowed = {
            "det",
            "inverse",
            "rank",
            "eigenvalues",
            "eigenvectors",
            "solve",
            "multiply",
            "transpose",
            "rref",
        }
        if operation not in allowed:
            raise ToolError(f"operation 只能是 {', '.join(sorted(allowed))}")
        matrix = _parse_matrix(args.get("matrix"), "matrix")
        data: dict[str, Any] = {
            "type": "matrix",
            "operation": operation,
            **_matrix_payload(matrix, "matrix"),
        }

        if operation == "det":
            if not matrix.is_square:
                raise ToolError("行列式要求方阵")
            result = sp.simplify(matrix.det())
            data.update({"result": to_text(result), "result_latex": to_latex(result)})
            numeric = safe_complex(result)
            if numeric is not None:
                data["numeric"] = numeric
            return ok_outcome(f"行列式为 ${to_latex(result)}$", data)

        if operation == "inverse":
            if not matrix.is_square:
                raise ToolError("逆矩阵要求方阵")
            if matrix.det() == 0:
                raise ToolError("矩阵不可逆（行列式为 0）")
            result = matrix.inv()
            data.update(_matrix_payload(result, "result"))
            return ok_outcome("已求出逆矩阵", data)

        if operation == "rank":
            result = int(matrix.rank())
            data["result"] = result
            data["result_latex"] = str(result)
            return ok_outcome(f"矩阵的秩为 {result}", data)

        if operation == "transpose":
            result = matrix.T
            data.update(_matrix_payload(result, "result"))
            return ok_outcome("已求出转置矩阵", data)

        if operation == "rref":
            result, pivots = matrix.rref()
            data.update(_matrix_payload(result, "result"))
            data["pivots"] = [int(p) + 1 for p in pivots]
            return ok_outcome("已化为行最简形", data)

        if operation == "eigenvalues":
            if not matrix.is_square:
                raise ToolError("特征值要求方阵")
            eigen = matrix.eigenvals()
            items = []
            for value, multiplicity in sorted(
                eigen.items(), key=lambda item: sp.default_sort_key(item[0])
            ):
                formatted = {
                    "value": to_text(value),
                    "latex": to_latex(value),
                    "multiplicity": int(multiplicity),
                }
                numeric = safe_complex(value)
                if numeric is not None:
                    formatted["numeric"] = numeric
                items.append(formatted)
            data["eigenvalues"] = items
            summary = "特征值：" + "，".join(
                f"${item['latex']}$（重数 {item['multiplicity']}）" for item in items
            )
            return ok_outcome(summary, data)

        if operation == "eigenvectors":
            if not matrix.is_square:
                raise ToolError("特征向量要求方阵")
            items = []
            for value, multiplicity, vectors in matrix.eigenvects():
                items.append(
                    {
                        "eigenvalue": to_text(value),
                        "eigenvalue_latex": to_latex(value),
                        "multiplicity": int(multiplicity),
                        "vectors": [
                            {"vector": to_text(vec), "latex": sp.latex(vec)}
                            for vec in vectors
                        ],
                    }
                )
            data["eigenvectors"] = items
            summary = f"共有 {len(items)} 个特征值，已求出对应的特征向量"
            return ok_outcome(summary, data)

        if operation == "solve":
            b = _parse_matrix(args.get("matrix_b"), "matrix_b", vector_as_column=True)
            if b.cols != 1:
                raise ToolError("solve 的 matrix_b 需要是列向量")
            if b.rows != matrix.rows:
                raise ToolError("matrix_b 的行数必须与 matrix 相同")
            solution = None
            if matrix.is_square and matrix.det() != 0:
                try:
                    solution = matrix.solve(b)
                except Exception:  # noqa: BLE001
                    solution = None
            if solution is None:
                try:
                    sets = sp.linsolve((matrix, b))
                except Exception as exc:  # noqa: BLE001
                    raise ToolError(f"求解失败：{exc}") from exc
                described = _format_solution_set(sets, [sp.Symbol(f"x{i+1}") for i in range(matrix.cols)])
                data["solution_set"] = described
                data["solution"] = described["text"]
                data["solution_latex"] = described["latex"]
                data["consistent"] = sets is not sp.EmptySet
                if sets is sp.EmptySet:
                    return ok_outcome("线性方程组无解", data)
                return ok_outcome(f"解集为 ${described['latex']}$", data)
            data["solution"] = to_text(solution)
            data["solution_latex"] = sp.latex(solution)
            data["consistent"] = True
            return ok_outcome(f"解为 ${data['solution_latex']}$", data)

        # multiply
        b = _parse_matrix(args.get("matrix_b"), "matrix_b")
        if matrix.cols != b.rows:
            raise ToolError(
                f"矩阵维度不匹配：{matrix.rows}×{matrix.cols} 不能乘 {b.rows}×{b.cols}"
            )
        result = matrix * b
        data.update(_matrix_payload(result, "result"))
        return ok_outcome("已求出矩阵乘积", data)
    except ToolError as exc:
        return error_outcome(str(exc))
    except Exception as exc:  # noqa: BLE001
        return error_outcome(f"矩阵运算失败：{exc}")
