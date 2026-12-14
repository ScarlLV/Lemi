"""Расцветки изделия, расход ткани на партию и мудборд коллекции."""
import random
import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSpinBox,
                               QVBoxLayout)

from . import db
from .i18n import tr

# основа, акцент, строчка
SCHEMES = [("#ece6da", "#54463a", "#8d7b68"), ("#1c1c1c", "#c9c9c9", "#ece6da"),
           ("#22304a", "#ece6da", "#b8933f"), ("#4c5844", "#cbb89d", "#ece6da"),
           ("#6e2531", "#ece6da", "#c99a9a"), ("#cbb89d", "#54463a", "#ffffff"),
           ("#8a9a86", "#ffffff", "#4c5844"), ("#c99a9a", "#6e2531", "#ffffff"),
           ("#5a718c", "#ffffff", "#ece6da"), ("#ffffff", "#22304a", "#22304a"),
           ("#a4553f", "#ece6da", "#1c1c1c"), ("#7c7c7c", "#1c1c1c", "#ffffff"),
           ("#2f5d62", "#b8933f", "#ece6da"), ("#4b3f5e", "#c9c9c9", "#c9c9c9")]
# примерный расход в метрах на размер M при ширине ткани 1,5 м
METERS = {"Футболка": 0.9, "Лонгслив": 1.2, "Свитшот": 1.4, "Худи": 1.8, "Рубашка": 1.6,
          "Куртка": 1.9, "Пиджак": 1.8, "Пальто": 2.6, "Жилет": 0.8, "Майка": 0.7, "Топ": 0.5,
          "Платье": 2.0, "Юбка": 1.4, "Юбка-карандаш": 0.8, "Брюки": 1.4, "Шорты": 0.8,
          "Свой эскиз": 1.5}
SIZE_FACTOR = {"XS": 0.9, "S": 0.95, "M": 1.0, "L": 1.07, "XL": 1.14, "XXL": 1.22}


