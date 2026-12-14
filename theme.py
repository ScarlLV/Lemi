"""Светлая и тёмная тема."""
from PySide6.QtGui import QColor, QPalette

THEMES = {
    "light": {"ink": "#1c1c1c", "bg": "#f5f4f2", "card": "#ffffff", "line": "#d6d3ce",
              "muted": "#7d7a75", "hover": "#f1efec", "select": "#e8e6e2", "sheet": "#eceae7",
              "soft": "#383838", "danger": "#8c2f2f"},
    "dark": {"ink": "#e8e6e2", "bg": "#161616", "card": "#202020", "line": "#3a3a3a",
             "muted": "#96938e", "hover": "#2a2a2a", "select": "#353535", "sheet": "#bfbcb7",
             "soft": "#cfccc7", "danger": "#d9807f"},
}

QSS = """
* { font-family: "Segoe UI", "Inter", sans-serif; font-size: 13px; color: @ink; }
QMainWindow, QDialog, QMessageBox, QInputDialog, QColorDialog { background: @bg; }
QLabel { background: transparent; }
QLabel#title { font-size: 20px; font-weight: 600; }
QLabel#brand { font-size: 22px; font-weight: 300; letter-spacing: 8px; padding: 8px; }
QLabel#muted { color: @muted; }
QLabel#section { color: @muted; font-size: 11px; font-weight: 600; letter-spacing: 1px; margin-top: 8px; }
QFrame#sidebar { background: @card; border-right: 1px solid @line; }
QFrame#panel { background: @card; }
QTabWidget::pane { border: 1px solid @line; background: @card; }
QTabBar::tab { background: transparent; padding: 8px 7px; border-bottom: 2px solid transparent; color: @muted; }
QTabBar::tab:selected { color: @ink; border-bottom: 2px solid @ink; }
QPushButton { background: @card; border: 1px solid @line; border-radius: 3px; padding: 7px 10px; }
QPushButton:hover { border-color: @ink; }
QPushButton:checked, QPushButton#primary { background: @ink; border-color: @ink; color: @card; }
QPushButton#primary:hover { background: @soft; }
QPushButton#danger:hover { border-color: @danger; color: @danger; }
QPushButton#nav { text-align: left; padding: 12px 14px; border: none; border-radius: 0; color: @muted; }
QPushButton#nav:hover { background: @hover; color: @ink; }
QPushButton#nav:checked { background: @ink; color: @card; }
QLineEdit, QTextEdit, QComboBox, QDateEdit, QSpinBox {
    background: @card; border: 1px solid @line; border-radius: 3px; padding: 6px;
    selection-background-color: @ink; selection-color: @card; }
QLineEdit:focus, QTextEdit:focus { border-color: @ink; }
QComboBox QAbstractItemView { background: @card; selection-background-color: @select; selection-color: @ink; }
QListWidget { background: @card; border: 1px solid @line; padding: 8px; outline: none; }
QListWidget::item { padding: 8px; border: 1px solid transparent; }
QListWidget::item:hover { background: @bg; }
QListWidget::item:selected { background: @select; border-color: @ink; color: @ink; }
QGraphicsView { background: @sheet; border: 1px solid @line; }
QScrollArea, QScrollArea > QWidget > QWidget { background: @card; border: none; }
QSlider::groove:horizontal { height: 2px; background: @line; }
QSlider::handle:horizontal { width: 10px; margin: -6px 0; background: @ink; }
QTableWidget, QHeaderView::section, QCalendarWidget QWidget { background: @card; color: @ink; }
QToolTip { background: @card; color: @ink; border: 1px solid @line; }
QFrame#tour { background: @card; border: 1px solid @ink; }
QFrame#tour QLabel { border: none; }
"""


def style(name="light", font=13):
    text = QSS.replace("font-size: 13px", f"font-size: {font}px")
    for token, colour in THEMES.get(name, THEMES["light"]).items():
        text = text.replace("@" + token, colour)
    return text


def apply(app, name, font):
    c = THEMES.get(name, THEMES["light"])
    palette = QPalette()
    for role, key in ((QPalette.Window, "bg"), (QPalette.Base, "card"), (QPalette.Button, "card"),
                      (QPalette.AlternateBase, "hover"), (QPalette.Text, "ink"),
                      (QPalette.WindowText, "ink"), (QPalette.ButtonText, "ink"),
                      (QPalette.Highlight, "ink"), (QPalette.HighlightedText, "card"),
                      (QPalette.PlaceholderText, "muted")):
        palette.setColor(role, QColor(c[key]))
    app.setPalette(palette)
    app.setStyleSheet(style(name, font))


STYLE = style()
