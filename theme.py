# theme.py
import os
import sys

from PyQt5.QtGui import QFont, QIcon, QPixmap, QPainter, QColor, QPen
from PyQt5.QtCore import Qt, QPointF, QRectF

GREEN_QSS = """
QWidget {
    background-color: #F1F7EE;
    color: #1F2D24;
    font-family: "Microsoft YaHei", "Segoe UI", sans-serif;
    font-size: 10pt;
}
QWidget#Header {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                               stop:0 #2E7D4F, stop:0.55 #3E9A63, stop:1 #1B5E35);
    border-bottom: 3px solid #1B5E35;
}
QLabel#HeaderTitle { color: #FFFFFF; font-size: 17pt; font-weight: 800; }
QLabel#HeaderSub { color: #D8F0DD; font-size: 9pt; }
QWidget#Toolbar { background: #FFFFFF; border-bottom: 1px solid #D4E6D4; }
QMainWindow, QDialog { background-color: #F1F7EE; }
QTabWidget::pane {
    border: 1px solid #D4E6D4;
    border-radius: 10px;
    background: #FFFFFF;
    top: -1px;
}
QTabBar::tab {
    background: #E3F0E1;
    color: #3E6B4D;
    padding: 8px 18px;
    margin-right: 4px;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
    border: 1px solid #D4E6D4;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: #FFFFFF;
    color: #1B5E35;
    font-weight: bold;
    border-top: 3px solid #2E7D4F;
}
QTabBar::tab:hover:!selected { background: #EFF7EC; }
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #43A46B, stop:1 #2E7D4F);
    color: white;
    border: 1px solid #1B5E35;
    border-radius: 9px;
    padding: 6px 18px;
    min-height: 26px;
    font-weight: 600;
}
QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 #55B77C, stop:1 #3E9A63);
}
QPushButton:pressed { background: #1B5E35; padding-top: 7px; padding-bottom: 5px; }
QPushButton:focus { border: 2px solid #8ED0A8; }
QPushButton:disabled { background: #C9DCC8; border: 1px solid #B7CDB5; color: #F1F7EE; }
QLineEdit, QSpinBox, QComboBox, QTextEdit {
    background: #FFFFFF;
    border: 1px solid #CBDEC9;
    border-radius: 6px;
    padding: 4px 8px;
    min-height: 24px;
    selection-background-color: #2E7D4F;
    selection-color: white;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #2E7D4F;
}
QComboBox::drop-down { border: none; width: 20px; }
QTableWidget {
    background: #FFFFFF;
    alternate-background-color: #F4FAF1;
    gridline-color: #E1EEDD;
    border: 1px solid #D4E6D4;
    border-radius: 8px;
    selection-background-color: #D6EDD2;
    selection-color: #14381F;
}
QHeaderView::section {
    background-color: #2E7D4F;
    color: white;
    padding: 6px 8px;
    border: none;
    border-right: 1px solid #1B5E35;
    font-weight: bold;
}
QTableWidget QTableCornerButton::section { background: #2E7D4F; border: none; }
QStatusBar { background: #1B5E35; color: #E8F5E5; border-top: 2px solid #2E7D4F; }
QWidget#Page { background: #FFFFFF; }
QScrollArea { background: #FFFFFF; border: none; }
QScrollArea > QWidget > QWidget { background: #FFFFFF; }
QGroupBox {
    border: 1px solid #D9E8D6;
    border-radius: 10px;
    margin-top: 0px;
    padding: 26px 6px 8px 6px;
    background: #FFFFFF;
}
QGroupBox::title {
    subcontrol-origin: padding;
    subcontrol-position: top left;
    left: 12px;
    top: 5px;
    padding: 0px;
    color: #1B5E35;
    font-size: 11pt;
    font-weight: 700;
}
QCheckBox#Badge {
    background: #F4FAF1;
    border: 1px solid #CFE3CB;
    border-radius: 9px;
    padding: 5px 10px;
    color: #46654F;
}
QCheckBox#Badge:checked {
    background: #E3F3DC;
    border: 1px solid #7CBE8F;
    color: #14381F;
    font-weight: 600;
}
QCheckBox#Badge:disabled { color: #5D7A63; }
QWidget#StatCard {
    background: #F4FAF1;
    border: 1px solid #CFE3CB;
    border-radius: 8px;
}
QLabel#OvChip {    background: #F4FAF1;
    border: 1px solid #CFE3CB;
    border-radius: 10px;
    color: #1B5E35;
    font-weight: 600;
    padding: 6px 8px;
}
QScrollBar:vertical { background: #E3F0E1; width: 10px; border-radius: 5px; }
QScrollBar::handle:vertical { background: #A7C9A4; border-radius: 5px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #2E7D4F; }
QScrollBar:horizontal { background: #E3F0E1; height: 10px; border-radius: 5px; }
QScrollBar::handle:horizontal { background: #A7C9A4; border-radius: 5px; min-width: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QListWidget, QListView {
    background: #FFFFFF;
    border: 1px solid #D4E6D4;
    border-radius: 6px;
    selection-background-color: #D6EDD2;
    selection-color: #14381F;
}
QListWidget::item { padding: 4px 8px; }
QListWidget::item:hover { background: #EFF7EC; }
QMenuBar { background: #FFFFFF; }
QMenuBar::item:selected { background: #EFF7EC; }
QMenu { background: #FFFFFF; border: 1px solid #D4E6D4; }
QMenu::item:selected { background: #2E7D4F; color: white; }
QLabel { background: transparent; }
QToolTip { background: #1F2D24; color: #FFFFFF; border: none; padding: 4px; }
QCheckBox { spacing: 8px; background: transparent; }
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border: 1px solid #A7C9A4;
    border-radius: 4px;
    background: #FFFFFF;
}
QCheckBox::indicator:checked { background: #2E7D4F; border: 1px solid #1B5E35; }
"""


def make_pokeball_icon(size=64):
    """画一个红白精灵球图标。"""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    m = size * 0.06
    rect = QRectF(m, m, size - 2 * m, size - 2 * m)
    pen = QPen(QColor("#1B1B1B"), max(2, size // 26))
    p.setPen(pen)
    p.setBrush(QColor("#E3350D"))
    p.drawChord(rect, 0, 180 * 16)
    p.setBrush(QColor("#FFFFFF"))
    p.drawChord(rect, 180 * 16, 180 * 16)
    band = QRectF(m, size / 2 - size * 0.055, size - 2 * m, size * 0.11)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#1B1B1B"))
    p.drawRect(band)
    p.setPen(pen)
    r = size * 0.17
    p.setBrush(QColor("#FFFFFF"))
    p.drawEllipse(QPointF(size / 2, size / 2), r, r)
    p.setBrush(QColor("#1B1B1B"))
    p.drawEllipse(QPointF(size / 2, size / 2), r * 0.55, r * 0.55)
    p.end()
    return QIcon(pm)


def _res(rel):
    """兼容 PyInstaller 打包后的资源路径。"""
    if hasattr(sys, "_MEIPASS"):
        return os.path.join(sys._MEIPASS, rel)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), rel)


def app_icon():
    """优先用 icon.ico（和 exe 图标一致），找不到才现画一个精灵球。"""
    path = _res("icon.ico")
    if os.path.exists(path):
        ic = QIcon(path)
        if not ic.isNull():
            return ic
    return make_pokeball_icon(256)


def apply_theme(app, dark=False):
    app.setStyleSheet(GREEN_QSS)
    app.setFont(QFont("Microsoft YaHei", 10))
    app.setWindowIcon(app_icon())
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "PokemonExpansion.SaveEditor.1.0")
        except Exception:
            pass