def button(text, action, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.clicked.connect(lambda: action())
    return b


def gallery(width, height):
    view = QListWidget(viewMode=QListWidget.IconMode, iconSize=QSize(width, height))
    view.setResizeMode(QListWidget.Adjust)
    view.setMovement(QListWidget.Static)
    return view


class Colorways(QDialog):
    def __init__(self, canvas, parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.setWindowTitle(tr("Расцветки"))
        self.resize(640, 640)
        box = QVBoxLayout(self)
        box.addWidget(QLabel(tr("Двойной клик применяет расцветку (отменяется через Ctrl+Z)")))
        self.view = gallery(170, 198)
        self.view.itemDoubleClicked.connect(lambda *_: self.apply())
        box.addWidget(self.view)
        row = QHBoxLayout()
        row.addWidget(button(tr("Другие варианты"), self.generate))
        row.addWidget(button(tr("Сохранить лист PNG"), self.export))
        row.addStretch()
        row.addWidget(button(tr("Применить"), self.apply, "primary"))
        box.addLayout(row)
        self.generate()

    def variant(self, scheme):
        base, accent, stitch = scheme
        design = self.canvas.design
        # свои цвета деталей не трогаем, меняется только изделие
        return {**design, "color": base, "pattern_color": accent, "photo": "",
                "parts": {**design.get("parts", {}), "sleeves": None, "trim": accent,
                          "stitch": stitch, "ombre": None}}

    def generate(self):
        self.canvas.sync()
        original = self.canvas.design
        self.schemes = random.sample(SCHEMES, 6)
        self.images = []
        try:
            for scheme in self.schemes:
                self.canvas.design = original
                self.canvas.design = self.variant(scheme)
                self.canvas.rebuild()
                self.images.append(self.canvas.render_image(0.6))
        finally:
            self.canvas.design = original
            self.canvas.rebuild()
        self.view.clear()
        for image in self.images:
            self.view.addItem(QListWidgetItem(QIcon(QPixmap.fromImage(image)), ""))

    def apply(self):
        row = self.view.currentRow()
        if row < 0:
            return
        before = self.canvas.snapshot()
        self.canvas.design = self.variant(self.schemes[row])
        self.canvas.rebuild()
        self.canvas.commit(before)
        self.accept()

    def sheet(self):
        width, height = self.images[0].width(), self.images[0].height()
        sheet = QImage(width * 3, height * 2, QImage.Format_ARGB32)
        sheet.fill(QColor("#ffffff"))
        p = QPainter(sheet)
        for n, image in enumerate(self.images):
            p.drawImage(n % 3 * width, n // 3 * height, image)
        p.end()
        return sheet

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Расцветки"), "colorways.png", "PNG (*.png)")
        if path and not self.sheet().save(path, "PNG"):
            QMessageBox.warning(self, tr("Расцветки"), tr("Не удалось сохранить файл."))


class Batch(QDialog):
    def __init__(self, canvas, database, parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.setWindowTitle(tr("Расход ткани на партию"))
        self.setMinimumWidth(420)
        form = QFormLayout(self)
        self.garment = canvas.design["garment"]
        form.addRow(tr("Модель"), QLabel(tr(self.garment)))
        self.counts = {}
        for size in SIZE_FACTOR:
            spin = QSpinBox(maximum=10000, suffix=tr(" шт."))
            spin.setValue(1 if size == "M" else 0)
            spin.valueChanged.connect(self.update_result)
            self.counts[size] = spin
            form.addRow(size, spin)
        self.width = QComboBox()
        for value in (1.1, 1.5, 1.8):
            self.width.addItem(tr('{} м').format(value), value)
        self.width.setCurrentIndex(1)
        self.fabric = QComboBox()
        self.fabric.addItem(tr("Не выбрана"), None)
        for r in database.all("SELECT * FROM fabrics ORDER BY name"):
            self.fabric.addItem(r["name"], (r["price"], r["meters"]))
        self.width.currentIndexChanged.connect(self.update_result)
        self.fabric.currentIndexChanged.connect(self.update_result)
        form.addRow(tr("Ширина рулона"), self.width)
        form.addRow(tr("Ткань со склада"), self.fabric)
        self.result = QLabel()
        self.result.setWordWrap(True)
        form.addRow(self.result)
        form.addRow(button(tr("Расход на 1 шт. (M) записать в «Мерки и цена»"), self.keep))
        form.addRow(button(tr("Закрыть"), self.accept, "primary"))
        self.update_result()

    def per_item(self, size="M"):
        meters = METERS.get(self.garment, 1.5)
        sleeves = self.canvas.design.get("sleeves", "model")
        meters += {"none": -0.2, "long": 0.3, "three": 0.2, "puff": 0.25, "flare": 0.4}.get(sleeves, 0)
        return max(0.3, meters) * SIZE_FACTOR[size] * 1.5 / self.width.currentData()

    def total(self):
        """Метры на партию с запасом 10% на раскрой."""
        return 1.1 * sum(spin.value() * self.per_item(size) for size, spin in self.counts.items())

    def update_result(self, *_):
        meters = self.total()
        text = (tr('Нужно примерно {} м (с запасом 10%).\nЭто ориентир: точный расход зависит от лекал и раскладки.').format(format(meters, '.1f')))
        if data := self.fabric.currentData():
            price, stock = data
            lack = meters - stock
            text += tr('\nСтоимость ткани: {}. На складе {} м').format(format(meters * price, ',.0f'), format(stock, 'g'))
            text += tr(', не хватает {} м.').format(format(lack, '.1f')) if lack > 0 else tr(", хватает.")
        self.result.setText(text)

    def keep(self):
        before = self.canvas.snapshot()
        tech = {**self.canvas.design.get("tech", {}), "meters": round(self.per_item(), 1)}
        self.canvas.design["tech"] = tech
        self.canvas.commit(before)


def board_folder(collection_id):
    return db.DATA_DIR / "moodboard" / str(collection_id)


class Moodboard(QDialog):
    def __init__(self, collection_id, title, parent=None):
        super().__init__(parent)
        self.folder = board_folder(collection_id)
        self.setWindowTitle(tr('Мудборд: {}').format(title))
        self.resize(720, 520)
        box = QVBoxLayout(self)
        box.addWidget(QLabel(tr("Референсы к коллекции. Двойной клик открывает картинку.")))
        self.view = gallery(160, 160)
        self.view.itemDoubleClicked.connect(
            lambda i: QDesktopServices.openUrl(QUrl.fromLocalFile(i.data(Qt.UserRole))))
        box.addWidget(self.view)
        row = QHBoxLayout()
        row.addWidget(button(tr("+ Картинки"), self.add, "primary"))
        row.addStretch()
        row.addWidget(button(tr("Удалить"), self.remove, "danger"))
        box.addLayout(row)
        self.refresh()

    def refresh(self):
        self.view.clear()
        for file in sorted(self.folder.glob("*")):
            item = QListWidgetItem(QIcon(str(file)), "")
            item.setData(Qt.UserRole, str(file))
            self.view.addItem(item)

    def add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Референсы"), "",
                                                tr("Картинки (*.png *.jpg *.jpeg *.webp *.bmp)"))
        self.import_files(paths)

    def import_files(self, paths):
        self.folder.mkdir(parents=True, exist_ok=True)
        number = max((int(f.stem) for f in self.folder.glob("*") if f.stem.isdigit()), default=0)
        for path in paths:
            number += 1
            shutil.copy(path, self.folder / f"{number:04}{Path(path).suffix.lower()}")
        self.refresh()

    def remove(self):
        if item := self.view.currentItem():
            Path(item.data(Qt.UserRole)).unlink(missing_ok=True)
            self.refresh()
