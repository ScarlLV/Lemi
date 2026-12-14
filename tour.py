"""Пошаговое обучение: подсвечивает нужное место и даёт задание."""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QRegion
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .db import DATA_DIR
from .editor import button, label
from .i18n import tr


def steps(w):
    """(вкладка окна, вкладка слева, что подсветить, заголовок, текст, проверка задания)."""
    e, c = w.editor, w.editor.canvas

    def changed_from(read):
        start = []

        def check():
            if not start:
                start.append(read())
            return read() != start[0]
        return check

    def count(kind=None):
        return lambda: sum(kind is None or i.data(0)["type"] == kind for i in c.elements())

    def place():
        return [(i.data(0)["type"], round(i.x()), round(i.y()), round(i.scale(), 2),
                 round(i.rotation())) for i in c.elements()]

    return [
        (0, 0, None, tr("Добро пожаловать в Lemi"),
         tr("Сейчас за пару минут соберём изделие и пройдём по всей программе. Подсвеченное место "
         "можно трогать. Выйти из обучения можно в любой момент."), None),
        (0, 0, e.garment, tr("1. Выбери модель"), tr("Открой список и выбери любую другую модель."),
         changed_from(lambda: c.design["garment"])),
        (0, 0, e.tabs, tr("2. Ткань и цвет"),
         tr("Здесь рукава, части модели (галочки), материал, узор и цвета. «Что красить» переключает основу, рукава, отделку и "
         "строчку. Задание: кликни по любому цвету."),
         changed_from(lambda: (c.design["color"], str(c.design.get("parts"))))),
        (0, 1, e.tabs, tr("3. Детали"),
         tr("Свой воротник, карман или пояс сам убирает тот, что нарисован на модели. Детали сами садятся на своё место и берут ткань изделия. Сверху выбираются категории. "
         "Задание: кликни по любой детали."), changed_from(count("detail"))),
        (0, 1, c, tr("4. Подгони деталь"),
         tr("Инструмент «Выбор» уже включён. Кликни деталь и передвинь её, потяни за угол рамки "
         "(размер) или за кружок (поворот). Задание: измени деталь мышью."), changed_from(place)),
        (0, 2, e.tabs, tr("5. Рисуй сам"),
         tr("Кисть, линии, формы, текст, принты с компьютера. Выбери «Кисть» или «Форма» и "
         "проведи по изделию."), changed_from(count())),
        (0, 3, e.tabs, tr("6. Слои"),
         tr("Всё, что лежит на изделии: можно поднять, скрыть, закрепить замком, скопировать "
         "на спинку."), None),
        (0, 0, e.side_bar, tr("7. Перед и спинка"),
         tr("Переключай стороны. «?» запускает это обучение заново, стрелки отменяют и "
         "возвращают. Задание: открой спинку."), lambda: c.side == "back"),
        (0, 0, e.action_bar, tr("8. Точные действия"),
         tr("Выделенное можно повернуть, отразить, поставить по центру, поднять выше или удалить."),
         None),
        (0, 0, e.work_panel, tr("9. Сохранение"),
         tr("Название, коллекция, заметки. Отсюда же мерки и цена, техкарта PDF и картинка. "
         "Задание: впиши название и нажми «Сохранить работу»."),
         lambda: e.work_id is not None and not e.dirty),
        (1, 0, w.works, tr("10. Работы"),
         tr("Все сохранённое и черновики. Двойной клик открывает. Есть избранное, теги и корзина."),
         None),
        (2, 0, w.collections, tr("11. Коллекции"),
         tr("Создай коллекцию под задумку, добавляй в неё работы и выгружай лукбук в PDF."), None),
        (3, 0, w.orders, tr("12. Заказы"),
         tr("Очередь клиентов: мерки, срок, предоплата, статус, бланк заказа. О горящих сроках "
         "программа напомнит при запуске."), None),
        (0, 0, w.sidebar, tr("Готово"),
         tr("Склад тканей, копия базы, настройки (тема, размер текста) и «Обучение» внизу слева. "
         "Горячие клавиши по F1. "
         "Удачных коллекций!"), None),
    ]


