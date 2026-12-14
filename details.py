"""Детали одежды: слои (ткань, строчка, металл, декор) и посадка на конкретное изделие.

Деталь рисуется вокруг (0, 0). fit: w - ширина, h - длина, neck - (сдвиг плеча по x, по y).
"""
import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath, QTransform

from .garments import parse

DETAILS = {}  # имя -> (категория, место, функция)


class Layers(list):
    """Список (роль, контур). Роли: cloth, inner, stitch, line, metal, dark, solid."""

    def add(self, role, path):
        self.append((role, parse(path) if isinstance(path, str) else path))
        return self[-1][1]

    def both(self, role, path):
        right = self.add(role, path)
        self.add(role, QTransform.fromScale(-1, 1).map(right))


def detail(name, category, slot):
    def register(function):
        DETAILS[name] = (category, slot, function)
        return function
    return register


def rect(x, y, w, h, r=0):
    path = QPainterPath()
    path.addRoundedRect(QRectF(x, y, w, h), r, r)
    return path


def circle(x, y, r):
    path = QPainterPath()
    path.addEllipse(QPointF(x, y), r, r)
    return path


def polygon(points):
    path = QPainterPath(QPointF(*points[0]))
    for p in points[1:]:
        path.lineTo(*p)
    path.closeSubpath()
    return path


def inset(path, gap=4):
    """Уменьшенная копия контура: отстрочка по краю."""
    box = path.boundingRect()
    c = box.center()
    sx = max(0.1, 1 - 2 * gap / max(box.width(), 1))
    sy = max(0.1, 1 - 2 * gap / max(box.height(), 1))
    return QTransform().translate(c.x(), c.y()).scale(sx, sy).translate(-c.x(), -c.y()).map(path)


def patch(out, path, gap=4):
    shape = out.add("cloth", path)
    out.add("stitch", inset(shape, gap))


def button_at(out, x, y, r=7):
    out.add("metal", circle(x, y, r))
    out.add("line", circle(x, y, r * 0.62))
    for dx in (-r * 0.25, r * 0.25):
        out.add("dark", circle(x + dx, y, r * 0.13))


# ---------- воротники: строятся по горловине изделия ----------
def neck_curve(fit, grow=0.0):
    """Край горловины: полуширина, высота плеча и глубина."""
    sx, up, depth = fit.get("neck", (48, -38, 0))
    return sx + grow, up, depth + grow


def band(out, fit, width):
    w, up, d = neck_curve(fit)
    path = (f"M{-w} {up} C{-w} {up * .35} {-w * .6} {d} 0 {d} C{w * .6} {d} {w} {up * .35} {w} {up} "
            f"L{w + width} {up + 4} C{w + width} {up * .2} {w * .7} {d + width} 0 {d + width} "
            f"C{-w * .7} {d + width} {-w - width} {up * .2} {-w - width} {up + 4} Z")
    out.add("cloth", path)
    return w, up, d


@detail("Круглый ворот", "Воротники", "neck")
def collar_round(out, fit):
    w, up, d = band(out, fit, 13)
    for x in range(-int(w) + 6, int(w) - 3, 6):
        t = x / w
        y = d - (d - up * .55) * t * t
        out.add("line", f"M{x} {y + 2} L{x * 1.08} {y + 11}")


@detail("Широкий кант", "Воротники", "neck")
def collar_wide(out, fit):
    w, up, d = band(out, fit, 24)
    out.add("stitch", f"M{-w - 12} {up + 6} C{-w - 8} {d * .5} {-w * .6} {d + 12} 0 {d + 12} "
                      f"C{w * .6} {d + 12} {w + 8} {d * .5} {w + 12} {up + 6}")


def pointed(out, fit, spread, drop, round_tip=False):
    w, up, d = neck_curve(fit)
    out.add("cloth", f"M{-w} {up} Q0 {up + 14} {w} {up} L{w - 4} {up + 9} Q0 {up + 24} {-w + 4} {up + 9} Z")
    tip = f"Q{w * .2 + spread} {d + drop} {spread * .5} {d + drop * .8}" if round_tip \
        else f"L{spread * .75} {d + drop}"
    side = f"M{w - 3} {up + 1} L{w + spread * .35} {up + 22} {tip} L0 {d} C{w * .5} {d - 6} {w} {up * .4} {w - 3} {up + 1} Z"
    for path in (parse(side), QTransform.fromScale(-1, 1).map(parse(side))):
        patch(out, path, 3.5)


