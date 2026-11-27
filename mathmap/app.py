"""应用入口辅助：主题、图标、QApplication 启动。"""

from __future__ import annotations

import sys
from pathlib import Path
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

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
LOGO_PATH = ASSETS_DIR / "logo.png"

LIGHT = {
    "bg": "#faf5ff",
    "panel": "#ffffff",
    "panel2": "#f7f3ff",
    "text": "#1e1b4b",
    "muted": "#5b5876",
    "border": "#e7e0fb",
    "borderStrong": "#cbbff7",
    "accent": "#7c3aed",
    "accentHover": "#6d28d9",
    "accentSoft": "#ede9fe",
    "accentText": "#5b21b6",
    "cyan": "#0891b2",
    "cyanSoft": "#cffafe",
    "danger": "#dc2626",
    "dangerSoft": "#fef2f2",
    "dangerBorder": "#fecaca",
    "success": "#0f766e",
    "inputBg": "#ffffff",
    "hover": "#f7f3ff",
    "pressed": "#ede9fe",
    "selection": "#7c3aed",
    "selectionText": "#ffffff",
    "tooltipBg": "#1e1b4b",
    "tooltipText": "#f8fafc",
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
QWidget#mainToolbar {
    background: $panel;
    border-bottom: 1px solid $border;
}
QWidget#chatPanel {
    background: $panel;
    border: 1px solid $border;
    border-radius: 12px;
}
QWidget#plotCard {
    background: $panel;
    border: 1px solid $border;
    border-radius: 12px;
}
QFrame#sessionGroup {
    background: $panel2;
    border: 1px solid $border;
    border-radius: 9px;
}
QComboBox#sessionCombo {
    background: transparent;
    border: 0;
    border-radius: 6px;
    padding: 4px 6px;
}
QComboBox#sessionCombo:hover { background: $hover; }
QLabel#appTitle { font-size: 19px; font-weight: 700; color: $text; letter-spacing: .2px; }
QLabel#mutedLabel { color: $muted; font-size: 12px; }
QLabel#panelTitle { font-weight: 600; }
QFrame#vSep { background: $border; min-width: 1px; max-width: 1px; }
QLabel#countBadge {
    background: $panel2;
    border: 1px solid $border;
    border-radius: 9px;
    color: $muted;
    font-size: 11px;
    min-width: 18px;
    padding: 0 4px;
}
QFrame#emptyCard {
    background: $panel;
    border: 1px solid $border;
    border-radius: 16px;
}
QWidget#viewOptions {
    background: $panel2;
    border: 1px solid $border;
    border-radius: 8px;
}
QWidget#viewOptions QCheckBox { spacing: 6px; color: $muted; font-size: 12px; }
QWidget#viewOptions QCheckBox:checked { color: $text; font-weight: 600; }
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
QLabel#plotStatus { color: $muted; font-size: 11px; }
QLabel#plotStatus[hasError="true"] { color: $danger; }
QLabel#emptyTitle { font-size: 20px; font-weight: 600; color: $text; }
QLabel#emptyHint { color: $muted; }

QPushButton {
    background: $panel;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 5px 12px;
    min-height: 18px;
    font-weight: 500;
}
QPushButton:hover { background: $hover; border-color: $borderStrong; }
QPushButton:pressed { background: $pressed; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled { color: $muted; background: $panel2; border-color: $border; }
QPushButton#ghostButton {
    background: transparent;
    border: 1px solid transparent;
    color: $muted;
    padding: 4px 9px;
    font-weight: 500;
}
QPushButton#ghostButton:hover { background: $hover; color: $text; border-color: $border; }
QPushButton#ghostButton:pressed { background: $pressed; }
QPushButton#ghostButton:disabled { color: $muted; background: transparent; border-color: transparent; }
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
QPushButton#dangerGhostButton {
    background: transparent;
    border: 1px solid transparent;
    color: $muted;
    padding: 4px 9px;
}
QPushButton#dangerGhostButton:hover { background: $dangerSoft; color: $danger; border-color: $dangerBorder; }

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
QToolButton#sessionMenuButton {
    color: $muted;
    font-size: 16px;
    font-weight: 700;
    padding: 0 7px;
}
QToolButton#sessionMenuButton:hover { color: $text; background: $hover; border-color: $border; }
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background: $inputBg;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 4px 8px;
    selection-background-color: $selection;
    selection-color: $selectionText;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid $accent; }
QLineEdit:disabled, QPlainTextEdit:disabled, QComboBox:disabled,
QSpinBox:disabled, QDoubleSpinBox:disabled { color: $muted; background: $panel2; }
QPlainTextEdit#chatInput {
    background: $panel2;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 9px 11px;
    font-size: 14px;
}
QPlainTextEdit#chatInput:focus { background: $inputBg; border-color: $accent; }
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

QListWidget#layerList {
    background: transparent;
    border: 0;
    padding: 2px;
    outline: 0;
}
QListWidget#layerList::item {
    background: $panel;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 6px 7px;
    margin: 2px 1px;
    color: $text;
}
QListWidget#layerList::item:selected { background: $accentSoft; color: $accentText; font-weight: 600; }
QListWidget#layerList::item:hover { background: $hover; }

QWidget#layerPanel { background: $panel2; border-right: 1px solid $border; }
QWidget#plotHeader { background: $panel; border-bottom: 1px solid $border; }
QWidget#plotFooter { background: $panel; border-top: 1px solid $border; }
QWidget#inputPanel { background: transparent; border-top: 1px solid $border; }
QWidget#plotEmpty { background: transparent; }

QSplitter::handle { background: transparent; }
QSplitter::handle:hover { background: transparent; }

QMenu {
    background: $panel;
    border: 1px solid $borderStrong;
    border-radius: 8px;
    padding: 4px;
}
QMenu::item { padding: 6px 24px 6px 12px; border-radius: 5px; }
QMenu::item:selected { background: $accentSoft; color: $accentText; }
QMenu::separator { height: 1px; background: $border; margin: 4px 8px; }

QStatusBar { background: $panel; border-top: 1px solid $border; color: $muted; font-size: 11px; }
QStatusBar::item { border: 0; }
QStatusBar QLabel { color: $muted; }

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


def _make_palette(colors: dict[str, str]) -> QPalette:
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
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#94a3b8")
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#94a3b8")
    )
    return palette


def apply_theme(app: QApplication) -> None:
    """应用统一的浅色主题（画布与界面共用）。"""
    app.setStyle("Fusion")
    app.setPalette(_make_palette(LIGHT))
    app.setStyleSheet(STYLESHEET.substitute(LIGHT))


def make_logo_pixmap(size: int = 24) -> QPixmap:
    if LOGO_PATH.exists():
        return QPixmap(str(LOGO_PATH)).scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return QPixmap()


def make_icon() -> QIcon:
    if LOGO_PATH.exists():
        return QIcon(str(LOGO_PATH))
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    path = QPainterPath()
    path.addRoundedRect(QRectF(8, 8, 112, 112), 26, 26)
    gradient = QLinearGradient(QPointF(8, 8), QPointF(120, 120))
    gradient.setColorAt(0.0, QColor("#7c3aed"))
    gradient.setColorAt(1.0, QColor("#0891b2"))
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
