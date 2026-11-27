"""应用入口辅助：主题、图标、QApplication 启动。"""

from __future__ import annotations

import sys
from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPalette,
    QPixmap,
)
from PySide6.QtWidgets import QApplication

LIGHT = {
    "bg": "#f4f6fb",
    "panel": "#ffffff",
    "panel2": "#f8fafc",
    "text": "#1f2937",
    "muted": "#6b7280",
    "border": "#e5e7eb",
    "borderStrong": "#d1d5db",
    "accent": "#2563eb",
    "accentHover": "#1d4ed8",
    "accentSoft": "#dbeafe",
    "accentText": "#1e3a8a",
    "danger": "#dc2626",
    "dangerSoft": "#fef2f2",
    "dangerBorder": "#fecaca",
    "success": "#16a34a",
    "inputBg": "#ffffff",
    "hover": "#f3f4f6",
    "pressed": "#e5e7eb",
    "selection": "#2563eb",
    "selectionText": "#ffffff",
    "tooltipBg": "#1f2937",
    "tooltipText": "#f9fafb",
}

DARK = {
    "bg": "#0b1220",
    "panel": "#111c2e",
    "panel2": "#0f1829",
    "text": "#e5e7eb",
    "muted": "#94a3b8",
    "border": "#26344a",
    "borderStrong": "#334155",
    "accent": "#3b82f6",
    "accentHover": "#2563eb",
    "accentSoft": "#172554",
    "accentText": "#bfdbfe",
    "danger": "#f87171",
    "dangerSoft": "#2a1215",
    "dangerBorder": "#7f1d1d",
    "success": "#4ade80",
    "inputBg": "#0f1829",
    "hover": "#1e293b",
    "pressed": "#26344a",
    "selection": "#2563eb",
    "selectionText": "#ffffff",
    "tooltipBg": "#1e293b",
    "tooltipText": "#e5e7eb",
}

STYLESHEET = Template(
    """
QWidget {
    color: $text;
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog { background: $bg; }
QWidget#centralWidget { background: $bg; }
QWidget#chatPanel { background: $bg; }
QWidget#mainToolbar {
    background: $panel;
    border-bottom: 1px solid $border;
}
QLabel#appTitle { font-size: 19px; font-weight: 700; color: $accent; }
QLabel#appSubtitle { color: $muted; font-size: 11px; }
QLabel#mutedLabel { color: $muted; }
QLabel#panelTitle { font-weight: 600; }
QLabel#dialogTitle { font-size: 16px; font-weight: 700; }
QLabel#dialogHint { color: $muted; }
QLabel#warningLabel {
    color: $danger;
    background: $dangerSoft;
    border: 1px solid $dangerBorder;
    border-radius: 7px;
    padding: 8px 10px;
}
QLabel#dimensionBadge {
    background: $accentSoft;
    color: $accentText;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#testResult[ok="true"] { color: $success; }
QLabel#testResult[ok="false"] { color: $danger; }
QLabel#plotStatus, QLabel#editorStatus, QLabel#inputHint { color: $muted; font-size: 11px; }
QLabel#plotStatus[hasError="true"] { color: $danger; }
QLabel#emptyTitle { font-size: 20px; font-weight: 600; color: $text; }
QLabel#emptyHint { color: $muted; }

QPushButton {
    background: $panel;
    color: $text;
    border: 1px solid $borderStrong;
    border-radius: 7px;
    padding: 5px 12px;
    min-height: 18px;
}
QPushButton:hover { background: $hover; }
QPushButton:pressed { background: $pressed; }
QPushButton:disabled { color: $muted; background: $panel2; border-color: $border; }
QPushButton#primaryButton {
    background: $accent;
    color: #ffffff;
    border: 1px solid $accent;
    font-weight: 600;
}
QPushButton#primaryButton:hover { background: $accentHover; border-color: $accentHover; }
QPushButton#primaryButton:disabled { background: $borderStrong; border-color: $borderStrong; color: $muted; }
QPushButton#dangerButton { color: $danger; }
QPushButton#dangerButton:hover { background: $dangerSoft; border-color: $dangerBorder; }

QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 3px 6px;
}
QToolButton:hover { background: $hover; border-color: $border; }
QToolButton::menu-indicator { image: none; }
QToolButton#layerToolButton {
    background: $panel2;
    border: 1px solid $border;
    border-radius: 6px;
    font-size: 14px;
    font-weight: 600;
}
QToolButton#layerToolButton:hover { background: $hover; border-color: $borderStrong; }
QToolButton#newPlotButton {
    background: $accent;
    color: #ffffff;
    border: 0;
    border-radius: 6px;
    font-size: 15px;
    font-weight: 700;
    padding: 1px 8px;
}
QToolButton#newPlotButton:hover { background: $accentHover; }
QToolButton#tabCloseButton {
    border: 0;
    border-radius: 4px;
    color: $muted;
    font-size: 14px;
    padding: 0;
}
QToolButton#tabCloseButton:hover { background: $dangerSoft; color: $danger; }

QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: $inputBg;
    color: $text;
    border: 1px solid $borderStrong;
    border-radius: 7px;
    padding: 4px 8px;
    selection-background-color: $selection;
    selection-color: $selectionText;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid $accent; }
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled { color: $muted; background: $panel2; }
QPlainTextEdit#chatInput { padding: 8px 10px; font-size: 14px; }
QLineEdit#plotTitle {
    background: transparent;
    border: 1px solid transparent;
    font-size: 15px;
    font-weight: 600;
    padding: 3px 6px;
}
QLineEdit#plotTitle:hover { border-color: $border; }
QLineEdit#plotTitle:focus { background: $inputBg; border-color: $accent; }
QComboBox QAbstractItemView {
    background: $panel;
    color: $text;
    border: 1px solid $borderStrong;
    selection-background-color: $accentSoft;
    selection-color: $accentText;
    outline: 0;
    padding: 2px;
}
QComboBox QAbstractItemView::item { min-height: 24px; padding: 2px 6px; }

QTabWidget#plotTabs::pane {
    border: 1px solid $border;
    background: $panel;
    border-radius: 8px;
    top: -1px;
}
QTabWidget#plotTabs QTabBar::tab {
    background: $panel2;
    color: $muted;
    border: 1px solid $border;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 6px 8px 6px 12px;
    margin-right: 3px;
    min-width: 90px;
}
QTabWidget#plotTabs QTabBar::tab:selected {
    background: $panel;
    color: $accent;
    font-weight: 600;
}
QTabWidget#plotTabs QTabBar::tab:hover { color: $text; }

QListWidget#layerList {
    background: $panel;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 3px;
    outline: 0;
}
QListWidget#layerList::item { padding: 5px 6px; border-radius: 6px; color: $text; }
QListWidget#layerList::item:selected { background: $accentSoft; color: $accentText; }
QListWidget#layerList::item:hover { background: $hover; }

QWidget#layerPanel { background: $panel; border-right: 1px solid $border; }
QWidget#plotHeader { background: $panel; border-bottom: 1px solid $border; }
QWidget#plotFooter { background: $panel; border-top: 1px solid $border; }
QWidget#layerEditor { background: $panel; }
QScrollArea#layerEditorScroll { background: $panel; border: 0; }
QWidget#layerForm { background: $panel; }
QWidget#inputPanel { background: $panel; border-top: 1px solid $border; }
QWidget#plotEmpty { background: $bg; }

QSplitter::handle { background: $border; }
QSplitter::handle:hover { background: $accent; }

QToolBar#mplToolbar {
    background: #f8fafc;
    border: 0;
    border-bottom: 1px solid #e5e7eb;
    spacing: 2px;
    padding: 2px 4px;
}
QToolBar#mplToolbar QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px;
}
QToolBar#mplToolbar QToolButton:hover { background: #e2e8f0; border-color: #cbd5e1; }

QMenu {
    background: $panel;
    border: 1px solid $borderStrong;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item { padding: 6px 24px 6px 12px; border-radius: 5px; }
QMenu::item:selected { background: $accentSoft; color: $accentText; }
QMenu::separator { height: 1px; background: $border; margin: 4px 8px; }

QStatusBar { background: $panel; border-top: 1px solid $border; color: $muted; }
QStatusBar::item { border: 0; }

QToolTip {
    background: $tooltipBg;
    color: $tooltipText;
    border: 0;
    padding: 5px 8px;
}

QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $borderStrong; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: $borderStrong; min-width: 24px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background: $muted; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
"""
)


