"""Управление мышью: ручки размера и поворота, прилипание к центру, перемещение по листу."""
import math

from PySide6.QtCore import QLineF, QPointF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QGraphicsView

from .canvas import Canvas

HANDLE = 6  # половина стороны квадратной ручки, в пикселях экрана
CENTER_X = 300


class StudioCanvas(Canvas):
    def __init__(self):
        self.grab = self.panning = None
        self.snapped = False
        super().__init__()
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)

    # --- ручки выделенного элемента (координаты экрана) ---
    def target(self):
        if self.tool != "select":
            return None
        items = self.selected()
        return items[0] if len(items) == 1 else None

    def handles(self, item):
        rect = item.boundingRect()
        corners = [self.mapFromScene(item.mapToScene(p)) for p in
                   (rect.topLeft(), rect.topRight(), rect.bottomRight(), rect.bottomLeft())]
        top = (QPointF(corners[0]) + QPointF(corners[1])) / 2
        middle = self.center_of(item)
        away = QLineF(middle, top)
        if away.length() < 1:
            away = QLineF(middle, middle + QPointF(0, -1))
        away.setLength(away.length() + 28)
        return corners, away.p2()

    def center_of(self, item):
        return QPointF(self.mapFromScene(item.mapToScene(item.transformOriginPoint())))

    def drawForeground(self, painter, rect):
        item = self.target()
        if self.snapped:
            painter.setPen(QPen(QColor("#8c2f2f"), 0, Qt.DashLine))
            painter.drawLine(QPointF(CENTER_X, 0), QPointF(CENTER_X, 700))
        if item is None:
            return
        corners, knob = self.handles(item)
        painter.save()
        painter.resetTransform()
        painter.setPen(QPen(QColor("#1c1c1c"), 1))
        painter.drawPolygon(corners)
        painter.drawLine((QPointF(corners[0]) + QPointF(corners[1])) / 2, knob)
        painter.setBrush(QColor("#ffffff"))
        for p in corners:
            painter.drawRect(p.x() - HANDLE, p.y() - HANDLE, HANDLE * 2, HANDLE * 2)
        painter.drawEllipse(knob, HANDLE + 1, HANDLE + 1)
        painter.restore()

    def mousePressEvent(self, ev):
        if ev.button() == Qt.MiddleButton:
            self.panning = ev.position()
            return
        item = self.target()
        if item is not None and ev.button() == Qt.LeftButton:
            corners, knob = self.handles(item)
            pos, middle = ev.position(), self.center_of(item)
            mode = None
            if QLineF(pos, knob).length() <= HANDLE + 5:
                mode = "rotate"
            elif any(QLineF(pos, QPointF(p)).length() <= HANDLE + 4 for p in corners):
                mode = "scale"
            if mode:
                line = QLineF(middle, pos)
                self.grab = (mode, item, self.snapshot(), max(line.length(), 1), line.angle(),
                             item.scale(), item.rotation())
                return
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self.panning is not None:
            delta = ev.position() - self.panning
            self.panning = ev.position()
            for bar, step in ((self.horizontalScrollBar(), delta.x()),
                              (self.verticalScrollBar(), delta.y())):
                bar.setValue(bar.value() - int(step))
            return
        if self.grab:
            mode, item, _, length, angle, scale, rotation = self.grab
            line = QLineF(self.center_of(item), ev.position())
            if mode == "scale":
                item.setScale(max(0.05, min(20, scale * line.length() / length)))
            else:
                value = rotation + angle - line.angle()
                if ev.modifiers() & Qt.ShiftModifier:
                    value = round(value / 15) * 15
                item.setRotation(value)
            self.viewport().update()
            return
        super().mouseMoveEvent(ev)
        if self.tool == "select" and ev.buttons() & Qt.LeftButton:
            self.snap()

    def snap(self):
        """Один перетаскиваемый элемент прилипает центром к оси изделия."""
        item = self.target()
        self.snapped = False
        if item is not None:
            off = CENTER_X - item.mapToScene(item.boundingRect().center()).x()
            if math.fabs(off) < 6:
                item.moveBy(off, 0)
                self.snapped = True
        self.viewport().update()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.MiddleButton:
            self.panning = None
            return
        if self.grab and ev.button() == Qt.LeftButton:
            before, self.grab = self.grab[2], None
            self.commit(before)
            return
        super().mouseReleaseEvent(ev)
        self.snapped = False
        self.viewport().update()

    def wheelEvent(self, ev):
        zoom = min(5.0, max(0.5, self.zoom * (1.15 if ev.angleDelta().y() > 0 else 1 / 1.15)))
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.scale(zoom / self.zoom, zoom / self.zoom)
        self.zoom = zoom
        self.setTransformationAnchor(QGraphicsView.AnchorViewCenter)
