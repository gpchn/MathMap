"""受限 Python 执行工具：独立子进程 + 超时 + 临时目录。"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .config import TMP_DIR, ensure_dirs

MARKER = "__MATHRESULT__"
DEFAULT_TIMEOUT = 20.0


@dataclass
class SandboxResult:
    ok: bool
    stdout: str = ""
    stderr: str = ""
    result: str | None = None
    error: str | None = None
    duration: float = 0.0
    timed_out: bool = False
    cancelled: bool = False


def _kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                timeout=5,
            )
        else:
            proc.kill()
    except Exception:  # noqa: BLE001
        try:
            proc.kill()
        except Exception:  # noqa: BLE001
            pass


def run_python(
    code: str,
    timeout: float = DEFAULT_TIMEOUT,
    cancel_event: threading.Event | None = None,
) -> SandboxResult:
    if not isinstance(code, str) or not code.strip():
        return SandboxResult(ok=False, error="代码为空")
    if len(code) > 20000:
        return SandboxResult(ok=False, error="代码过长（最多 20000 字符）")

    ensure_dirs()
    temp_dir = Path(tempfile.mkdtemp(prefix="mathmap_py_", dir=str(TMP_DIR)))
    code_path = temp_dir / "agent_code.py"
    code_path.write_text(code, encoding="utf-8")
    runner_path = Path(__file__).with_name("sandbox_runner.py")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    env["MPLBACKEND"] = "Agg"
    start = time.monotonic()
    proc: subprocess.Popen | None = None
    timed_out = False
    cancelled = False
    try:
        proc = subprocess.Popen(
            [sys.executable, "-I", str(runner_path), str(code_path)],
            cwd=str(temp_dir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        stdout = ""
        stderr = ""
        while True:
            try:
                stdout, stderr = proc.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    _kill_tree(proc)
                    try:
                        stdout, stderr = proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        stdout, stderr = "", ""
                    break
                if time.monotonic() - start > timeout:
                    timed_out = True
                    _kill_tree(proc)
                    try:
                        stdout, stderr = proc.communicate(timeout=5)
                    except subprocess.TimeoutExpired:
                        stdout, stderr = "", ""
                    break
        duration = time.monotonic() - start
        if cancelled:
            return SandboxResult(
                ok=False,
                stdout=(stdout or "")[-20000:],
                stderr=(stderr or "")[-8000:],
                error="用户已停止执行",
                duration=duration,
                cancelled=True,
            )
        if timed_out:
            return SandboxResult(
                ok=False,
                stdout=(stdout or "")[-20000:],
                stderr=(stderr or "")[-8000:],
                error=f"执行超时（{timeout:g} 秒）",
                duration=duration,
                timed_out=True,
            )
        if MARKER in (stdout or ""):
            prefix, payload_text = (stdout or "").rsplit(MARKER, 1)
            try:
                payload = json.loads(payload_text)
            except json.JSONDecodeError as exc:
                return SandboxResult(
                    ok=False,
                    stdout=prefix[-20000:],
                    stderr=(stderr or "")[-8000:],
                    error=f"无法解析执行结果：{exc}",
                    duration=duration,
                )
            user_stdout = str(payload.get("stdout") or "")
            if prefix:
                user_stdout = prefix + user_stdout
            status = str(payload.get("status") or "ok")
            ok = status in {"ok", "exit"}
            error = None
            if status == "error":
                error = "代码执行出错，请查看 stderr"
            return SandboxResult(
                ok=ok,
                stdout=user_stdout[-20000:],
                stderr=str(payload.get("stderr") or stderr or "")[-8000:],
                result=payload.get("result"),
                error=error,
                duration=duration,
            )
        return SandboxResult(
            ok=False,
            stdout=(stdout or "")[-20000:],
            stderr=(stderr or "")[-8000:],
            error=(
                f"子进程异常退出（returncode={proc.returncode}）"
                if proc.returncode not in (0, None)
                else "子进程没有返回结果"
            ),
            duration=duration,
        )
    except Exception as exc:  # noqa: BLE001
        if proc is not None:
            _kill_tree(proc)
        return SandboxResult(
            ok=False,
            error=f"启动 Python 子进程失败：{exc}",
            duration=time.monotonic() - start,
        )
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
