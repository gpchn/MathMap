"""在独立进程中执行用户代码的引导脚本。

该脚本不导入 mathmap，只依赖标准库，便于用 `python -I` 隔离运行。
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import traceback


def main() -> None:
    real_stdout = sys.stdout
    if len(sys.argv) < 2:
        real_stdout.write("__MATHRESULT__" + json.dumps({"status": "error", "stderr": "缺少代码文件"}))
        return
    code_path = sys.argv[1]
    try:
        with open(code_path, "r", encoding="utf-8") as fh:
            code = fh.read()
    except OSError as exc:
        real_stdout.write(
            "__MATHRESULT__"
            + json.dumps({"status": "error", "stderr": f"无法读取代码：{exc}"}, ensure_ascii=False)
        )
        return

    namespace = {"__name__": "__main__"}
    stdout_buffer = io.StringIO()
    stderr_buffer = io.StringIO()
    status = "ok"
    try:
        with contextlib.redirect_stdout(stdout_buffer), contextlib.redirect_stderr(stderr_buffer):
            exec(compile(code, "<mathmap>", "exec"), namespace)
    except SystemExit:
        status = "exit"
    except BaseException:  # noqa: BLE001 - 需要把完整 traceback 返回给模型
        status = "error"
        stderr_buffer.write(traceback.format_exc())

    result = namespace.get("result", None)
    try:
        result_repr = repr(result) if result is not None else None
    except Exception as exc:  # noqa: BLE001
        result_repr = f"<无法显示结果：{exc}>"
    payload = {
        "status": status,
        "stdout": stdout_buffer.getvalue()[-20000:],
        "stderr": stderr_buffer.getvalue()[-8000:],
        "result": result_repr[:8000] if isinstance(result_repr, str) else None,
    }
    try:
        real_stdout.write("__MATHRESULT__" + json.dumps(payload, ensure_ascii=False))
        real_stdout.flush()
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    main()