def _make_palette(colors: dict[str, str], dark: bool) -> QPalette:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(colors["bg"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(colors["text"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(colors["inputBg"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(colors["panel2"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(colors["text"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(colors["panel"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(colors["text"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(colors["accent"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(colors["tooltipBg"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(colors["tooltipText"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(colors["muted"]))
    palette.setColor(QPalette.ColorRole.Link, QColor(colors["accent"]))
    palette.setColor(QPalette.ColorRole.Mid, QColor(colors["border"]))
    palette.setColor(QPalette.ColorRole.Dark, QColor(colors["borderStrong"]))
    if dark:
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#64748b"))
        palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#64748b"))
    return palette


def apply_theme(app: QApplication, theme: str) -> str:
    theme = "dark" if theme == "dark" else "light"
    colors = DARK if theme == "dark" else LIGHT
    app.setStyle("Fusion")
    app.setPalette(_make_palette(colors, theme == "dark"))
    app.setStyleSheet(STYLESHEET.substitute(colors))
    return theme


def make_icon() -> QIcon:
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(8, 8, 112, 112), 26, 26)
    gradient = QLinearGradient(QPointF(8, 8), QPointF(120, 120))
    gradient.setColorAt(0.0, QColor("#2563eb"))
    gradient.setColorAt(1.0, QColor("#7c3aed"))
    painter.fillPath(path, gradient)
    painter.setPen(QColor("#ffffff"))
    font = QFont("Georgia", 64)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(QRectF(8, 8, 112, 112), Qt.AlignmentFlag.AlignCenter, "∑")
    painter.end()
    return QIcon(pixmap)


def run() -> int:
    from .widgets.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("MathMap")
    app.setOrganizationName("MathMap")
    app.setFont(QFont("Microsoft YaHei UI", 9))
    app.setWindowIcon(make_icon())
    window = MainWindow()
    window.show()
    return app.exec()