@detail("Рубашечный ворот", "Воротники", "neck")
def collar_shirt(out, fit):
    pointed(out, fit, 48, 32)


@detail("Отложной округлый", "Воротники", "neck")
def collar_peter(out, fit):
    pointed(out, fit, 52, 20, True)


@detail("Акулий ворот", "Воротники", "neck")
def collar_spread(out, fit):
    pointed(out, fit, 74, 16)


@detail("Длинные концы 70-х", "Воротники", "neck")
def collar_seventies(out, fit):
    pointed(out, fit, 56, 70)


@detail("Стойка", "Воротники", "neck")
def collar_stand(out, fit):
    w, up, d = neck_curve(fit)
    patch(out, f"M{-w} {up} L{-w + 5} {up - 26} Q0 {up - 16} {w - 5} {up - 26} L{w} {up} "
               f"C{w} {up * .35} {w * .6} {d} 0 {d} C{-w * .6} {d} {-w} {up * .35} {-w} {up} Z")
    out.add("line", f"M0 {d} L0 {up - 20}")


@detail("Водолазка", "Воротники", "neck")
def collar_turtle(out, fit):
    w, up, d = neck_curve(fit)
    out.add("cloth", f"M{-w} {up} L{-w + 8} {up - 46} Q0 {up - 34} {w - 8} {up - 46} L{w} {up} "
                     f"C{w} {up * .35} {w * .6} {d} 0 {d} C{-w * .6} {d} {-w} {up * .35} {-w} {up} Z")
    out.add("line", f"M{-w + 5} {up - 24} Q0 {up - 10} {w - 5} {up - 24}")
    for x in range(int(-w) + 10, int(w) - 6, 7):
        out.add("line", f"M{x} {up - 38} L{x} {d - 14}")


@detail("V-вырез", "Воротники", "neck")
def collar_v(out, fit):
    w, up, d = neck_curve(fit)
    out.add("inner", f"M{-w} {up} Q0 {up + 16} {w} {up} L0 {d + 34} Z")
    patch(out, f"M{-w} {up} L0 {d + 34} L{w} {up} L{w + 12} {up + 4} L0 {d + 52} L{-w - 12} {up + 4} Z", 3)


@detail("Лацканы", "Воротники", "neck")
def lapels(out, fit):
    w, up, d = neck_curve(fit)
    low = d + 120
    out.add("inner", f"M{-w} {up} Q0 {up + 16} {w} {up} L0 {low} Z")
    side = parse(f"M{w} {up} L{w + 20} {up + 22} L{w + 8} {up + 62} L{w + 34} {up + 72} L0 {low} "
                 f"C{w * .3} {low - 60} {w * .8} {up + 40} {w} {up} Z")
    for path in (side, QTransform.fromScale(-1, 1).map(side)):
        patch(out, path, 3)


@detail("Шаль", "Воротники", "neck")
def collar_shawl(out, fit):
    w, up, d = neck_curve(fit)
    low = d + 125
    out.add("inner", f"M{-w} {up} Q0 {up + 16} {w} {up} L0 {low} Z")
    side = parse(f"M{w} {up} C{w + 46} {up + 46} {w + 6} {low - 46} 0 {low} "
                 f"C{w * .2} {low - 60} {w * .9} {up + 44} {w} {up} Z")
    for path in (side, QTransform.fromScale(-1, 1).map(side)):
        patch(out, path, 4)


@detail("Матросский", "Воротники", "neck")
def collar_sailor(out, fit):
    w, up, d = neck_curve(fit)
    patch(out, f"M{-w} {up} L{-w - 38} {up + 40} L0 {d + 62} L{w + 38} {up + 40} L{w} {up} "
               f"L0 {d + 26} Z", 5)
    out.add("solid", polygon([(-8, d + 30), (8, d + 30), (16, d + 92), (0, d + 80), (-16, d + 92)]))


