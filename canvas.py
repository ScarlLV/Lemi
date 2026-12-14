"""Холст редактора: инструменты, элементы принта, отмена и повтор."""
import json

from PySide6.QtCore import QBuffer, QByteArray, QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QTransform)
from PySide6.QtWidgets import (QGraphicsEllipseItem, QGraphicsItem, QGraphicsLineItem,
                               QGraphicsPathItem, QGraphicsPixmapItem, QGraphicsRectItem,
                               QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsView,
                               QInputDialog)

from . import compose, garments, painting
from .i18n import tr

SIDES = ("front", "back")


def new_design(garment="Футболка"):
    return {"garment": garment, "color": "#ffffff", "pattern": "Однотон",
            "material": "Гладкая", "pattern_color": "#3a3a3a", "parts": {}, "tech": {}, "notes": "", "front": [], "back": []}


def to_png(image):
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QBuffer.WriteOnly)
    image.save(buf, "PNG")
    return bytes(data)


def build_item(e):
    kind, color, width = e["type"], QColor(e.get("color", "#000")), e.get("width", 4)
    pen = QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if e.get("dash"):
        pen.setStyle(Qt.DashLine)
    fill = color if e.get("filled") else Qt.NoBrush
    if kind in ("path", "shape"):
        points = [QPointF(*p) for p in e["points"]]
        path = QPainterPath(points[0])
        # сглаживание: кривая идёт через середины отрезков
        for a, b in zip(points[1:], points[2:]):
            path.quadTo(a, (a + b) / 2)
        path.lineTo(points[-1])
        if kind == "shape":
            path.closeSubpath()
        item = QGraphicsPathItem(path)
        item.setPen(pen)
        if kind == "shape":
            item.setBrush(fill)
    elif kind == "line":
        item = QGraphicsLineItem(*e["geom"])
        item.setPen(pen)
    elif kind in ("rect", "ellipse"):
        cls = QGraphicsRectItem if kind == "rect" else QGraphicsEllipseItem
        item = cls(QRectF(*e["geom"]))
        item.setPen(pen)
        item.setBrush(fill)
    elif kind == "detail":
        item = QGraphicsPathItem(painting.outline(e))
        item.setPen(QPen(Qt.NoPen))
        if e.get("free"):  # воротники и воланы выходят за контур изделия
            item.setData(2, "note")
    elif kind == "note":
        x1, y1, x2, y2 = e["geom"]
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        path.addEllipse(QPointF(x1, y1), 4, 4)
        path.moveTo(x1, y1)
        path.lineTo(x2, y2)
        font = QFont("Arial")
        font.setPixelSize(15)
        width = QFontMetricsF(font).horizontalAdvance(e["text"])
        left = x2 - width if x2 < x1 else x2
        # подпись не должна вылезать за край листа
        path.addText(max(4, min(left, 596 - width)), max(18, y2 - 5), font, e["text"])
        item = QGraphicsPathItem(path)
        item.setPen(QPen(QColor("#8c2f2f"), 0.8))
        item.setBrush(QColor("#8c2f2f"))
        item.setData(2, "note")
    elif kind == "text":
        item = QGraphicsSimpleTextItem(e["text"])
        font = QFont(e.get("font", "Arial"))
        font.setPixelSize(e.get("size", 36))
        font.setBold(True)
        item.setFont(font)
        item.setBrush(color)
    else:
        image = QImage.fromData(QByteArray.fromBase64(e["image"].encode()))
        item = QGraphicsPixmapItem(QPixmap.fromImage(image))
        item.setTransformationMode(Qt.SmoothTransformation)
    item.setData(0, e)
    item.setPos(*e.get("pos", (0, 0)))
    item.setTransformOriginPoint(item.boundingRect().center())
    item.setRotation(e.get("rot", 0))
    item.setScale(e.get("scale", 1))
    item.setOpacity(e.get("opacity", 1))
    if e.get("flip"):
        cx = item.boundingRect().center().x()
        item.setTransform(QTransform().translate(cx, 0).scale(-1, 1).translate(-cx, 0))
    if e.get("hidden"):
        item.setVisible(False)
    return item


