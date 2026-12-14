"""Отрисовка детали: ткань изделия, тень, строчка, металл."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QGraphicsPathItem

from . import details, garments

DECOR = "#6e2531"


def layers_of(e):
    out = details.Layers()
    if e["name"] in details.DETAILS:
        details.DETAILS[e["name"]][2](out, e.get("fit", {}))
    return out


def outline(e):
    """Общий контур: по нему деталь выбирают мышью."""
    total = QPainterPath()
    total.setFillRule(Qt.WindingFill)
    for role, path in layers_of(e):
        if role not in ("stitch", "line"):
            total.addPath(path)
    if total.isEmpty():  # деталь из одних строчек
        for _, path in layers_of(e):
            total.addRect(path.boundingRect())
    return total


def paint(parent, e, design):
    chosen = e.get("color")
    base = QColor(chosen or design["color"])
    if not chosen:  # чуть отличаем от ткани изделия, чтобы деталь читалась
        base = base.darker(108) if base.lightness() > 70 else base.lighter(135)
    pattern = "Однотон" if chosen else design["pattern"]
    cloth = garments.fabric(base.name(), pattern, design["pattern_color"],
                            design.get("material", "Гладкая"))
    dark_cloth = base.lightness() < 100
    ink = QColor(255, 255, 255, 150) if dark_cloth else QColor(25, 25, 25, 170)
    edge = QPen(QColor(15, 15, 15, 210), 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    solid = QColor(chosen or DECOR)
    metal = QColor(chosen or "#b9b9b6")

    def item(path, pen=None, brush=None):
        child = QGraphicsPathItem(path, parent)
        child.setPen(pen or QPen(Qt.NoPen))
        child.setBrush(brush or QBrush(Qt.NoBrush))
        child.setAcceptedMouseButtons(Qt.NoButton)

    def sheen(path, strength):
        box = path.boundingRect()
        light = QLinearGradient(box.topLeft(), box.bottomRight())
        light.setColorAt(0, QColor(255, 255, 255, strength))
        light.setColorAt(0.5, QColor(255, 255, 255, 0))
        light.setColorAt(1, QColor(0, 0, 0, strength))
        item(path, brush=QBrush(light))

    for role, path in layers_of(e):
        if role in ("cloth", "solid", "metal"):
            item(path.translated(1.2, 2.4), brush=QBrush(QColor(0, 0, 0, 45)))
        if role == "cloth":
            item(path, edge, cloth)
            sheen(path, 40)
        elif role == "solid":
            item(path, edge, QBrush(solid))
            sheen(path, 55)
        elif role == "metal":
            item(path, QPen(metal.darker(220), 0.9), QBrush(metal))
            sheen(path, 140)
        elif role == "inner":
            item(path, edge, QBrush(QColor(design["color"]).darker(165)))
        elif role == "dark":
            item(path, brush=QBrush(QColor(20, 20, 20, 220)))
        elif role == "stitch":
            item(path, QPen(ink, 0.9, Qt.DashLine))
        else:
            item(path, QPen(ink, 1.1, Qt.SolidLine, Qt.RoundCap))