@detail("Бант на вороте", "Воротники", "neck")
def collar_bow(out, fit):
    _, _, d = neck_curve(fit)
    for side in ("M0 0 C-22 -26 -52 -20 -46 2 C-52 24 -22 24 0 4 Z",
                 "M-4 4 L-24 76 L-8 68 L2 10 Z"):
        right = parse(side)
        for path in (right, QTransform.fromScale(-1, 1).map(right)):
            out.add("cloth", path.translated(0, d + 8))
    out.add("cloth", rect(-9, d - 2, 18, 20, 6))


# ---------- карманы ----------
def pocket(name, outline, slot="pocket", extra=None):
    @detail(name, "Карманы", slot)
    def build(out, fit):
        patch(out, outline)
        if extra:
            extra(out)


pocket("Накладной карман", "M-32 -34 L32 -34 L32 22 L0 38 L-32 22 Z",
       extra=lambda o: o.add("stitch", "M-32 -24 L32 -24"))
pocket("Карман прямой", "M-33 -34 L33 -34 L33 34 L-33 34 Z",
       extra=lambda o: o.add("stitch", "M-33 -23 L33 -23"))
pocket("Карман круглый", "M-33 -32 L33 -32 L33 6 C33 46 -33 46 -33 6 Z",
       extra=lambda o: o.add("stitch", "M-33 -22 L33 -22"))


def _cargo(o):
    patch(o, "M-37 -40 L37 -40 L37 -18 L0 -12 L-37 -18 Z", 3)
    o.add("line", "M-12 -12 L-12 42")
    o.add("line", "M12 -12 L12 42")
    button_at(o, 0, -23, 5)


pocket("Карман карго", "M-34 -28 L34 -28 L36 44 L-36 44 Z", extra=_cargo)
pocket("Карман с клапаном", "M-32 -24 L32 -24 L32 32 L-32 32 Z",
       extra=lambda o: (patch(o, "M-35 -34 L35 -34 L35 -16 L0 -5 L-35 -16 Z", 3),
                        button_at(o, 0, -18, 4.5)))
pocket("Клапан", "M-36 -12 L36 -12 L36 6 L0 18 L-36 6 Z")
pocket("Прорезной карман", "M-36 -7 L36 -7 L36 7 L-36 7 Z",
       extra=lambda o: o.add("line", "M-36 0 L36 0"))
pocket("Косой карман", "M-4 -46 L8 -42 L26 40 L14 43 Z")


def _zip_pocket(o):
    o.add("dark", rect(-32, -2.5, 64, 5))
    for x in range(-30, 30, 5):
        o.add("metal", rect(x, -3, 2.5, 6))
    o.add("metal", rect(30, -4, 7, 15, 3))


pocket("Карман на молнии", "M-40 -10 L40 -10 L40 10 L-40 10 Z", extra=_zip_pocket)
pocket("Джинсовый задний", "M-30 -32 L30 -32 L26 24 L0 40 L-26 24 Z",
       extra=lambda o: (o.add("stitch", "M-28 -6 Q-12 10 0 -4 Q12 10 28 -6"),
                        o.add("metal", circle(-25, -27, 3)), o.add("metal", circle(25, -27, 3))))
pocket("Нагрудный с вышивкой", "M-28 -28 L28 -28 L28 20 Q0 36 -28 20 Z", "chest",
       lambda o: o.add("solid", polygon([(0, -14), (4, -4), (14, -4), (6, 3), (9, 13), (0, 7),
                                         (-9, 13), (-6, 3), (-14, -4), (-4, -4)])))
pocket("Карман-кенгуру", "M-58 -36 L58 -36 L92 46 L-92 46 Z", "belly",
       lambda o: (o.add("stitch", "M-64 -36 L-96 46"), o.add("stitch", "M64 -36 L96 46")))


