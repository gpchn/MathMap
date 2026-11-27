"""MathMap 启动入口。"""

from __future__ import annotations

import sys

from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from mathmap.app import run  # noqa: E402


if __name__ == "__main__":
    sys.exit(run())
