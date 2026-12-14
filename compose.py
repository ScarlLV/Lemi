"""Состав модели: какие нарисованные части показывать и какие рукава пришить."""
from . import details, garments
from .i18n import tr

SHOULDERS = ("Футболка", "Лонгслив", "Свитшот", "Худи", "Рубашка", "Куртка", "Пиджак", "Пальто")
SLEEVES = {
    "model": (tr("Как в модели"), None),
    "none": (tr("Без рукавов"), None),
    "short": (tr("Короткие"), garments.TEE_SLEEVE),
    "puff": (tr("Фонарики"), "M432 108 C500 96 562 170 530 248 L472 268 C456 262 440 255 430 242 "
                        "C422 200 426 150 432 108 Z"),
    "three": (tr("Три четверти"), "M432 108 C470 120 492 165 506 235 L528 385 L477 396 L456 325 "
                              "C448 295 436 265 430 242 C422 200 426 150 432 108 Z"),
    "long": (tr("Длинные"), garments.LONG),
    "flare": (tr("Клёш"), "M432 108 C470 120 492 165 506 235 L574 494 C545 522 512 532 476 530 "
                      "L456 325 C448 295 436 265 430 242 C422 200 426 150 432 108 Z"),
}
PARTS = {"collar": tr("Воротник"), "cuffs": tr("Манжеты"), "waist": tr("Пояс и резинка низа"),
         "pockets": tr("Карманы"), "closure": tr("Застёжка"), "seams": tr("Швы и строчка"),
         "volume": tr("Тени и складки")}


def auto_off(elements):
    """Своя деталь заменяет нарисованную на модели."""
    off = set()
    for e in elements:
        if e["type"] != "detail" or e.get("hidden") or e["name"] not in details.DETAILS:
            continue
        category, slot, _ = details.DETAILS[e["name"]]
        if category == "Воротники":
            off.add("collar")
        elif category == "Карманы":
            off.add("pockets")
        elif slot in ("placket", "cuff", "waist"):
            off.add({"placket": "closure", "cuff": "cuffs", "waist": "waist"}[slot])
        elif slot == "hem" and e["name"] == "Резинка по низу":
            off.add("waist")
    return off


def pieces(design, side):
    name = design["garment"]
    off = set(design.get("off", [])) | auto_off(design[side])
    style = design.get("sleeves", "model") if name in SHOULDERS else "model"
    g = garments.pieces(name, side, plain_neck="collar" in off)
    if name == garments.BLANK:
        return g

    def far(path):  # лежит на рукаве
        return abs(path.boundingRect().center().x() - 300) > 150

    def narrow(path):
        return path.boundingRect().width() <= 30

    def central(path):
        box = path.boundingRect()
        return box.left() <= 300.5 <= box.right() + 0.5

    collar = [p for p in g["neck"] if not narrow(p)]
    placket = [p for p in g["neck"] if narrow(p)]
    cuffs = [p for p in g["trim"] if not central(p)]
    waist = [p for p in g["trim"] if central(p)]

    if style != "model":
        cuffs = []
        g["sleeves"] = []
        for key in ("stitch", "fold", "line"):
            g[key] = [p for p in g[key] if not (far(p) and p.boundingRect().top() > 180)]
        if SLEEVES[style][1]:
            right = garments.parse(SLEEVES[style][1])
            g["sleeves"] = [right, garments.mirror(right)]
    if "collar" in off:
        collar, g["hole"] = [], []
        g["stitch"] = [p for p in g["stitch"] if p.boundingRect().bottom() >= 150]
        if name == "Худи":  # вместе с капюшоном уходят шнурки и шов
            g["line"] = [p for p in g["line"] if p.boundingRect().bottom() >= 330]
    if "pockets" in off:
        def pocket(path):
            box = path.boundingRect()
            patch = (box.top() >= 100 and box.width() > 6 and 3 < box.height() < 120
                     and abs(box.center().x() - 300) > box.width() / 2 + 3)
            return patch or (name == "Худи" and 420 < box.top() < 445)
        g["line"] = [p for p in g["line"] if not pocket(p)]
        if name == "Худи":
            g["stitch"] = [p for p in g["stitch"] if not pocket(p)]
    if "cuffs" in off:
        cuffs = []
        g["stitch"] = [p for p in g["stitch"] if not (far(p) and p.boundingRect().top() > 180)]
    if "waist" in off:
        waist = []
        if name == "Пальто":
            g["line"] = [p for p in g["line"] if not 390 < p.boundingRect().top() < 402]
    if "closure" in off:
        placket, g["buttons"], g["zip"] = [], [], []
    if "seams" in off:
        g["line"], g["stitch"] = [], []
    if "volume" in off:
        g["fold"] = []
    g["trim"] = collar + placket + cuffs + waist
    g["flat"] = "volume" in off
    return g