class Tour(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.window_, self.steps, self.index = window, steps(window), 0
        self.hole = QRect()
        self.card = QFrame(self)
        self.card.setObjectName("tour")
        self.card.setFixedWidth(330)
        box = QVBoxLayout(self.card)
        self.title, self.text = label("", "title"), QLabel()
        self.title.setWordWrap(True)
        self.text.setWordWrap(True)
        self.done, self.count = label("", "muted"), label("", "muted")
        for widget in (self.title, self.text, self.done, self.count):
            box.addWidget(widget)
        row = QHBoxLayout()
        row.addWidget(button(tr("Выйти"), self.finish))
        row.addStretch()
        self.back = button(tr("Назад"), lambda: self.go(self.index - 1))
        self.next = button(tr("Далее"), self.forward, "primary")
        row.addWidget(self.back)
        row.addWidget(self.next)
        box.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(250)
        self.show()
        self.go(0)

    def go(self, index):
        self.index = index
        page, tab, _, title, text, self.check = self.steps[index]
        w = self.window_
        if w.stack.currentIndex() != page:
            w.show_page(page)
        w.editor.tabs.setCurrentIndex(tab)
        if index == 4:
            w.editor.tools.buttons()[0].click()
        self.title.setText(title)
        self.text.setText(text)
        self.count.setText(tr('Шаг {} из {}').format(index + 1, len(self.steps)))
        self.back.setVisible(index > 0)
        self.next.setText(tr("Закончить") if index == len(self.steps) - 1 else tr("Далее"))
        self.done.setText("")
        if self.check:
            self.check()  # запоминает исходное состояние
        QTimer.singleShot(0, self.tick)

    def tick(self):
        if not self.isVisible():
            return
        if self.check:
            ok = self.check()
            self.done.setText(tr("✓ Получилось, жми «Далее»") if ok else tr("Задание можно пропустить кнопкой «Далее»"))
        self.layout_over()

    def layout_over(self):
        self.setGeometry(self.window_.rect())
        target = self.steps[self.index][2]
        self.hole = QRect()
        if target is not None:
            corner = target.mapTo(self.window_, QPoint(0, 0))
            self.hole = QRect(corner, target.size()).intersected(self.rect())
        self.card.adjustSize()
        self.card.move(*self.card_spot())
        # в подсвеченной области клики проходят к программе
        region = QRegion(self.rect()).subtracted(QRegion(self.hole))
        self.setMask(region.united(QRegion(self.card.geometry())))
        self.raise_()
        self.update()

    def card_spot(self):
        area, hole, card = self.rect(), self.hole, self.card
        cw, ch = card.width(), card.height()
        if hole.isEmpty():
            return (area.width() - cw) // 2, (area.height() - ch) // 2
        top = max(12, min(hole.top(), area.height() - ch - 12))
        if hole.right() < area.width() // 2:  # слева панель: лист оставляем открытым
            return area.width() - cw - 12, top
        if hole.right() + cw + 24 < area.width():
            return hole.right() + 12, top
        if hole.left() - cw - 24 > 0:
            return hole.left() - cw - 12, top
        return area.width() - cw - 16, area.height() - ch - 16

    def paintEvent(self, _):
        p = QPainter(self)
        for rect in QRegion(self.rect()).subtracted(QRegion(self.hole)):
            p.fillRect(rect, QColor(20, 20, 20, 150))
        if not self.hole.isEmpty():
            p.setPen(QPen(QColor("#ffffff"), 3))
            p.drawRect(self.hole.adjusted(-2, -2, 1, 1))

    def forward(self):
        if self.index == len(self.steps) - 1:
            self.finish()
        else:
            self.go(self.index + 1)

    def finish(self):
        self.timer.stop()
        (DATA_DIR / "tour_done").touch()
        self.window_.tour = None
        self.hide()
        self.deleteLater()


def start_tour(window):
    if getattr(window, "tour", None) is None:
        window.tour = Tour(window)


def first_run(window):
    if not (DATA_DIR / "tour_done").exists():
        start_tour(window)
