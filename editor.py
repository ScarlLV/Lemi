"""Вкладка «Создать»."""
import base64
import hashlib
import json

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QImage, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog,
                               QFrame, QGraphicsScene, QGraphicsPathItem, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QScrollArea, QSlider, QTabWidget, QTextEdit,
                               QVBoxLayout, QWidget)

from . import compose, details, garments, painting
from . import settings
from .studio import Batch, Colorways
from .db import DATA_DIR
from .help import show_help
from .interact import StudioCanvas
from .extras import Layers, PrintsDialog
from .canvas import build_item, new_design, to_png
from .tech import TechDialog, tech_pdf
from .i18n import tr

PALETTE = ["#ffffff", "#ece6da", "#cbb89d", "#8d7b68", "#54463a", "#1c1c1c",
           "#c9c9c9", "#7c7c7c", "#22304a", "#5a718c", "#4c5844", "#8a9a86",
           "#6e2531", "#a4553f", "#c99a9a", "#b8933f", "#2f5d62", "#4b3f5e"]
FONTS = ["Arial", "Georgia", "Times New Roman", "Courier New", "Impact", "Verdana",
         "Trebuchet MS", "Comic Sans MS"]


def button(text, action=None, name="", tip=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    if action:
        b.clicked.connect(lambda: action())
    return b


def label(text, name="section"):
    l = QLabel(text)
    l.setObjectName(name)
    return l


def detail_icon(name):
    """Превью детали, посаженной на футболку."""
    e = details.place(name, "Футболка")[0]
    scene = QGraphicsScene()
    item = QGraphicsPathItem(painting.outline(e))
    item.setPen(Qt.NoPen)
    scene.addItem(item)
    painting.paint(item, e, {**new_design(), "color": "#d9d2c5"})
    area = scene.itemsBoundingRect().adjusted(-6, -6, 6, 6)
    pix = QPixmap(184, 152)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    scene.render(p, QRectF(pix.rect()), area)
    p.end()
    return pix


def start_tour(window):
    from .tour import start_tour as start  # tour сам использует этот модуль
    start(window)


def panel(width):
    """Боковая панель с прокруткой, чтобы влезать на небольшие экраны."""
    frame = QFrame(objectName="panel")
    layout = QVBoxLayout(frame)
    scroll = QScrollArea()
    scroll.setWidget(frame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setFixedWidth(width)
    return scroll, layout


def AUTOSAVE():
    return DATA_DIR / "autosave.json"


class Editor(QWidget):
    saved = Signal()

    def __init__(self, db):
        super().__init__()
        self.db, self.work_id, self.dirty, self.draft = db, None, False, True
        self.canvas = StudioCanvas()
        self.canvas.changed.connect(self.mark_dirty)

        root = QHBoxLayout(self)
        root.setSpacing(12)

        # левая панель: три вкладки
        tabs = QTabWidget()
        tabs.setFixedWidth(250)

        page, box = panel(248)
        tabs.addTab(page, tr("Изделие"))
        box.addWidget(label(tr("МОДЕЛЬ")))
        self.garment = self.combo(box, garments.SHAPES, "garment")
        box.addWidget(label(tr("РУКАВА")))
        self.sleeves = QComboBox()
        for key, (title, _) in compose.SLEEVES.items():
            self.sleeves.addItem(title, key)
        self.sleeves.activated.connect(
            lambda: self.canvas.set_fabric("sleeves", self.sleeves.currentData()))
        box.addWidget(self.sleeves)
        box.addWidget(label(tr("ЧАСТИ МОДЕЛИ")))
        self.parts = {}
        for key, title in compose.PARTS.items():
            check = QCheckBox(title)
            check.clicked.connect(self.apply_parts)
            self.parts[key] = check
            box.addWidget(check)
        box.addWidget(button(tr("Голая основа"), lambda: self.apply_parts(strip=True),
                             tip=tr("Убрать всё нарисованное и собрать свою модель")))
        box.addWidget(label(tr("МАТЕРИАЛ")))
        self.material = self.combo(box, garments.MATERIALS, "material")
        box.addWidget(label(tr("УЗОР")))
        self.pattern = self.combo(box, garments.PATTERNS, "pattern")
        box.addWidget(label(tr("ЧТО КРАСИТЬ")))
        self.part = QComboBox()
        for title, key in ((tr("Основа"), "color"), (tr("Рукава"), "sleeves"), (tr("Отделка"), "trim"),
                           (tr("Строчка"), "stitch"), (tr("Узор"), "pattern_color"),
                           (tr("Омбре (низ)"), "ombre")):
            self.part.addItem(title, key)
        box.addWidget(self.part)
        self.swatches(box, self.paint)
        box.addWidget(button(tr("Другой цвет…"), self.pick_fabric))
        box.addWidget(button(tr("Сбросить цвет"), lambda: self.paint(None)))
        box.addWidget(button(tr("Покрасить цветом кисти"), lambda: self.paint(self.canvas.color)))
        box.addWidget(label(tr("РАЗМЕР И УГОЛ УЗОРА")))
        line = QHBoxLayout()
        self.scale_box, self.angle_box = QComboBox(), QComboBox()
        for v in (0.5, 0.75, 1, 1.5, 2, 3):
            self.scale_box.addItem(f"{int(v * 100)}%", v)
        for v in (0, 30, 45, 60, 90, 135):
            self.angle_box.addItem(f"{v}°", v)
        for combo, key in ((self.scale_box, "pattern_scale"), (self.angle_box, "pattern_angle")):
            combo.activated.connect(
                lambda _, c=combo, k=key: self.canvas.set_fabric(k, c.currentData()))
            line.addWidget(combo)
        box.addLayout(line)
        box.addWidget(button(tr("Ткань из фото…"), self.photo_fabric))
        box.addWidget(button(tr("Убрать фото ткани"), lambda: self.canvas.set_fabric("photo", "")))
        box.addWidget(button(tr("Фото для обводки…"), self.load_reference,
                             tip=tr("Полупрозрачная подложка, в экспорт не попадает")))
        box.addWidget(button(tr("Убрать подложку"), lambda: self.canvas.set_fabric("ref", "")))
        guides = QCheckBox(tr("Сетка и ось симметрии"))
        guides.toggled.connect(self.toggle_guides)
        box.addWidget(guides)
        box.addStretch()

        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(6, 8, 6, 8)
        tabs.addTab(page, tr("Детали"))
        hint = label(tr("Клик ставит деталь на место. Перекрасить: выдели и выбери цвет в «Рисунок»."), "muted")
        hint.setWordWrap(True)
        box.addWidget(hint)
        self.category = QComboBox()
        for category in details.CATEGORIES:
            self.category.addItem(tr(category), category)
        self.category.currentIndexChanged.connect(
            lambda: self.fill_details(self.category.currentData()))
        box.addWidget(self.category)
        self.gallery = QListWidget(viewMode=QListWidget.IconMode, iconSize=QSize(80, 66))
        self.gallery.setGridSize(QSize(94, 110))
        self.gallery.setMovement(QListWidget.Static)
        self.gallery.setResizeMode(QListWidget.Adjust)
        self.gallery.setWordWrap(True)
        self.gallery.setStyleSheet("QListWidget { padding:0; font-size:11px; } "
                                   "QListWidget::item { padding:2px; }")
        self.gallery.itemClicked.connect(lambda i: self.add_detail(i.data(Qt.UserRole)))
        box.addWidget(self.gallery, 1)
        box.addWidget(button(tr("Вставить свою деталь…"), self.use_stamp))
        box.addWidget(button(tr("Сохранить как деталь"), self.save_stamp))
        box.addWidget(button(tr("Удалить свою…"), self.delete_stamp))
        self.fill_details(self.category.currentData())

        page, box = panel(248)
        tabs.addTab(page, tr("Рисунок"))
        box.addWidget(label(tr("ИНСТРУМЕНТ")))
        grid = QGridLayout()
        self.tools = QButtonGroup(self)
        tools = [("select", tr("Выбор")), ("brush", tr("Кисть")), ("line", tr("Линия")),
                 ("rect", tr("Квадрат")), ("ellipse", tr("Круг")), ("text", tr("Текст")),
                 ("erase", tr("Ластик")), ("note", tr("Выноска")), ("pick", tr("Пипетка")), ("shape", tr("Форма"))]
        for n, (key, title) in enumerate(tools):
            b = button(title, lambda k=key: self.canvas.set_tool(k))
            b.setCheckable(True)
            b.setChecked(key == "brush")
            self.tools.addButton(b)
            grid.addWidget(b, n // 2, n % 2)
        grid.addWidget(button(tr("Принт…"), self.import_print, tip=tr("Картинка с компьютера")), 5, 0)
        grid.addWidget(button(tr("Мои принты…"), self.my_prints), 5, 1)
        box.addLayout(grid)
        box.addWidget(label(tr("ЦВЕТ")))
        self.swatches(box, self.set_color)
        self.color_button = button(tr("Другой цвет…"), self.pick_color)
        box.addWidget(self.color_button)
        box.addWidget(label(tr("МОИ ЦВЕТА")))
        self.mine = QGridLayout()
        box.addLayout(self.mine)
        box.addWidget(button(tr("+ Запомнить цвет"), self.remember_color))
        self.fill_mine()
        self.set_color(self.canvas.color)
        box.addWidget(label(tr("ТОЛЩИНА / РАЗМЕР ТЕКСТА")))
        slider = QSlider(Qt.Horizontal)
        slider.setRange(1, 30)
        slider.setValue(self.canvas.width)
        slider.valueChanged.connect(lambda v: setattr(self.canvas, "width", v))
        box.addWidget(slider)
        box.addWidget(label(tr("ШРИФТ")))
        font = QComboBox()
        font.addItems(FONTS)
        font.textActivated.connect(lambda v: setattr(self.canvas, "font_name", v))
        box.addWidget(font)
        for title, attr in ((tr("Заливать фигуры"), "filled"), (tr("Пунктир (строчка)"), "dash"),
                            (tr("Зеркально (симметрия)"), "mirror")):
            check = QCheckBox(title)
            check.setChecked(getattr(self.canvas, attr))
            check.toggled.connect(lambda v, a=attr: setattr(self.canvas, a, v))
            box.addWidget(check)
        box.addStretch()

        self.layers = Layers(self.canvas, lambda: self.tools.buttons()[0].click())
        for text, action in ((tr("Копировать (Ctrl+C)"), self.copy), (tr("Вставить (Ctrl+V)"), self.paste),
                             (tr("На другую сторону"), self.to_other_side)):
            self.layers.bottom.addWidget(button(text, action))
        tabs.addTab(self.layers, tr("Слои"))
        self.canvas.picked.connect(self.picked)
        # после отмены списки слева должны показывать то, что на листе
        self.canvas.layers_changed.connect(lambda: QTimer.singleShot(0, self.sync_controls))

        # центр
        center = QVBoxLayout()
        self.side_bar = QWidget()
        bar = QHBoxLayout(self.side_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        self.sides = QButtonGroup(self)
        for key, title in (("front", tr("Перед")), ("back", tr("Спинка"))):
            b = button(title, lambda k=key: self.canvas.set_side(k))
            b.setCheckable(True)
            b.setProperty("side", key)
            self.sides.addButton(b)
            bar.addWidget(b)
        bar.addStretch()
        bar.addWidget(button("?", lambda: start_tour(self.window()), tip=tr("Обучение")))
        bar.addWidget(button("↶", self.canvas.undo, tip=tr("Отменить (Ctrl+Z)")))
        bar.addWidget(button("↷", self.canvas.redo, tip=tr("Повторить (Ctrl+Y)")))
        center.addWidget(self.side_bar)
        center.addWidget(self.canvas, 1)
        self.action_bar = QWidget()
        actions = QGridLayout(self.action_bar)
        actions.setContentsMargins(0, 0, 0, 0)
        for n, (title, key, tip) in enumerate((("−", "smaller", tr("Уменьшить")), ("+", "bigger", tr("Увеличить")),
                                ("⟲", "left", tr("Повернуть влево")), ("⟳", "right", tr("Повернуть вправо")),
                                (tr("Выше"), "front", tr("На передний план")), (tr("Ниже"), "back", tr("На задний план")),
                                (tr("Прозр."), "fade", tr("Прозрачность")), (tr("Отраз."), "flip", tr("Отразить")),
                                (tr("Центр"), "center", tr("По центру")), (tr("Копия"), "copy", "Ctrl+D"),
                                (tr("Удалить"), "delete", "Delete"))):
            actions.addWidget(button(title, lambda k=key: self.canvas.transform(k), tip=tip),
                              n // 6, n % 6)
        center.addWidget(self.action_bar)

        # правая панель: карточка работы
        right, info = panel(225)
        info.addWidget(label(tr("РАБОТА")))
        self.name = QLineEdit(placeholderText=tr("Название изделия"))
        self.name.textEdited.connect(self.mark_dirty)
        info.addWidget(self.name)
        info.addWidget(label(tr("Коллекция")))
        self.collection = QComboBox()
        self.collection.activated.connect(self.mark_dirty)
        info.addWidget(self.collection)
        info.addWidget(label(tr("Ткань, размеры, заметки")))
        self.notes = QTextEdit()
        self.notes.setAcceptRichText(False)
        self.notes.textChanged.connect(self.mark_dirty)
        info.addWidget(self.notes, 1)
        self.status = label("", "muted")
        self.status.setWordWrap(True)
        info.addWidget(self.status)
        info.addWidget(button(tr("Сохранить работу"), lambda: self.save(False), "primary"))
        info.addWidget(button(tr("В черновики"), lambda: self.save(True), tip=tr("Ctrl+S сохраняет")))
        info.addWidget(button(tr("Сохранить как вариант"), self.save_copy,
                              tip=tr("Отдельная копия, оригинал не меняется")))
        info.addWidget(button(tr("Расцветки…"), lambda: Colorways(self.canvas, self).exec(),
                              tip=tr("Шесть цветовых вариантов этого изделия")))
        info.addWidget(button(tr("Расход на партию…"),
                              lambda: Batch(self.canvas, self.db, self).exec()))
        info.addWidget(button(tr("Мерки и цена…"), self.tech_card))
        info.addWidget(button(tr("Техкарта PDF"), self.export_tech))
        info.addWidget(button(tr("Экспорт PNG"), self.export))
        info.addWidget(button(tr("Новый дизайн"), self.new))

        root.addWidget(tabs)
        self.tabs = tabs
        root.addLayout(center, 1)
        root.addWidget(right)
        self.work_panel = right

        for keys, action in (("Ctrl+Z", self.canvas.undo), ("Ctrl+Y", self.canvas.redo),
                             ("Ctrl+S", lambda: self.save(self.draft)),
                             ("Ctrl+D", lambda: self.canvas.transform("copy")),
                             ("Delete", lambda: self.canvas.transform("delete"))):
            shortcut = QShortcut(QKeySequence(keys), self.canvas if keys == "Delete" else self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)

        for n, keys in enumerate(("V", "B", "L", "R", "O", "T", "E", "N", "I", "F")):
            tool = self.tools.buttons()[n]
            tool.setToolTip(tr('Клавиша {}').format(keys))
            shortcut = QShortcut(QKeySequence(keys), self.canvas)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(tool.click)
        self.tools.buttons()[7].setToolTip(tr("Клавиша N: тяни от детали к месту подписи"))
        helper = QShortcut(QKeySequence("F1"), self)
        helper.activated.connect(lambda: show_help(self))
        fit = QShortcut(QKeySequence("Ctrl+0"), self)
        fit.setContext(Qt.WidgetWithChildrenShortcut)
        fit.activated.connect(self.reset_zoom)

        for keys, action in (("Ctrl+C", self.copy), ("Ctrl+V", self.paste)):
            shortcut = QShortcut(QKeySequence(keys), self.canvas)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(action)

        self.canvas.set_tool("brush")
        # не стираем автосохранение прошлого запуска до вопроса о восстановлении
        keep = AUTOSAVE().read_bytes() if AUTOSAVE().exists() else None
        self.open(None)
        if keep:
            AUTOSAVE().write_bytes(keep)
        self.saver = QTimer(self)
        self.saver.timeout.connect(self.autosave)
        self.saver.start(settings.load()["autosave"] * 1000)

    def reset_zoom(self):
        self.canvas.zoom = 1.0
        self.canvas.fit()

    def combo(self, box, items, key):
        combo = QComboBox()
        for item in items:
            combo.addItem(tr(item), item)
        combo.activated.connect(lambda: self.canvas.set_fabric(key, combo.currentData()))
        box.addWidget(combo)
        return combo

    def swatches(self, box, action):
        grid = QGridLayout()
        grid.setSpacing(5)
        for n, c in enumerate(PALETTE):
            b = button("", lambda c=c: action(c))
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background:{c}; border:1px solid #bbb8b2; border-radius:13px; padding:0;")
            grid.addWidget(b, n // 6, n % 6)
        box.addLayout(grid)

    def apply_parts(self, *_, strip=False):
        off = [k for k, c in self.parts.items() if not c.isChecked()]
        if strip:
            off = [k for k in compose.PARTS if k not in ("seams", "volume")]
        self.canvas.set_fabric("off", off)
        self.sync_controls()

    def add_detail(self, name):
        design = self.canvas.design
        sleeves = design.get("sleeves", "model")
        if sleeves == "none" and details.DETAILS[name][1] in ("cuff", "elbow"):
            self.status.setText(tr("Эта деталь для рукавов: сначала выбери рукава в «Изделие»."))
            return
        self.tools.buttons()[0].click()
        self.canvas.add_placed(details.place(name, design["garment"], sleeves))
        self.canvas.setFocus()

    def fill_details(self, category):
        self.gallery.clear()
        for name, (group, _, _) in details.DETAILS.items():
            if group == category:
                item = QListWidgetItem(QIcon(detail_icon(name)), tr(name))
                item.setData(Qt.UserRole, name)
                item.setToolTip(tr(name))
                item.setTextAlignment(Qt.AlignHCenter)
                self.gallery.addItem(item)

    def select_last(self):
        """Включает «Выбор» и выделяет только что добавленное."""
        self.tools.buttons()[0].click()
        self.canvas.scene().clearSelection()
        items = self.canvas.elements()
        if items:
            items[-1].setSelected(True)
            self.canvas.setFocus()

    def autosave(self):
        if not self.dirty:
            return
        self.canvas.sync()
        state = {"work_id": self.work_id, "name": self.name.text(), "draft": self.draft,
                 "collection_id": self.collection.currentData(),
                 "design": {**self.canvas.design, "notes": self.notes.toPlainText()}}
        temp = DATA_DIR / "autosave.tmp"
        temp.write_text(json.dumps(state), encoding="utf-8")
        temp.replace(AUTOSAVE())

    def recover(self):
        """Предлагает вернуть дизайн, если программа закрылась без сохранения."""
        if not AUTOSAVE().exists():
            return
        try:
            state = json.loads(AUTOSAVE().read_text(encoding="utf-8"))
            answer = QMessageBox.question(self, tr("Восстановление"),
                                          tr("Есть несохранённый дизайн. Вернуть его?"))
            if answer == QMessageBox.Yes:
                exists = self.db.one("SELECT 1 FROM works WHERE id=?", state["work_id"])
                self.open(state["work_id"] if exists else None)
                self.canvas.load(state["design"])
                self.name.setText(state["name"])
                self.notes.setPlainText(state["design"]["notes"])
                self.refresh_collections(state["collection_id"] or -1)
                self.draft = state["draft"]
                self.sync_controls()
                self.mark_dirty()
                self.autosave()  # копия нужна, пока работу не сохранили по-настоящему
                return
        except (ValueError, KeyError):
            pass
        AUTOSAVE().unlink(missing_ok=True)

    def save_copy(self):
        self.work_id = None
        self.name.setText((self.name.text().strip() or tr("Без названия")) + tr(" (вариант)"))
        self.save(self.draft)

    clipboard = []

    def copy(self):
        self.canvas.sync()
        self.clipboard = [dict(i.data(0)) for i in self.canvas.selected()]

    def paste(self):
        before = self.canvas.snapshot()
        for e in self.clipboard:
            x, y = e.get("pos", (0, 0))
            item = build_item({**e, "pos": [x + 15, y + 15]})
            self.canvas.attach(item, len(self.canvas.elements()))
        self.canvas.apply_flags()
        self.canvas.commit(before)

    def to_other_side(self):
        picked = self.canvas.selected()
        if not picked:
            return
        before = self.canvas.snapshot()
        other = "back" if self.canvas.side == "front" else "front"
        self.canvas.design[other] += [dict(i.data(0)) for i in picked]
        self.canvas.commit(before)
        self.status.setText(tr("Скопировано на спинку") if other == "back" else tr("Скопировано на перед"))

    def picked(self, color):
        self.set_color(color)
        self.tools.buttons()[1].click()

    def colors(self):
        try:
            return json.loads((DATA_DIR / "my_colors.json").read_text())
        except (OSError, ValueError):
            return []

    def fill_mine(self):
        while self.mine.count():
            self.mine.takeAt(0).widget().deleteLater()
        for n, c in enumerate(self.colors()):
            b = button("", lambda c=c: self.set_color(c), tip=c)
            b.setFixedSize(26, 26)
            b.setStyleSheet(f"background:{c}; border:1px solid #bbb8b2; border-radius:13px; padding:0;")
            self.mine.addWidget(b, n // 6, n % 6)

    def remember_color(self):
        colors = [self.canvas.color] + [c for c in self.colors() if c != self.canvas.color]
        (DATA_DIR / "my_colors.json").write_text(json.dumps(colors[:12]))
        self.fill_mine()

    def photo_fabric(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Фото ткани"), "",
                                              tr("Картинки (*.png *.jpg *.jpeg *.webp *.bmp)"))
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(self, tr("Ткань"), tr("Не удалось открыть картинку."))
            return
        image = image.scaled(240, 240, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.canvas.set_fabric("photo", base64.b64encode(to_png(image)).decode())

    def load_reference(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Фото для обводки"), "",
                                              tr("Картинки (*.png *.jpg *.jpeg *.webp *.bmp)"))
        image = QImage(path) if path else QImage()
        if image.isNull():
            return
        image = image.scaled(600, 700, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.canvas.set_fabric("ref", base64.b64encode(to_png(image)).decode())

    def stamps(self):
        try:
            return json.loads((DATA_DIR / "stamps.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def write_stamps(self, stamps):
        temp = DATA_DIR / "stamps.tmp"
        temp.write_text(json.dumps(stamps), encoding="utf-8")
        temp.replace(DATA_DIR / "stamps.json")

    def save_stamp(self):
        self.canvas.sync()
        picked = [dict(i.data(0)) for i in self.canvas.selected()]
        if not picked:
            QMessageBox.information(self, tr("Мои детали"), tr("Сначала выдели элементы инструментом «Выбор»."))
            return
        name, ok = QInputDialog.getText(self, tr("Мои детали"), tr("Название детали:"))
        if ok and name.strip():
            self.write_stamps({**self.stamps(), name.strip(): picked})

    def choose_stamp(self, title):
        names = sorted(self.stamps())
        if not names:
            QMessageBox.information(self, title, tr("Пока нет своих деталей."))
            return None
        name, ok = QInputDialog.getItem(self, title, tr("Деталь:"), names, 0, False)
        return name if ok else None

    def use_stamp(self):
        if not (name := self.choose_stamp(tr("Вставить"))):
            return
        self.tools.buttons()[0].click()
        before = self.canvas.snapshot()
        self.canvas.scene().clearSelection()
        for e in self.stamps()[name]:
            item = build_item(dict(e))
            self.canvas.attach(item, len(self.canvas.elements()))
            self.canvas.apply_flags()
            item.setSelected(True)
        self.canvas.commit(before)

    def delete_stamp(self):
        if name := self.choose_stamp(tr("Удалить")):
            stamps = self.stamps()
            del stamps[name]
            self.write_stamps(stamps)

    def my_prints(self):
        dialog = PrintsDialog(self)
        if dialog.exec():
            self.add_image(QImage(dialog.path))

    def mark_dirty(self, *_):
        self.dirty = True
        self.status.setText(tr("● Есть несохранённые изменения"))

    def refresh_collections(self, current=None):
        if current is None:
            current = self.collection.currentData()
        self.collection.clear()
        self.collection.addItem(tr("Без коллекции"), None)
        for row in self.db.all("SELECT id,name FROM collections ORDER BY name"):
            self.collection.addItem(row["name"], row["id"])
        self.collection.setCurrentIndex(max(0, self.collection.findData(current)))

    def open(self, work_id):
        row = self.db.one("SELECT * FROM works WHERE id=?", work_id) if work_id else None
        design = json.loads(row["data"]) if row else new_design()
        self.work_id = row["id"] if row else None
        self.draft = bool(row["draft"]) if row else True
        self.canvas.load(design)
        self.name.setText(row["name"] if row else "")
        self.notes.setPlainText(design["notes"])
        self.refresh_collections(row["collection_id"] if row else -1)
        self.sync_controls()
        self.dirty = False
        AUTOSAVE().unlink(missing_ok=True)
        self.status.setText((tr("Черновик") if self.draft else tr("Готовая работа")) if row else tr("Новый дизайн"))

    def sync_controls(self):
        self.garment.setCurrentIndex(self.garment.findData(self.canvas.design["garment"]))
        self.pattern.setCurrentIndex(self.pattern.findData(self.canvas.design["pattern"]))
        self.material.setCurrentIndex(self.material.findData(self.canvas.design.get("material", "Гладкая")))
        design = self.canvas.design
        self.sleeves.setCurrentIndex(self.sleeves.findData(design.get("sleeves", "model")))
        self.sleeves.setEnabled(design["garment"] in compose.SHOULDERS)
        for key, check in self.parts.items():
            check.setChecked(key not in design.get("off", []))
        for combo, key, default in ((self.scale_box, "pattern_scale", 1),
                                    (self.angle_box, "pattern_angle", 0)):
            combo.setCurrentIndex(combo.findData(self.canvas.design.get(key, default)))
        for b in self.sides.buttons():
            b.setChecked(b.property("side") == self.canvas.side)

    def confirm_discard(self):
        """True, если текущий дизайн можно закрыть."""
        if not self.dirty:
            return True
        box = QMessageBox(QMessageBox.Question, tr("Несохранённые изменения"),
                          tr("Сохранить текущий дизайн?"), parent=self)
        keep = box.addButton(tr("Сохранить"), QMessageBox.AcceptRole)
        drop = box.addButton(tr("Не сохранять"), QMessageBox.DestructiveRole)
        box.addButton(tr("Отмена"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is keep:
            self.save(self.draft)
            return True
        if box.clickedButton() is drop:
            AUTOSAVE().unlink(missing_ok=True)
            return True
        return False

    def new(self):
        if self.confirm_discard():
            self.open(None)

    def save(self, draft):
        # заметки и отмена холста живут отдельно, поэтому переносим их перед записью
        self.canvas.sync()
        self.canvas.design["notes"] = self.notes.toPlainText()
        name = self.name.text().strip() or tr("Без названия")
        self.work_id = self.db.save_work(self.work_id, name, draft, self.canvas.design,
                                         self.canvas.thumbnail(), self.collection.currentData())
        self.name.setText(name)
        self.draft, self.dirty = draft, False
        AUTOSAVE().unlink(missing_ok=True)
        self.status.setText(tr("Сохранено в черновики ✓") if draft else tr("Работа сохранена ✓"))
        self.saved.emit()

    def set_color(self, color):
        self.canvas.color = color
        self.canvas.recolor(color)
        self.color_button.setStyleSheet(f"border-bottom: 4px solid {color};")

    def pick_color(self):
        c = QColorDialog.getColor(QColor(self.canvas.color), self)
        if c.isValid():
            self.set_color(c.name())

    def paint(self, color):
        key = self.part.currentData()
        if key in ("color", "pattern_color"):
            if color:
                self.canvas.set_fabric(key, color)
        else:
            self.canvas.set_part(key, color)

    def pick_fabric(self):
        c = QColorDialog.getColor(QColor(self.canvas.design["color"]), self)
        if c.isValid():
            self.paint(c.name())

    def toggle_guides(self, on):
        self.canvas.sync()
        self.canvas.guides = on
        self.canvas.rebuild()

    def tech_card(self):
        dialog = TechDialog(self.canvas.design.get("tech", {}), self, self.db)
        if dialog.exec():
            before = self.canvas.snapshot()
            self.canvas.design["tech"] = dialog.values()
            self.canvas.commit(before)

    def export_tech(self):
        path, _ = QFileDialog.getSaveFileName(self, tr("Техкарта"), "techcard.pdf", "PDF (*.pdf)")
        if path:
            self.canvas.design["notes"] = self.notes.toPlainText()
            tech_pdf(path, self.canvas, self.name.text() or tr("Без названия"),
                     self.collection.currentText())

    def import_print(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Выбрать принт"), "",
                                              tr("Картинки (*.png *.jpg *.jpeg *.webp *.bmp)"))
        if not path:
            return
        image = QImage(path)
        if image.isNull():
            QMessageBox.warning(self, tr("Принт"), tr("Не удалось открыть картинку."))
            return
        if max(image.width(), image.height()) > 800:
            image = image.scaled(800, 800, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        data = to_png(image)
        folder = DATA_DIR / "prints"
        folder.mkdir(exist_ok=True)
        (folder / f"{hashlib.md5(data).hexdigest()}.png").write_bytes(data)
        self.add_image(image)

    def add_image(self, image):
        if image.isNull():
            return
        scale = 180 / max(image.width(), image.height())
        # масштаб идёт от центра картинки, поэтому позицию считаем по центру
        self.canvas.add({"type": "image", "image": base64.b64encode(to_png(image)).decode(),
                         "scale": scale,
                         "pos": [300 - image.width() / 2, 300 - image.height() / 2]})
        self.select_last()

    def export(self):
        name = "".join(c for c in self.name.text() if c.isalnum() or c in " -_").strip()
        path, _ = QFileDialog.getSaveFileName(self, tr("Экспорт"), f"{name or 'design'}.png", "PNG (*.png)")
        if path and not self.canvas.export_image().save(path, "PNG"):
            QMessageBox.warning(self, tr("Экспорт"), tr("Не удалось сохранить файл."))