# ---------- застёжки и фурнитура ----------
def placket(name, step=0, size=6.5, strip=22, double=False, snaps=False):
    @detail(name, "Застёжки", "placket")
    def build(out, fit):
        h = fit.get("h", 300)
        if strip:
            patch(out, rect(-strip / 2, -h / 2, strip, h), 3)
        for y in range(int(-h / 2) + 24, int(h / 2) - 14, step):
            for x in ((-26, 26) if double else (0,)):
                if snaps:
                    out.add("metal", circle(x, y, size))
                    out.add("line", circle(x, y, size * .45))
                else:
                    button_at(out, x, y, size)


placket("Пуговицы", 62, 7, 0)
placket("Планка с пуговицами", 62, 6, 24)
placket("Кнопки", 58, 6.5, 24, snaps=True)
placket("Двубортная", 78, 8, 0, double=True)
placket("Крупные пуговицы", 90, 12, 0)


def zip_line(name, teeth_width, pull):
    @detail(name, "Застёжки", "placket")
    def build(out, fit):
        h = fit.get("h", 300)
        out.add("cloth", rect(-teeth_width, -h / 2, teeth_width * 2, h))
        out.add("stitch", f"M{-teeth_width + 3} {-h / 2} L{-teeth_width + 3} {h / 2}")
        out.add("stitch", f"M{teeth_width - 3} {-h / 2} L{teeth_width - 3} {h / 2}")
        for n, y in enumerate(range(int(-h / 2) + 3, int(h / 2) - 4, 5)):
            out.add("metal", rect(-4 if n % 2 else 0, y, 4, 3.5))
        top = -h / 2 + 8
        out.add("metal", rect(-6, top, 12, 13, 3))
        out.add("metal", pull.translated(0, top + 11))
        out.add("dark", circle(0, top + 17, 2))


zip_line("Молния", 10, rect(-4, 0, 8, 20, 3))
zip_line("Молния с кольцом", 12, circle(0, 12, 9))


@detail("Пуговица", "Застёжки", "chest")
def one_button(out, fit):
    button_at(out, 0, 0, 10)


@detail("Шнуровка", "Застёжки", "front")
def lacing(out, fit):
    for y in range(-48, 49, 24):
        for x in (-16, 16):
            out.add("metal", circle(x, y, 4.5))
            out.add("dark", circle(x, y, 2))
    for y in range(-48, 25, 24):
        out.add("line", f"M-16 {y} L16 {y + 24} M16 {y} L-16 {y + 24}")
    out.add("line", "M-16 48 Q-30 70 -18 92 M16 48 Q30 70 18 92")


@detail("Шнурки", "Застёжки", "front")
def drawstrings(out, fit):
    for x in (-16, 16):
        out.add("metal", circle(x, -52, 4.5))
        out.add("cloth", f"M{x - 2} -52 C{x * 1.9 - 2} 0 {x * .6 - 2} 30 {x * 1.3 - 2} 62 L{x * 1.3 + 2} 62 "
                         f"C{x * .6 + 2} 30 {x * 1.9 + 2} 0 {x + 2} -52 Z")
        out.add("metal", rect(x * 1.3 - 3.5, 60, 7, 16, 2))


@detail("Люверсы", "Застёжки", "front")
def eyelets(out, fit):
    for x in range(-45, 46, 30):
        out.add("metal", circle(x, 0, 7))
        out.add("dark", circle(x, 0, 3.5))


@detail("Пряжка-карабин", "Застёжки", "chest")
def carabiner(out, fit):
    out.add("cloth", rect(-9, -34, 18, 36))
    for r in (rect(-13, -4, 26, 34, 13), rect(-7, 3, 14, 21, 7)):
        out.add("line" if r.boundingRect().width() < 20 else "metal", r)


# ---------- манжеты и пояса ----------
def ribbed(out, w, h, step):
    out.add("cloth", rect(-w / 2, -h / 2, w, h, 3))
    for x in range(int(-w / 2) + step, int(w / 2), step):
        out.add("line", f"M{x} {-h / 2} L{x} {h / 2}")


@detail("Манжета", "Манжеты и пояса", "cuff")
def cuff_rib(out, fit):
    ribbed(out, fit.get("w", 60), 34, 6)


