"""Настройки программы: хранятся в data/settings.json."""
import json

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLineEdit, QPushButton, QSpinBox)

from . import db, theme
from .i18n import LANGUAGES, tr

DEFAULTS = {"theme": "light", "font": 13, "brand": "LEMI", "remind_days": 3, "autosave": 15, "lang": "en"}


def load():
    try:
        saved = json.loads((db.DATA_DIR / "settings.json").read_text(encoding="utf-8"))
        return {**DEFAULTS, **saved}
    except (OSError, ValueError, TypeError):
        return dict(DEFAULTS)


def save(values):
    db.DATA_DIR.mkdir(exist_ok=True)
    (db.DATA_DIR / "settings.json").write_text(json.dumps(values), encoding="utf-8")


def apply_theme():
    values = load()
    theme.apply(QApplication.instance(), values["theme"], values["font"])


class SettingsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Настройки"))
        self.setMinimumWidth(380)
        values = load()
        form = QFormLayout(self)
        self.lang = QComboBox()
        for key, title in LANGUAGES.items():
            self.lang.addItem(title, key)
        self.lang.setCurrentIndex(self.lang.findData(values["lang"]))
        form.addRow("Language / Язык / Мова", self.lang)
        self.theme = QComboBox()
        self.theme.addItem(tr("Светлая"), "light")
        self.theme.addItem(tr("Тёмная"), "dark")
        self.theme.setCurrentIndex(self.theme.findData(values["theme"]))
        self.font = QComboBox()
        for title, size in ((tr("Обычный"), 13), (tr("Крупнее"), 15), (tr("Крупный"), 17)):
            self.font.addItem(title, size)
        self.font.setCurrentIndex(max(0, self.font.findData(values["font"])))
        self.brand = QLineEdit(values["brand"])
        self.remind = QSpinBox(minimum=0, maximum=60, suffix=tr(" дн."), specialValueText=tr("Выключено"))
        self.remind.setValue(values["remind_days"])
        self.autosave = QSpinBox(minimum=5, maximum=600, suffix=tr(" сек"))
        self.autosave.setValue(values["autosave"])
        folder = QPushButton(tr("Открыть папку с данными"))
        folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(db.DATA_DIR))))
        form.addRow(tr("Тема"), self.theme)
        form.addRow(tr("Размер текста"), self.font)
        form.addRow(tr("Бренд в PDF"), self.brand)
        form.addRow(tr("Напоминать о сроках за"), self.remind)
        form.addRow(tr("Автосохранение каждые"), self.autosave)
        form.addRow(folder)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def accept(self):
        save({"theme": self.theme.currentData(), "font": self.font.currentData(),
              "brand": self.brand.text().strip() or "LEMI",
              "remind_days": self.remind.value(), "autosave": self.autosave.value(),
              "lang": self.lang.currentData()})
        super().accept()
