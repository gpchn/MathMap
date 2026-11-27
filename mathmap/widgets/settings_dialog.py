"""设置对话框：编辑 .env 配置并测试连接。"""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import DEFAULT_BASE_URL, DEFAULT_MODEL, AppConfig
from ..llm import BigModelClient

MODEL_CHOICES = [
    "GLM-4-Flash-250414",
    "GLM-4-Flash",
    "GLM-4-Air-250414",
]


class _TestBridge(QObject):
    done = Signal(bool, str, float)


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumWidth(520)
        self.saved_config: AppConfig | None = None
        self._thread: threading.Thread | None = None
        self._bridge = _TestBridge(self)
        self._bridge.done.connect(self._on_test_done)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        title = QLabel("模型与 API")
        title.setObjectName("dialogTitle")
        subtitle = QLabel(
            "使用智谱 BigModel 的 OpenAI 兼容接口。请选择支持 function calling 的模型，"
            "推荐 GLM-4-Flash-250414。"
        )
        subtitle.setObjectName("dialogHint")
        subtitle.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(subtitle)

        form = QFormLayout()
        form.setSpacing(9)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)

        self.base_edit = QLineEdit(config.base_url or DEFAULT_BASE_URL)
        self.base_edit.setPlaceholderText("https://open.bigmodel.cn/api/paas/v4/")

        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(6)
        self.key_edit = QLineEdit(config.api_key)
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("填写 BIGMODEL_API_KEY")
        self.show_key = QCheckBox("显示")
        self.show_key.toggled.connect(
            lambda checked: self.key_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        key_layout.addWidget(self.key_edit, 1)
        key_layout.addWidget(self.show_key)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        for model in MODEL_CHOICES:
            self.model_combo.addItem(model)
        self.model_combo.setCurrentText(config.model or DEFAULT_MODEL)

        form.addRow("Base URL", self.base_edit)
        form.addRow("API Key", key_row)
        form.addRow("模型", self.model_combo)
        root.addLayout(form)

        test_row = QHBoxLayout()
        self.test_button = QPushButton("测试连接")
        self.test_button.clicked.connect(self._test_connection)
        self.test_label = QLabel("")
        self.test_label.setObjectName("testResult")
        self.test_label.setWordWrap(True)
        test_row.addWidget(self.test_button)
        test_row.addWidget(self.test_label, 1)
        root.addLayout(test_row)

        note = QLabel(
            "保存后会写回项目根目录的 .env 文件。API Key 只保存在本机，不会上传到其他地方。"
        )
        note.setObjectName("dialogHint")
        note.setWordWrap(True)
        root.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primaryButton")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _collect(self) -> AppConfig:
        return AppConfig(
            base_url=self.base_edit.text().strip() or DEFAULT_BASE_URL,
            api_key=self.key_edit.text().strip(),
            model=self.model_combo.currentText().strip() or DEFAULT_MODEL,
        )

    def _save(self) -> None:
        config = self._collect()
        if not config.base_url.startswith(("http://", "https://")):
            QMessageBox.warning(self, "设置", "Base URL 必须以 http:// 或 https:// 开头。")
            return
        if not config.api_key:
            QMessageBox.warning(self, "设置", "请填写 API Key。")
            return
        try:
            config.save()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "设置", f"保存 .env 失败：{exc}")
            return
        self.saved_config = config
        self.accept()

    def _test_connection(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        config = self._collect()
        if not config.api_key:
            self._set_test_result(False, "请先填写 API Key。")
            return
        self.test_button.setEnabled(False)
        self.test_button.setText("测试中…")
        self._set_test_result(None, "正在连接模型…")

        def worker() -> None:
            client = BigModelClient(config)
            ok, message, elapsed = client.test_connection()
            self._bridge.done.emit(ok, message, elapsed)

        self._thread = threading.Thread(target=worker, name="MathMapTest", daemon=True)
        self._thread.start()

    def _on_test_done(self, ok: bool, message: str, elapsed: float) -> None:
        self.test_button.setEnabled(True)
        self.test_button.setText("测试连接")
        if ok:
            self._set_test_result(True, f"✓ 连接成功（{elapsed:.1f}s）：{message}")
        else:
            self._set_test_result(False, f"✗ {message}")

    def _set_test_result(self, ok: bool | None, text: str) -> None:
        self.test_label.setText(text)
        value = "true" if ok is True else "false" if ok is False else ""
        self.test_label.setProperty("ok", value)
        style = self.test_label.style()
        style.unpolish(self.test_label)
        style.polish(self.test_label)