@detail("Манжета рубашечная", "Манжеты и пояса", "cuff")
def cuff_shirt(out, fit):
    w = fit.get("w", 60)
    patch(out, rect(-w / 2, -17, w, 34, 4), 3.5)
    button_at(out, w * .24, 0, 5)


@detail("Манжета с хлястиком", "Манжеты и пояса", "cuff")
def cuff_strap(out, fit):
    w = fit.get("w", 60)
    patch(out, rect(-w / 2 - 2, -8, w * .8, 16, 7), 3)
    button_at(out, -w / 2 + w * .7, 0, 5)


@detail("Ремень", "Манжеты и пояса", "waist")
def belt(out, fit):
    w = fit.get("w", 240)
    patch(out, rect(-w / 2, -12, w, 24), 3.5)
    for x in (-w * .3, w * .3):
        patch(out, rect(x - 5, -16, 10, 32), 2)
    out.add("metal", rect(-20, -17, 40, 34, 5))
    out.add("cloth", rect(-12, -9, 24, 18, 2))
    out.add("metal", rect(-4, -2, 22, 4, 2))


@detail("Пояс с бантом", "Манжеты и пояса", "waist")
def belt_bow(out, fit):
    w = fit.get("w", 240)
    out.add("cloth", rect(-w / 2, -9, w, 18))
    for side in ("M0 0 C14 -30 52 -24 46 0 C52 24 14 22 0 6 Z", "M4 6 L30 86 L16 80 L-4 10 Z"):
        right = parse(side)
        out.add("cloth", right)
        out.add("cloth", QTransform.fromScale(-1, 1).map(right))
    out.add("cloth", rect(-9, -11, 18, 22, 6))


@detail("Корсетный пояс", "Манжеты и пояса", "waist")
def corset(out, fit):
    w = fit.get("w", 200)
    patch(out, f"M{-w / 2} -34 Q0 -18 {w / 2} -34 L{w / 2} 34 Q0 52 {-w / 2} 34 Z", 4)
    for x in range(int(-w / 3), int(w / 3) + 1, int(w / 6) or 1):
        out.add("stitch", f"M{x} -24 L{x} 38")


@detail("Кулиска", "Манжеты и пояса", "waist")
def channel(out, fit):
    w = fit.get("w", 240)
    patch(out, rect(-w / 2, -8, w, 16), 3)
    for x in (-10, 10):
        out.add("metal", circle(x, 0, 3.5))
        out.add("cloth", f"M{x - 2} 0 Q{x * 3} 30 {x * 2} 58 L{x * 2 + 4} 58 Q{x * 3 + 4} 30 {x + 2} 0 Z")


@detail("Резинка по низу", "Манжеты и пояса", "hem")
def hem_rib(out, fit):
    ribbed(out, fit.get("w", 250), 36, 7)


# ---------- отделка ----------
def ruffles(name, height, waves, rows=1):
    @detail(name, "Отделка", "hem")
    def build(out, fit):
        w = fit.get("w", 250) + 8
        step = w / waves
        for row in range(rows - 1, -1, -1):
            top = row * height * .7 - height / 2
            path = f"M{-w / 2} {top} L{w / 2} {top} L{w / 2 + 6} {top + height}"
            for n in range(waves):
                x = w / 2 - n * step
                path += f" Q{x - step / 2} {top + height + 14} {x - step} {top + height}"
            out.add("cloth", path + f" L{-w / 2} {top} Z")
            for n in range(1, waves):
                x = -w / 2 + n * step
                out.add("line", f"M{x} {top + 4} Q{x + 4} {top + height * .6} {x} {top + height - 2}")


ruffles("Оборка", 30, 9)
ruffles("Волан широкий", 58, 6)
ruffles("Ярусные воланы", 34, 10, 3)


@detail("Бахрома", "Отделка", "hem")
def fringe(out, fit):
    w = fit.get("w", 250)
    out.add("cloth", rect(-w / 2, -8, w, 12))
    for n, x in enumerate(range(int(-w / 2) + 2, int(w / 2) - 2, 5)):
        out.add("cloth", rect(x, 3, 2.6, 42 + (n % 3) * 4, 1))


