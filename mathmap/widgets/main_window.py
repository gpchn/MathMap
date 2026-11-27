"""主窗口：工具栏、对话区、绘图区、会话管理。"""

from __future__ import annotations

import base64
import threading
import traceback

from PySide6.QtCore import QByteArray, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..agent import AgentRunner, transcript_entries
from ..app import apply_theme, make_logo_pixmap
from ..config import DATA_DIR, AppConfig, Preferences
from ..sessions import (
    DEFAULT_TITLE,
    Session,
    create_session,
    delete_session,
    list_sessions,
    load_session,
    make_title,
    save_session,
)
from .chat_view import ChatView
from .plot_workspace import PlotWorkspace
from .python_confirm import PythonConfirmDialog
from .settings_dialog import SettingsDialog


class SendTextEdit(QPlainTextEdit):
    send_requested = Signal()

    def keyPressEvent(self, event):  # noqa: N802 - Qt 命名
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.send_requested.emit()
                event.accept()
                return
        super().keyPressEvent(event)


class MainWindow(QMainWindow):
    python_requested = Signal(str, str, object)

    def __init__(self):
        super().__init__()
        self.config = AppConfig.load()
        self.prefs = Preferences.load()
        self.session: Session | None = None
        self.runner: AgentRunner | None = None
        self._closing = False
        self._pending_python: list[dict] = []
        self._python_lock = threading.Lock()
        self._stream_round = ""
        self._stream_text = ""
        self._stream_created = False
        self._last_done_text = ""
        self._shortcuts: list[QShortcut] = []

        self.setWindowTitle("MathMap")
        self.setMinimumSize(1080, 700)
        self.resize(1440, 900)
        self._build_ui()
        self._connect_signals()

        self._stream_timer = QTimer(self)
        self._stream_timer.setSingleShot(True)
        self._stream_timer.setInterval(55)
        self._stream_timer.timeout.connect(self._flush_stream)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(700)
        self._save_timer.timeout.connect(self._persist_session_now)

        self._apply_theme()
        self._restore_window_state()
        self._load_initial_session()
        self._update_model_label()
        self._set_status("就绪")
        QTimer.singleShot(600, self._maybe_first_run)

    # -------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("centralWidget")
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        toolbar = QWidget()
        toolbar.setObjectName("mainToolbar")
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(14, 7, 14, 7)
        bar.setSpacing(8)

        logo = QLabel()
        logo.setPixmap(make_logo_pixmap(26))
        logo.setFixedSize(26, 26)
        bar.addWidget(logo)

        title = QLabel("MathMap")
        title.setObjectName("appTitle")
        bar.addWidget(title)
        bar.addSpacing(14)

        separator = QFrame()
        separator.setObjectName("vSep")
        separator.setFixedSize(1, 22)
        bar.addWidget(separator)
        bar.addSpacing(10)

        session_label = QLabel("会话")
        session_label.setObjectName("mutedLabel")
        bar.addWidget(session_label)

        session_group = QFrame()
        session_group.setObjectName("sessionGroup")
        group_layout = QHBoxLayout(session_group)
        group_layout.setContentsMargins(4, 2, 4, 2)
        group_layout.setSpacing(2)

        self.session_combo = QComboBox()
        self.session_combo.setObjectName("sessionCombo")
        self.session_combo.setMinimumWidth(190)
        self.session_combo.setMaximumWidth(320)
        self.session_combo.setToolTip("切换会话（切换后对话与图表一起切换）")
        group_layout.addWidget(self.session_combo)

        self.session_menu = QMenu(self)
        self.session_menu.addAction("新建会话", self._new_session)
        self.rename_session_action = self.session_menu.addAction(
            "重命名会话…", self._rename_session
        )
        self.delete_session_action = self.session_menu.addAction(
            "删除会话…", self._delete_session
        )
        self.session_menu_button = QToolButton()
        self.session_menu_button.setObjectName("sessionMenuButton")
        self.session_menu_button.setText("…")
        self.session_menu_button.setToolTip("会话操作：新建 / 重命名 / 删除")
        self.session_menu_button.setPopupMode(
            QToolButton.ToolButtonPopupMode.InstantPopup
        )
        self.session_menu_button.setMenu(self.session_menu)
        group_layout.addWidget(self.session_menu_button)
        bar.addWidget(session_group)

        bar.addStretch(1)

        self.settings_button = QPushButton("设置")
        self.settings_button.setObjectName("ghostButton")
        self.settings_button.setToolTip("API 配置（Ctrl+,）")
        bar.addWidget(self.settings_button)
        root.addWidget(toolbar)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setHandleWidth(10)

        chat_panel = QWidget()
        chat_panel.setObjectName("chatPanel")
        chat_panel.setMinimumWidth(380)
        chat_layout = QVBoxLayout(chat_panel)
        chat_layout.setContentsMargins(8, 8, 8, 8)
        chat_layout.setSpacing(0)

        self.chat = ChatView()
        chat_layout.addWidget(self.chat, 1)

        input_panel = QWidget()
        input_panel.setObjectName("inputPanel")
        input_layout = QVBoxLayout(input_panel)
        input_layout.setContentsMargins(8, 8, 8, 8)
        input_layout.setSpacing(8)

        self.input = SendTextEdit()
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText(
            "输入数学问题，例如：解方程 x^2 - 5*x + 6 = 0，并画出对应抛物线"
        )
        self.input.setToolTip("Enter 发送，Shift+Enter 换行")
        self.input.setFixedHeight(84)
        input_layout.addWidget(self.input)

        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(8)
        bottom_row.addStretch(1)
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("dangerButton")
        self.stop_button.setFixedWidth(82)
        self.stop_button.hide()
        self.send_button = QPushButton("发送")
        self.send_button.setObjectName("primaryButton")
        self.send_button.setFixedWidth(82)
        bottom_row.addWidget(self.stop_button)
        bottom_row.addWidget(self.send_button)
        input_layout.addLayout(bottom_row)
        chat_layout.addWidget(input_panel)

        self.splitter.addWidget(chat_panel)

        self.workspace = PlotWorkspace()
        self.splitter.addWidget(self.workspace)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([560, 880])

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(12, 10, 12, 10)
        content_layout.setSpacing(0)
        content_layout.addWidget(self.splitter)
        root.addWidget(content, 1)
        self.setCentralWidget(central)

        status = QStatusBar()
        self.setStatusBar(status)
        self.status_label = QLabel("就绪")
        self.status_label.setMinimumWidth(200)
        self.token_label = QLabel("")
        self.token_label.setObjectName("mutedLabel")
        self.model_label = QLabel("")
        self.model_label.setObjectName("mutedLabel")
        status.addWidget(self.status_label, 1)
        status.addPermanentWidget(self.token_label)
        status.addPermanentWidget(self.model_label)

        self._shortcuts.append(self._make_shortcut("Ctrl+N", self._new_session))
        self._shortcuts.append(self._make_shortcut("Ctrl+,", self._open_settings))
        self._shortcuts.append(self._make_shortcut("Esc", self._stop_agent))
        self._shortcuts.append(self._make_shortcut("Ctrl+Return", self._send))

    def _make_shortcut(self, key: str, slot) -> QShortcut:
        shortcut = QShortcut(QKeySequence(key), self)
        shortcut.activated.connect(slot)
        return shortcut

    def _connect_signals(self) -> None:
        self.input.send_requested.connect(self._send)
        self.send_button.clicked.connect(self._send)
        self.stop_button.clicked.connect(self._stop_agent)
        self.session_combo.activated.connect(self._on_session_activated)
        self.settings_button.clicked.connect(self._open_settings)
        self.workspace.changed.connect(self._schedule_save)
        self.workspace.current_changed.connect(self._on_current_plot_changed)
        self.workspace.figure_ready.connect(self._on_figure_ready)
        self.chat.example_clicked.connect(self._on_example)
        self.chat.plot_clicked.connect(self.workspace.show_plot)
        self.python_requested.connect(
            self._on_python_requested, Qt.ConnectionType.QueuedConnection
        )

    # ------------------------------------------------------------------ theme
    def _apply_theme(self) -> None:
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app)

    # --------------------------------------------------------------- sessions
    def _load_initial_session(self) -> None:
        sessions = list_sessions()
        session = None
        if self.prefs.last_session:
            session = load_session(self.prefs.last_session)
        if session is None and sessions:
            session = load_session(str(sessions[0].get("id")))
        if session is None:
            session = create_session()
        self._refresh_session_combo(session.id)
        self._set_session(session, initial=True)

    def _refresh_session_combo(self, select_id: str = "") -> None:
        self.session_combo.blockSignals(True)
        self.session_combo.clear()
        for meta in list_sessions():
            self.session_combo.addItem(str(meta.get("title") or DEFAULT_TITLE), meta.get("id"))
        index = self.session_combo.findData(select_id)
        if index >= 0:
            self.session_combo.setCurrentIndex(index)
        self.session_combo.blockSignals(False)

    def _set_session(self, session: Session, initial: bool = False) -> None:
        self.session = session
        self._render_transcript(session.messages)
        self.workspace.restore(session.plots, session.current_plot)
        self._refresh_session_combo(session.id)
        self.setWindowTitle(f"MathMap · {session.title}")
        self.token_label.setText("")
        if session.messages:
            turns = sum(1 for m in session.messages if m.get("role") == "user")
            self._set_status(f"已打开会话 · {turns} 轮对话")
        else:
            self._set_status("新会话 · 输入问题开始")
        if not initial:
            self.input.setFocus()

    def _persist_session_now(self) -> None:
        if self.session is None:
            return
        self.session.plots = self.workspace.specs()
        info = self.workspace.current_info()
        self.session.current_plot = str(info.get("id")) if info else ""
        try:
            save_session(self.session)
        except Exception as exc:  # noqa: BLE001
            self._set_status(f"保存会话失败：{exc}")
            return
        self.prefs.last_session = self.session.id
        try:
            self.prefs.save()
        except Exception:
            pass
        index = self.session_combo.findData(self.session.id)
        if index >= 0:
            self.session_combo.setItemText(index, self.session.title)
        self.setWindowTitle(f"MathMap · {self.session.title}")

    def _schedule_save(self) -> None:
        if self.session is not None and not self._closing:
            self._save_timer.start()

    def _on_current_plot_changed(self) -> None:
        self._schedule_save()

    def _on_session_activated(self, index: int) -> None:
        if self.runner is not None:
            if self.session is not None:
                self._refresh_session_combo(self.session.id)
            return
        session_id = str(self.session_combo.itemData(index) or "")
        if not session_id or (self.session is not None and session_id == self.session.id):
            return
        self._persist_session_now()
        loaded = load_session(session_id)
        if loaded is None:
            QMessageBox.warning(self, "会话", "这个会话文件已损坏或不存在。")
            if self.session is not None:
                self._refresh_session_combo(self.session.id)
            return
        self._set_session(loaded)

    def _new_session(self) -> None:
        if self.runner is not None:
            return
        self._persist_session_now()
        session = create_session()
        self._set_session(session)
        self.input.setFocus()

    def _rename_session(self) -> None:
        if self.session is None or self.runner is not None:
            return
        title, ok = QInputDialog.getText(
            self, "重命名会话", "会话标题：", text=self.session.title
        )
        title = title.strip()
        if not ok or not title:
            return
        self.session.title = title[:60]
        self._persist_session_now()
        self._set_status("已重命名会话")

    def _delete_session(self) -> None:
        if self.session is None or self.runner is not None:
            return
        answer = QMessageBox.question(
            self,
            "删除会话",
            f"确定删除会话「{self.session.title}」吗？此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        for plot in self.session.plots:
            plot_id = str(plot.get("id") or "")
            if plot_id:
                try:
                    (DATA_DIR / "thumbnails" / f"{plot_id}.png").unlink(
                        missing_ok=True
                    )
                except OSError:
                    pass
        deleted_id = self.session.id
        delete_session(deleted_id)
        self.session = None
        remaining = list_sessions()
        session = load_session(str(remaining[0]["id"])) if remaining else None
        if session is None:
            session = create_session()
        self._set_session(session)
        self._set_status("会话已删除")

    # ------------------------------------------------------------------ agent
    def _send(self) -> None:
        if self.runner is not None or self.session is None:
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        if not self.config.api_key:
            QMessageBox.information(
                self,
                "需要配置",
                "请先在「设置」中填写 BigModel API Key。",
            )
            self._open_settings()
            return

        self.input.clear()
        self.chat.add_user(text)
        self.chat.show_thinking()
        self.session.messages.append({"role": "user", "content": text})
        if self.session.title == DEFAULT_TITLE or not self.session.title.strip():
            self.session.title = make_title(text)
        self._persist_session_now()
        self._start_agent()

    def _start_agent(self) -> None:
        if self.session is None:
            return
        context = {
            "plots": self.workspace.plots_info(),
            "current": self.workspace.current_info(),
        }
        runner = AgentRunner(
            config=self.config,
            messages=list(self.session.messages),
            ui_context=context,
            confirm_python=self._confirm_python,
        )
        runner.response_started.connect(self._on_response_started)
        runner.content_delta.connect(self._on_content_delta)
        runner.response_finished.connect(self._on_response_finished)
        runner.tool_started.connect(self._on_tool_started)
        runner.tool_finished.connect(self._on_tool_finished)
        runner.plot_ready.connect(self._on_plot_ready)
        runner.completed.connect(self._on_completed)
        runner.cancelled.connect(self._on_cancelled)
        runner.failed.connect(self._on_failed)
        runner.status.connect(self._on_agent_status)
        runner.usage.connect(self._on_usage)
        self.runner = runner
        self._stream_round = ""
        self._stream_text = ""
        self._stream_created = False
        self._last_done_text = ""
        self._set_running(True)
        self._set_status("正在思考…")
        runner.start()

    def _set_running(self, running: bool) -> None:
        self.send_button.setEnabled(not running)
        self.stop_button.setVisible(running)
        self.stop_button.setEnabled(running)
        self.session_combo.setEnabled(not running)
        self.session_menu_button.setEnabled(not running)
        self.settings_button.setEnabled(not running)
        self.workspace.setEnabled(True)
        if running:
            self._set_status("正在思考…")
        else:
            self.input.setFocus()

    def _stop_agent(self) -> None:
        if self.runner is None:
            return
        self.runner.cancel()
        self.stop_button.setEnabled(False)
        self._set_status("正在停止…")

    def _on_agent_status(self, text: str) -> None:
        self._set_status(text)

    def _on_usage(self, usage: dict) -> None:
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        if isinstance(prompt, int) and isinstance(completion, int):
            self.token_label.setText(f"Token ↑{prompt:,} ↓{completion:,}")
        elif usage.get("total_tokens"):
            self.token_label.setText(f"Token {int(usage['total_tokens']):,}")

    # -------------------------------------------------------------- streaming
    def _on_response_started(self, round_id: str) -> None:
        self._stream_round = round_id
        self._stream_text = ""
        self._stream_created = False

    def _on_content_delta(self, delta: str) -> None:
        self.chat.hide_thinking()
        self._stream_text += delta
        if not self._stream_created:
            self.chat.add_assistant(self._stream_round, self._stream_text)
            self._stream_created = True
        if not self._stream_timer.isActive():
            self._stream_timer.start()

    def _flush_stream(self) -> None:
        if self._stream_created and self._stream_round:
            self.chat.update_assistant(
                self._stream_round, self._stream_text, streaming=True
            )

    def _on_response_finished(self, round_id: str, content: str) -> None:
        self._stream_timer.stop()
        final_text = content if content.strip() else self._stream_text
        if self._stream_created:
            self.chat.finish_assistant(round_id, final_text)
        elif final_text.strip():
            self.chat.add_assistant(round_id, final_text)
            self.chat.finish_assistant(round_id, final_text)
        self._last_done_text = final_text
        self._stream_round = ""
        self._stream_text = ""
        self._stream_created = False

    def _on_tool_started(self, call_id: str, name: str, args: str) -> None:
        self.chat.hide_thinking()
        if name not in {"plot", "plot3d"}:
            self.chat.add_tool(call_id, name, args)

    def _on_tool_finished(self, call_id: str, name: str, ok: bool, summary: str) -> None:
        if name in {"plot", "plot3d"}:
            if not ok:
                self.chat.add_error(summary or "绘图失败")
            return
        self.chat.update_tool(call_id, ok, summary)

    def _on_plot_ready(self, payload: dict) -> None:
        tab = self.workspace.open_plot(payload)
        if tab is not None:
            spec = tab.spec
            self.chat.add_figure(
                spec.id,
                spec.title,
                spec.dimension,
                self._thumbnail_url(spec.id),
            )
            self._set_status(f"绘图已更新：{spec.title}")
            self._schedule_save()

    def _thumbnail_url(self, plot_id: str) -> str:
        path = DATA_DIR / "thumbnails" / f"{plot_id}.png"
        try:
            data = path.read_bytes()
        except OSError:
            return ""
        return "data:image/png;base64," + base64.b64encode(data).decode("ascii")

    def _render_transcript(self, messages: list) -> None:
        entries = transcript_entries(messages)
        for entry in entries:
            if entry.get("type") == "figure":
                entry["thumb"] = self._thumbnail_url(str(entry.get("plot_id") or ""))
        self.chat.render_transcript(entries)

    def _on_figure_ready(self, plot_id: str, data_url: str) -> None:
        if plot_id and data_url:
            self.chat.update_figure(plot_id, data_url)

    def _on_completed(self, messages: list, text: str) -> None:
        if self.session is not None:
            self.session.messages = list(messages)
        notice = (text or "").strip()
        if notice and notice != self._last_done_text.strip():
            message_id = f"notice-{len(messages)}"
            self.chat.add_assistant(message_id, notice)
            self.chat.finish_assistant(message_id, notice)
        self._finalize_run()
        self._set_status("回答完成")
        self._persist_session_now()

    def _on_cancelled(self, messages: list, text: str) -> None:
        if self.session is not None:
            self.session.messages = list(messages)
        self._finalize_run()
        self._set_status("已停止")
        self._persist_session_now()

    def _on_failed(self, message: str, messages: list) -> None:
        if self.session is not None:
            self.session.messages = list(messages)
        self._finalize_run()
        self.chat.add_error(message)
        self._set_status(f"调用失败：{message[:160]}")
        self._persist_session_now()

    def _finalize_run(self) -> None:
        self.chat.hide_thinking()
        self._stream_timer.stop()
        self._stream_round = ""
        self._stream_text = ""
        self._stream_created = False
        runner = self.runner
        self.runner = None
        if runner is not None:
            runner.deleteLater()
        self._set_running(False)

    # ----------------------------------------------------------- python 确认
    def _confirm_python(self, code: str, description: str) -> bool:
        if self._closing:
            return False
        if self.session is not None and self.session.python_allowed:
            return True
        request = {"event": threading.Event(), "allowed": False, "allow_session": False}
        with self._python_lock:
            self._pending_python.append(request)
        self.python_requested.emit(code, description, request)
        request["event"].wait()
        if request.get("allow_session") and self.session is not None:
            self.session.python_allowed = True
        return bool(request.get("allowed"))

    def _on_python_requested(self, code: str, description: str, request: dict) -> None:
        try:
            if self._closing:
                request["allowed"] = False
                return
            dialog = PythonConfirmDialog(code, description, self)
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            request["allowed"] = accepted
            request["allow_session"] = accepted and dialog.allow_session_checked()
        finally:
            with self._python_lock:
                if request in self._pending_python:
                    self._pending_python.remove(request)
            request["event"].set()

    def _deny_pending_python(self) -> None:
        with self._python_lock:
            pending = list(self._pending_python)
            self._pending_python.clear()
        for request in pending:
            request["allowed"] = False
            request["allow_session"] = False
            request["event"].set()

    # ------------------------------------------------------------------ misc
    def _on_example(self, text: str) -> None:
        if self.runner is not None:
            return
        self.input.setPlainText(text)
        self.input.setFocus()

    def _open_settings(self) -> None:
        if self.runner is not None:
            return
        dialog = SettingsDialog(self.config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved_config:
            self.config = dialog.saved_config
            self._update_model_label()
            self._set_status("设置已保存")
        elif not self.config.api_key:
            self._set_status("尚未配置 API Key")

    def _maybe_first_run(self) -> None:
        if not self.config.api_key and not self._closing:
            self._set_status("尚未配置 API Key，请先打开设置")
            self._open_settings()

    def _update_model_label(self) -> None:
        self.model_label.setText(self.config.model)
        self.model_label.setToolTip(f"{self.config.base_url}\n{self.config.masked_key}")

    def _set_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _restore_window_state(self) -> None:
        if self.prefs.geometry:
            try:
                data = QByteArray.fromBase64(self.prefs.geometry.encode("ascii"))
                if not data.isEmpty():
                    self.restoreGeometry(data)
            except Exception:
                pass
        if len(self.prefs.splitter) >= 2:
            try:
                self.splitter.setSizes(self.prefs.splitter)
            except Exception:
                pass

    # ------------------------------------------------------------------ close
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self._closing = True
        self._deny_pending_python()
        if self.runner is not None:
            try:
                self.runner.cancel()
                thread = getattr(self.runner, "_thread", None)
                if thread is not None:
                    thread.join(2.0)
            except Exception:
                traceback.print_exc()
        self._save_timer.stop()
        try:
            self._persist_session_now()
        except Exception:
            traceback.print_exc()
        try:
            self.prefs.geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
            self.prefs.splitter = self.splitter.sizes()
            if self.session is not None:
                self.prefs.last_session = self.session.id
            self.prefs.save()
        except Exception:
            traceback.print_exc()
        event.accept()
        super().closeEvent(event)