class Canvas(QGraphicsView):
    changed = Signal()
    layers_changed = Signal()
    picked = Signal(str)

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(0, 0, 600, 700))
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.tool, self.color, self.width, self.filled = "select", "#1c1c1c", 4, True
        self.mirror, self.dash = False, False
        self.font_name = "Arial"
        self.guides = False
        self.zoom, self.side, self.base = 1.0, "front", None
        self.start = self.temp = None
        self.load(new_design())

    # --- состояние ---
    def load(self, design):
        self.design = design
        self.side = "front"
        self.undo_stack, self.redo_stack = [], []
        self.rebuild()

    def rebuild(self):
        d = self.design
        self.scene().clear()
        self.temp = self.start = None
        self.draw_garment()
        for z, element in enumerate(d[self.side]):
            self.attach(build_item(element), z)
        self.apply_flags()
        self.layers_changed.emit()

    def deco(self, path, z, pen=None, brush=None, parent=None):
        """Часть эскиза: не выбирается и не перехватывает мышь."""
        item = QGraphicsPathItem(path, parent or self.base)
        item.setPen(pen or QPen(Qt.NoPen))
        item.setBrush(brush or QBrush(Qt.NoBrush))
        item.setZValue(z)
        item.setAcceptedMouseButtons(Qt.NoButton)
        return item

    def draw_garment(self):
        d = self.design
        g = compose.pieces(d, self.side)
        self.auto = compose.auto_off(d[self.side])
        colors = d.get("parts", {})
        base_color = QColor(d["color"])

        turn = QTransform().rotate(d.get("pattern_angle", 0))
        turn.scale(d.get("pattern_scale", 1), d.get("pattern_scale", 1))
        photo = QImage.fromData(QByteArray.fromBase64(d.get("photo", "").encode()))

        def cloth(color, pattern=d["pattern"], own=False):
            if not photo.isNull() and not own:
                brush = QBrush(photo)
            else:
                brush = garments.fabric(color, pattern, d["pattern_color"],
                                        d.get("material", "Гладкая"))
            brush.setTransform(turn)
            return brush

        dark = base_color.lightness() < 90
        ink = QColor(255, 255, 255, 120) if dark else QColor(20, 20, 20, 190)
        edge = QPen(QColor("#1d1d1d"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        silhouette = g["body"]
        for path in g["sleeves"] + g["trim"]:
            silhouette = silhouette.united(path)
        if g["inner"]:
            silhouette = silhouette.united(g["inner"])
        self.base = QGraphicsPathItem(silhouette.simplified())
        self.base.setPen(QPen(Qt.NoPen))
        self.base.setFlag(QGraphicsItem.ItemClipsChildrenToShape)
        self.base.setAcceptedMouseButtons(Qt.NoButton)
        self.scene().addItem(self.base)
        self.overlay = QGraphicsRectItem()  # выноски не обрезаются по контуру изделия
        self.overlay.setFlag(QGraphicsItem.ItemHasNoContents)
        self.overlay.setZValue(1)
        self.scene().addItem(self.overlay)

        if g["inner"]:
            self.deco(g["inner"], -40, edge, QBrush(base_color.darker(150)))
        for path in g["sleeves"]:
            self.deco(path, -30, edge, cloth(colors.get("sleeves") or d["color"], own=bool(colors.get("sleeves"))))
        self.deco(g["body"], -20, edge, cloth(d["color"]))
        trim = colors.get("trim") or base_color.darker(108).name()
        for path in g["trim"]:
            self.deco(path, -10, edge, cloth(trim, "Однотон", own=True))
        if colors.get("ombre"):
            area = g["body"]
            for path in g["sleeves"]:
                area = area.united(path)
            bounds = area.boundingRect()
            fade = QLinearGradient(0, bounds.top(), 0, bounds.bottom())
            tone = QColor(colors["ombre"])
            clear = QColor(tone)
            clear.setAlpha(0)
            fade.setColorAt(0.3, clear)
            fade.setColorAt(1, tone)
            self.deco(area, -15, brush=QBrush(fade))
        for path in g["hole"]:
            self.deco(path, -5, edge, QBrush(QColor(trim).darker(165)))

        # объём: затемнение по краям и мягкие складки поверх принтов
        rect = silhouette.boundingRect()
        shade = QLinearGradient(rect.left(), 0, rect.right(), 0)
        for pos, color in () if d["garment"] == garments.BLANK or g.get("flat") else ((0, (0, 0, 0, 60)), (0.22, (0, 0, 0, 0)), (0.45, (255, 255, 255, 28)),
                           (0.75, (0, 0, 0, 0)), (1, (0, 0, 0, 70))):
            shade.setColorAt(pos, QColor(*color))
        if d["garment"] != garments.BLANK and not g.get("flat"):
            self.deco(silhouette, 950, brush=QBrush(shade))
        for width, alpha in ((9, 14), (3, 30)):
            pen = QPen(QColor(0, 0, 0, alpha), width, Qt.SolidLine, Qt.RoundCap)
            for path in g["fold"]:
                self.deco(path, 960, pen)
        for path in g["line"]:
            self.deco(path, 1000, QPen(ink, 1.4))
        thread = QColor(colors["stitch"]) if colors.get("stitch") else ink
        for path in g["stitch"]:
            self.deco(path, 1001, QPen(thread, 1.2, Qt.DashLine))
        for path in g["zip"]:
            self.deco(path, 1002, QPen(ink, 9, Qt.CustomDashLine))
            teeth = QPen(ink, 9, Qt.SolidLine, Qt.FlatCap)
            teeth.setDashPattern([0.2, 0.35])
            self.deco(path, 1003, teeth)
        for x, y in g["buttons"]:
            button = QPainterPath()
            button.addEllipse(QPointF(x, y), 6.5, 6.5)
            self.deco(button, 1004, edge, QBrush(QColor(trim).darker(130)))
            holes = QPainterPath()
            for hx in (-2, 2):
                holes.addEllipse(QPointF(x + hx, y), 1, 1)
            self.deco(holes, 1005, brush=QBrush(QColor("#111111")))
        if d.get("ref"):
            ref = QImage.fromData(QByteArray.fromBase64(d["ref"].encode()))
            item = QGraphicsPixmapItem(QPixmap.fromImage(ref))
            item.setTransformationMode(Qt.SmoothTransformation)
            item.setPos((600 - ref.width()) / 2, (700 - ref.height()) / 2)
            item.setOpacity(0.35)
            item.setZValue(0.5)
            item.setAcceptedMouseButtons(Qt.NoButton)
            item.setData(1, "guide")
            self.scene().addItem(item)
        if self.guides:
            grid = QPainterPath()
            for x in range(50, 600, 50):
                grid.moveTo(x, 0)
                grid.lineTo(x, 700)
            for y in range(50, 700, 50):
                grid.moveTo(0, y)
                grid.lineTo(600, y)
            item = QGraphicsPathItem(grid)
            item.setPen(QPen(QColor(0, 0, 0, 25), 0))
            item.setZValue(2000)
            item.setAcceptedMouseButtons(Qt.NoButton)
            item.setData(1, "guide")
            self.scene().addItem(item)
            axis = QGraphicsLineItem(300, 0, 300, 700)
            axis.setPen(QPen(QColor(140, 47, 47, 120), 0, Qt.DashLine))
            axis.setZValue(2001)
            axis.setAcceptedMouseButtons(Qt.NoButton)
            axis.setData(1, "guide")
            self.scene().addItem(axis)

    def set_part(self, part, color):
        if part == "color":
            return self.set_fabric("color", color)
        before = self.snapshot()
        self.design["parts"] = {**self.design.get("parts", {}), part: color}
        self.rebuild()
        self.commit(before)

    def keyPressEvent(self, ev):
        step = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(ev.key())
        if step and self.selected():
            before = self.snapshot()
            k = 10 if ev.modifiers() & Qt.ShiftModifier else 1
            for item in self.selected():
                item.moveBy(step[0] * k, step[1] * k)
            self.commit(before)
        else:
            super().keyPressEvent(ev)

    def attach(self, item, z):
        item.setParentItem(self.overlay if item.data(2) == "note" else self.base)
        item.setZValue(z)
        e = item.data(0)
        if e and e["type"] == "detail":
            painting.paint(item, e, self.design)

    def elements(self):
        children = self.base.childItems() + self.overlay.childItems()
        return sorted((i for i in children if i.data(0)), key=lambda i: i.zValue())

    def sync(self):
        result = []
        for z, item in enumerate(self.elements()):
            item.setZValue(z)
            e = dict(item.data(0))
            e.update(pos=[item.pos().x(), item.pos().y()], rot=item.rotation(),
                     scale=item.scale(), opacity=item.opacity())
            item.setData(0, e)
            result.append(e)
        self.design[self.side] = result

    def snapshot(self):
        self.sync()
        return json.dumps(self.design)

    def commit(self, before):
        """Записывает шаг отмены, если дизайн реально изменился."""
        if self.snapshot() != before:
            if compose.auto_off(self.design[self.side]) != self.auto:
                self.refresh_garment()
            self.undo_stack = self.undo_stack[-49:] + [before]
            self.redo_stack.clear()
            self.changed.emit()
            self.layers_changed.emit()

    def refresh_garment(self):
        """Перерисовывает модель, сохраняя выделение."""
        chosen = [i.data(0) for i in self.selected()]
        self.rebuild()
        for item in self.elements():
            item.setSelected(item.data(0) in chosen)

    def _step(self, source, target):
        if source:
            target.append(self.snapshot())
            self.design = json.loads(source.pop())
            self.rebuild()
            self.changed.emit()

    def undo(self):
        self._step(self.undo_stack, self.redo_stack)

    def redo(self):
        self._step(self.redo_stack, self.undo_stack)

    def set_side(self, side):
        self.sync()
        self.side = side
        self.rebuild()

    def set_fabric(self, key, value):
        before = self.snapshot()
        self.design[key] = value
        self.rebuild()
        self.commit(before)

    # --- действия ---
    def set_tool(self, tool):
        self.tool = tool
        self.setDragMode(QGraphicsView.RubberBandDrag if tool == "select" else QGraphicsView.NoDrag)
        self.setCursor(Qt.ArrowCursor if tool == "select" else Qt.CrossCursor)
        self.apply_flags()

    def apply_flags(self):
        for item in self.elements():
            on = self.tool == "select" and not item.data(0).get("locked")
            item.setFlag(QGraphicsItem.ItemIsSelectable, on)
            item.setFlag(QGraphicsItem.ItemIsMovable, on)

    def add(self, element):
        before = self.snapshot()
        for e in self.variants(element):
            self.attach(build_item(e), len(self.elements()))
        self.apply_flags()
        self.commit(before)

    def variants(self, e):
        """Элемент и, если включено «Зеркало», его отражение от центра."""
        if not self.mirror or e["type"] in ("text", "image", "note"):
            return [e]
        twin = dict(e)
        if "points" in e:
            twin["points"] = [[600 - x, y] for x, y in e["points"]]
        elif e["type"] == "line":
            x1, y1, x2, y2 = e["geom"]
            twin["geom"] = [600 - x1, y1, 600 - x2, y2]
        elif "geom" in e:
            x, y, w, h = e["geom"]
            twin["geom"] = [600 - x - w, y, w, h]
        else:
            x, y = e["pos"]
            if abs(x - 300) < 5:
                return [e]
            twin["pos"] = [600 - x, y]
        return [e, twin]

    def replace(self, item, **changes):
        """Пересоздаёт элемент с новыми свойствами, сохраняя положение и слой."""
        e = dict(item.data(0))
        e.update(pos=[item.x(), item.y()], rot=item.rotation(), scale=item.scale(),
                 opacity=item.opacity())
        e.update(changes)
        clone = build_item(e)
        self.attach(clone, item.zValue())
        self.scene().removeItem(item)
        self.apply_flags()
        clone.setSelected(True)

    def recolor(self, color):
        before = self.snapshot()
        for item in self.selected():
            if item.data(0)["type"] != "image":
                self.replace(item, color=color)
        self.commit(before)

    def mouseDoubleClickEvent(self, ev):
        item = self.element_at(ev.position().toPoint())
        if self.tool != "select" or not item or item.data(0)["type"] != "text":
            return super().mouseDoubleClickEvent(ev)
        text, ok = QInputDialog.getText(self, tr("Текст"), tr("Надпись:"), text=item.data(0)["text"])
        if ok and text.strip():
            before = self.snapshot()
            self.replace(item, text=text.strip())
            self.commit(before)

    def add_placed(self, elements):
        """Ставит готовые детали на свои места и выделяет их."""
        before = self.snapshot()
        self.scene().clearSelection()
        for e in elements:
            item = build_item(e)
            self.attach(item, len(self.elements()))
            self.apply_flags()
            item.setSelected(True)
        self.commit(before)

    def selected(self):
        return [i for i in self.elements() if i.isSelected()]

    def transform(self, action):
        before = self.snapshot()
        for n, item in enumerate(self.selected()):
            if action == "bigger":
                item.setScale(item.scale() * 1.1)
            elif action == "smaller":
                item.setScale(item.scale() / 1.1)
            elif action in ("left", "right"):
                item.setRotation(item.rotation() + (15 if action == "right" else -15))
            elif action == "fade":
                item.setOpacity(item.opacity() - 0.25 if item.opacity() > 0.3 else 1)
            elif action == "flip" and item.data(0)["type"] != "note":
                e = dict(item.data(0))
                e.update(pos=[item.x(), item.y()], rot=-item.rotation(), scale=item.scale(),
                         opacity=item.opacity(), flip=not e.get("flip"))
                clone = build_item(e)
                self.attach(clone, item.zValue())
                self.scene().removeItem(item)
                self.apply_flags()
                clone.setSelected(True)
            elif action == "center":
                middle = item.mapRectToParent(item.boundingRect()).center().x()
                item.moveBy(300 - middle, 0)
            elif action == "front":
                item.setZValue(900 + n)
            elif action == "back":
                item.setZValue(-900 + n)
            elif action == "copy":
                e = dict(item.data(0))
                e["pos"] = [item.pos().x() + 20, item.pos().y() + 20]
                item.setSelected(False)
                clone = build_item(e)
                self.attach(clone, len(self.elements()))
                self.apply_flags()
                clone.setSelected(True)
            elif action == "delete":
                self.scene().removeItem(item)
        self.commit(before)

    # --- мышь ---
    def element_at(self, pos):
        hits = (i if i.data(0) else i.parentItem() for i in self.items(pos))
        return next((i for i in hits
                     if i and i.data(0) and not i.data(0).get("locked")), None)

    def erase(self, pos):
        if item := self.element_at(pos):
            self.scene().removeItem(item)

    def shape(self, end):
        a, b = self.start, end
        e = {"type": self.tool, "color": self.color, "width": self.width, "filled": self.filled,
             "dash": self.dash}
        if self.tool == "note":
            e["type"], e["text"] = "note", "…"
        if self.tool in ("line", "note"):
            e["geom"] = [a.x(), a.y(), b.x(), b.y()]
        else:
            r = QRectF(a, b).normalized()
            e["geom"] = [r.x(), r.y(), r.width(), r.height()]
        return e

    def stroke(self):
        return {"type": "shape" if self.tool == "shape" else "path", "filled": self.filled,
                "points": list(self.points), "color": self.color,
                "width": self.width, "dash": self.dash}

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        self.before = self.snapshot()
        pos = self.mapToScene(ev.position().toPoint())
        if self.tool == "pick":
            x, y = int(pos.x()), int(pos.y())
            image = self.render_image(1)
            if image.rect().contains(x, y) and image.pixelColor(x, y).alpha():
                self.picked.emit(image.pixelColor(x, y).name())
        elif self.tool == "select":
            super().mousePressEvent(ev)
        elif self.tool == "erase":
            self.start = pos
            self.erase(ev.position().toPoint())
        elif self.tool == "text":
            text, ok = QInputDialog.getText(self, tr("Текст"), tr("Надпись на изделии:"))
            if ok and text.strip():
                self.add({"type": "text", "text": text.strip(), "color": self.color,
                          "size": max(20, self.width * 5), "font": self.font_name, "pos": [pos.x(), pos.y()]})
        else:
            self.start = pos
            if self.tool in ("brush", "shape"):
                self.points = [[pos.x(), pos.y()]]

    def mouseMoveEvent(self, ev):
        if self.tool == "select":
            super().mouseMoveEvent(ev)
            return
        if self.start is None:
            return
        if self.tool == "erase":
            self.erase(ev.position().toPoint())
            return
        pos = self.mapToScene(ev.position().toPoint())
        if self.temp:
            self.scene().removeItem(self.temp)
        if self.tool in ("brush", "shape"):
            if QLineF(QPointF(*self.points[-1]), pos).length() > 1.5:
                self.points.append([pos.x(), pos.y()])
            e = self.stroke()
        else:
            e = self.shape(pos)
        self.temp = build_item(e)
        self.temp.setData(0, None)
        self.attach(self.temp, 999)
        self.pending = e

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        if self.tool == "select":
            super().mouseReleaseEvent(ev)
        elif self.tool == "text":
            return  # шаг отмены уже записан в add()
        elif self.start is not None and self.tool != "erase":
            if self.temp:
                self.scene().removeItem(self.temp)
            element = self.pending if self.temp else None
            if self.tool in ("brush", "shape"):
                element = self.stroke()
            if element and self.tool == "note":
                number = 1 + sum(e["type"] == "note" for s in SIDES for e in self.design[s])
                text, ok = QInputDialog.getText(self, tr("Выноска"), tr("Пометка для швеи:"))
                element = {**element, "text": f"{number}. {text.strip()}"} if ok and text.strip() else None
            if element:
                for e in self.variants(element):
                    self.attach(build_item(e), len(self.elements()))
        self.temp = self.start = None
        self.apply_flags()
        self.commit(self.before)

    # --- вид и экспорт ---
    def fit(self):
        self.resetTransform()
        self.fitInView(self.sceneRect(), Qt.KeepAspectRatio)
        self.scale(self.zoom, self.zoom)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.fit()

    def wheelEvent(self, ev):
        self.zoom = min(4.0, max(0.5, self.zoom * (1.1 if ev.angleDelta().y() > 0 else 1 / 1.1)))
        self.fit()

    def render_image(self, scale=1.0):
        self.scene().clearSelection()
        guides = [i for i in self.scene().items() if i.data(1) == "guide" and i.isVisible()]
        for item in guides:
            item.hide()
        image = QImage(int(600 * scale), int(700 * scale), QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.scene().render(p, QRectF(image.rect()), self.sceneRect())
        p.end()
        for item in guides:
            item.show()
        return image

    def export_image(self):
        """Перед и спинка на одном листе в двойном разрешении."""
        current = self.side
        sheet = QImage(2400, 1400, QImage.Format_ARGB32)
        sheet.fill(QColor("#ffffff"))
        p = QPainter(sheet)
        for n, side in enumerate(SIDES):
            self.set_side(side)
            p.drawImage(n * 1200, 0, self.render_image(2))
        p.end()
        self.set_side(current)
        return sheet

    def thumbnail(self):
        current = self.side
        self.set_side("front")
        image = self.render_image(1.0)
        self.set_side(current)
        return to_png(image)