@detail("Кружево по краю", "Отделка", "hem")
def lace(out, fit):
    w = fit.get("w", 250)
    out.add("cloth", rect(-w / 2, -8, w, 14))
    x = -w / 2 + 9
    while x < w / 2 - 6:
        out.add("cloth", circle(x, 10, 9))
        out.add("dark", circle(x, 10, 2.4))
        out.add("dark", circle(x, -1, 1.6))
        x += 17


@detail("Плиссе", "Отделка", "hem")
def pleats(out, fit):
    w = fit.get("w", 250)
    out.add("cloth", polygon([(-w / 2, -30), (w / 2, -30), (w / 2 + 14, 32), (-w / 2 - 14, 32)]))
    for n in range(1, 16):
        x = -w / 2 + n * w / 16
        out.add("line", f"M{x} -30 L{x * 1.1} 32")


@detail("Лампасы", "Отделка", "side")
def side_stripes(out, fit):
    h = fit.get("h", 260)
    for x in (-8, 0, 8):
        out.add("solid", rect(x - 2.5, -h / 2, 5, h))


@detail("Кант по бокам", "Отделка", "side")
def piping(out, fit):
    h = fit.get("h", 260)
    out.add("solid", rect(-2, -h / 2, 4, h, 2))


@detail("Стёжка ромбом", "Отделка", "front")
def quilting(out, fit):
    for n in range(-3, 4):
        out.add("stitch", f"M{n * 30 - 60} -60 L{n * 30 + 60} 60")
        out.add("stitch", f"M{n * 30 + 60} -60 L{n * 30 - 60} 60")


@detail("Складки-защипы", "Отделка", "front")
def pintucks(out, fit):
    for x in range(-36, 37, 12):
        out.add("line", f"M{x} -65 L{x} 65")
        out.add("stitch", f"M{x + 3} -65 L{x + 3} 65")


@detail("Заплатки на локти", "Отделка", "elbow")
def elbow(out, fit):
    patch(out, "M0 -34 C20 -34 22 -8 18 14 C14 40 -14 40 -18 14 C-22 -8 -20 -34 0 -34 Z")


@detail("Погоны", "Отделка", "shoulder")
def epaulette(out, fit):
    patch(out, "M-32 -9 L26 -9 L38 0 L26 9 L-32 9 Z", 3)
    button_at(out, 24, 0, 5)


@detail("Крылышки-воланы", "Отделка", "shoulder")
def wing_ruffle(out, fit):
    out.add("cloth", "M-30 -16 C10 -30 52 -6 54 30 Q42 26 36 38 Q24 28 16 36 Q8 20 -4 24 Q-18 6 -30 -16 Z")
    for x in (6, 24, 42):
        out.add("line", f"M-18 -12 Q{x * .6} 4 {x} 30")


@detail("Кокетка вестерн", "Отделка", "front")
def western(out, fit):
    patch(out, "M-130 -60 L130 -60 L130 -30 Q95 -34 70 -8 Q40 -30 0 2 Q-40 -30 -70 -8 Q-95 -34 -130 -30 Z")


# ---------- декор ----------
def decor(name, *paths, slot="front"):
    """Декор: строки - контуры главного цвета; кортежи - (роль, контур)."""
    @detail(name, "Декор", slot)
    def build(out, fit):
        for p in paths:
            role, path = p if isinstance(p, tuple) else ("solid", p)
            out.add(role, path)


def star_points(n, outer, inner):
    return [((outer if k % 2 == 0 else inner) * math.sin(math.pi * k / n),
             -(outer if k % 2 == 0 else inner) * math.cos(math.pi * k / n)) for k in range(n * 2)]


