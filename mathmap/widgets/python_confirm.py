"""Python 代码执行确认对话框。"""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
)


class PythonConfirmDialog(QDialog):
    def __init__(self, code: str, description: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("确认运行 Python 代码")
        self.setMinimumSize(560, 420)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        title = QLabel("Agent 请求执行 Python 代码")
        title.setObjectName("dialogTitle")
        root.addWidget(title)

        desc = QLabel(description.strip() or "这段代码用于完成当前计算任务。")
        desc.setWordWrap(True)
        desc.setObjectName("dialogHint")
        root.addWidget(desc)

        code_view = QPlainTextEdit()
        code_view.setPlainText(code)
        code_view.setReadOnly(True)
        code_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        font = QFont("Cascadia Code", 9)
        font.setStyleHint(QFont.StyleHint.Monospace)
        code_view.setFont(font)
        root.addWidget(code_view, 1)

        warning = QLabel(
            "⚠ 代码会在独立子进程中运行，最长 20 秒，使用临时工作目录；"
            "但仍可以访问本机文件与网络。请只运行你理解的代码。"
        )
        warning.setObjectName("warningLabel")
        warning.setWordWrap(True)
        root.addWidget(warning)

        self.allow_session = QCheckBox("本次会话不再询问，自动允许 Python 执行")
        root.addWidget(self.allow_session)

        buttons = QDialogButtonBox()
        run_button = buttons.addButton("运行", QDialogButtonBox.ButtonRole.AcceptRole)
        run_button.setObjectName("primaryButton")
        cancel_button = buttons.addButton("取消", QDialogButtonBox.ButtonRole.RejectRole)
        cancel_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def allow_session_checked(self) -> bool:
        return self.allow_session.isChecked()