decor("Звезда", polygon(star_points(5, 36, 15)))
decor("Искра", "M0 -44 Q5 -5 44 0 Q5 5 0 44 Q-5 5 -44 0 Q-5 -5 0 -44 Z")
decor("Солнце", polygon(star_points(16, 40, 27)), ("cloth", circle(0, 0, 18)))
decor("Сердце", "M0 34 C-64 -6 -32 -50 0 -20 C32 -50 64 -6 0 34 Z")
decor("Молния-знак", "M8 -46 L-24 8 L-3 8 L-10 46 L26 -10 L4 -10 Z")
decor("Луна", "M14 -38 C-44 -40 -48 40 14 38 C-12 20 -12 -20 14 -38 Z")
decor("Корона", "M-38 24 L-42 -24 L-20 -2 L0 -34 L20 -2 L42 -24 L38 24 Z",
      ("metal", circle(0, -36, 5)), ("metal", circle(-42, -26, 5)), ("metal", circle(42, -26, 5)))
decor("Бабочка", "M0 -4 C-20 -44 -58 -30 -40 -2 C-52 24 -20 40 0 8 Z",
      "M0 -4 C20 -44 58 -30 40 -2 C52 24 20 40 0 8 Z", ("dark", rect(-3, -18, 6, 36, 3)),
      ("line", "M-2 -16 Q-6 -32 -14 -36 M2 -16 Q6 -32 14 -36"))
decor("Роза", circle(0, 0, 24), ("line", "M-4 2 C-6 -8 10 -10 10 2 C10 16 -16 14 -15 -2 "
      "C-14 -20 18 -22 20 -2 C21 12 8 22 -6 20"), ("cloth", "M16 18 Q40 14 46 32 Q26 40 16 18 Z"),
      ("cloth", "M-16 18 Q-40 14 -46 32 Q-26 40 -16 18 Z"))
decor("Цветок", *[circle(21 * math.cos(k * math.pi / 3), 21 * math.sin(k * math.pi / 3), 13)
                  for k in range(6)], ("metal", circle(0, 0, 9)))
decor("Вишни", circle(-15, 18, 13), circle(17, 24, 13),
      ("line", "M-15 6 Q-6 -22 14 -30 M17 12 Q20 -12 14 -30"),
      ("cloth", "M14 -30 Q34 -42 42 -26 Q26 -18 14 -30 Z"))
decor("Крылья", "M-4 0 C-30 -34 -66 -30 -82 -18 Q-64 -14 -58 -8 Q-72 -4 -70 4 Q-54 2 -46 6 "
      "Q-56 12 -50 18 Q-24 22 -4 0 Z", "M4 0 C30 -34 66 -30 82 -18 Q64 -14 58 -8 Q72 -4 70 4 "
      "Q54 2 46 6 Q56 12 50 18 Q24 22 4 0 Z")
decor("Смайл", circle(0, 0, 30), ("dark", circle(-10, -8, 4)), ("dark", circle(10, -8, 4)),
      ("line", "M-15 8 Q0 24 15 8"))
decor("Эмблема", "M-28 -32 L28 -32 L28 4 Q24 28 0 40 Q-24 28 -28 4 Z",
      ("stitch", "M-22 -26 L22 -26 L22 3 Q18 22 0 32 Q-18 22 -22 3 Z"),
      ("metal", polygon(star_points(5, 14, 6))), slot="chest")
decor("Нашивка", ("cloth", rect(-26, -15, 52, 30, 3)), ("stitch", rect(-21, -10, 42, 20)),
      ("line", "M-14 -2 L14 -2 M-10 4 L10 4"), slot="chest")
decor("Бант", "M0 0 C-22 -28 -54 -24 -46 2 C-54 26 -22 24 0 4 Z",
      "M0 0 C22 -28 54 -24 46 2 C54 26 22 24 0 4 Z", "M-5 6 L-28 56 L-14 52 L4 10 Z",
      "M5 6 L28 56 L14 52 L-4 10 Z", ("cloth", rect(-8, -8, 16, 18, 5)))
decor("Брошь-жемчуг", *[("metal", circle(20 * math.cos(k / 10 * 6.28), 20 * math.sin(k / 10 * 6.28), 6))
                        for k in range(10)], ("metal", circle(0, 0, 11)), slot="chest")

CATEGORIES = list(dict.fromkeys(c for c, _, _ in DETAILS.values()))

# ---------- посадка: горловина (полуширина, плечо, глубина), грудь, талия, низ, карманы, манжеты ----------
_TEE, _LONG, _SWEAT = (501, 251, -27, 74), (520, 517, -11, 54), (522, 521, -12, 60)
_N = (48, 76, 114)
ANCHORS = {
    "Футболка": (_N, 225, (430, 119), (606, 125), (64, 470), _TEE),
    "Лонгслив": (_N, 225, (430, 119), (606, 125), (64, 470), _LONG),
    "Свитшот": (_N, 230, (450, 134), (583, 134), (72, 470), _SWEAT),
    "Худи": (_N, 250, (450, 134), (583, 134), (72, 470), _SWEAT),
    "Рубашка": ((48, 74, 116), 232, (430, 118), (608, 128), (66, 470), _LONG),
    "Куртка": (_N, 230, (450, 134), (583, 134), (76, 465), _SWEAT),
    "Пиджак": (_N, 250, (390, 111), (585, 132), (74, 455), _LONG),
    "Пальто": (_N, 270, (385, 115), (668, 166), (84, 480), _LONG),
    "Жилет": (_N, 290, (430, 128), (556, 134), (70, 450), None),
    "Майка": ((52, 80, 176), 260, (430, 121), (598, 130), (66, 470), None),
    "Топ": ((62, 120, 196), 260, (390, 104), (416, 108), (55, 340), None),
    "Платье": ((50, 76, 156), 230, (316, 74), (662, 184), (72, 430), None),
    "Юбка": (None, 260, (197, 82), (600, 192), (70, 320), None),
    "Юбка-карандаш": (None, 240, (166, 76), (572, 90), (50, 290), None),
    "Брюки": (None, 150, (96, 86), (640, 130), (68, 330), (393, 644, -4, 86)),
    "Шорты": (None, 230, (195, 92), (452, 152), (74, 345), (387, 457, -7, 132)),
    "Свой эскиз": (_N, 230, (420, 140), (600, 150), (80, 460), None),
}


_SLEEVE_CUFFS = {"short": _TEE, "puff": (500, 250, -18, 60), "three": (502, 383, -12, 54),
                 "long": _LONG, "flare": (524, 505, -17, 100)}


def place(name, garment, sleeves="model"):
    """Свойства новых элементов: куда и какого размера деталь сядет на это изделие."""
    slot = DETAILS[name][1]
    neck, chest, (wy, wh), (hy, hh), (px, py), cuffs = ANCHORS[garment]
    base = {"type": "detail", "name": name, "color": None, "fit": {}}

    def one(x, y, rot=0, free=False, **fit):
        return {**base, "pos": [x, y], "rot": rot, "free": free, "fit": fit}

    def pair(x, y, rot=0, free=False, **fit):
        return [one(x, y, rot, free, **fit), {**one(600 - x, y, -rot, free, **fit), "flip": True}]

    cuffs = _SLEEVE_CUFFS.get(sleeves, cuffs)
    top = neck[2] if neck else wy
    if slot == "neck":
        sx, sy, depth = neck or (48, wy - 38, wy)
        return [one(300, depth, free=True, neck=(sx, sy - depth, 0))]
    if slot == "placket":
        length = hy - top - 8
        return [one(300, top + length / 2 + 2, h=length)]
    if slot == "waist":
        return [one(300, wy, w=wh * 2)]
    if slot == "hem":
        return [one(300, hy - 6, free=True, w=hh * 2)]
    if slot == "cuff":
        x, y, angle, w = cuffs or (300 + wh - 20, wy, 0, 50)
        return pair(x, y - 14, angle, w=w)
    if slot == "pocket":
        return pair(300 + px, py)
    if slot == "side":
        return pair(300 + wh - 16, (wy + hy) / 2, h=hy - wy - 10)
    if slot == "shoulder":
        return pair(415, (neck[1] if neck else wy) + 36, 22)
    if slot == "elbow":
        return pair(487 if cuffs else 370, 350 if cuffs else 400, -12)
    if slot == "chest":
        return [one(358, chest + 8)]
    if slot == "belly":
        return [one(300, py + 6)]
    return [one(300, chest + 40)]
