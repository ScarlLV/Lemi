"""Технические эскизы одежды (холст 600x700) и фактуры ткани.

Рисуется только правая половина, левая получается отражением. Ключи эскиза:
body - контур от центра горловины вниз до центра низа; nf / nb - горловина спереди / сзади
(от центра до плеча); sleeve - рукав; trim - отделка; line - швы; stitch - строчка;
fold - складки; hole - видимая изнанка. Суффиксы _f и _b: только перед или только спинка.
"""
import random
import re

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap, QTransform

NECK_F = "M300 114 C328 114 346 100 348 76"
NECK_B = "M300 88 C322 88 342 84 348 76"
RIB_F = "M300 114 C328 114 346 100 348 76 L362 81 C359 109 334 128 300 128 Z"
RIB_B = "M300 88 C322 88 342 84 348 76 L362 81 C352 97 326 101 300 101 Z"
CUFF = "M545 512 L553 552 L503 561 L495 522 Z"
LONG = ("M432 108 C470 120 492 165 506 235 L545 512 L495 522 L456 325 "
        "C448 295 436 265 430 242 C422 200 426 150 432 108 Z")


def _top(body, **extra):
    return {"nf": NECK_F, "nb": NECK_B, "body": body, **extra}


TEE_BODY = "L432 108 C426 150 422 200 430 242 C420 340 418 440 426 610 C390 620 340 622 300 622"
TEE_SLEEVE = ("M432 108 C468 122 506 175 536 240 C518 256 496 266 472 273 L430 242 "
              "C422 200 426 150 432 108 Z")
SWEAT_BODY = "L438 110 C434 160 432 210 440 250 C436 360 432 470 434 560 L300 562"
SWEAT_SLEEVE = ("M438 110 C488 128 510 190 524 270 L550 515 L494 527 L458 335 "
                "C452 300 446 275 440 250 C432 210 434 160 438 110 Z")
SWEAT_CUFF = "M550 515 L542 560 L503 567 L494 527 Z"
WAIST_RIB = "M300 560 L434 560 L425 606 C390 609 340 610 300 610 Z"

SHAPES = {
    "Футболка": _top(TEE_BODY, sleeve=TEE_SLEEVE, trim_f=[RIB_F], trim_b=[RIB_B],
                     stitch=["M300 606 C340 606 390 604 424 595", "M530 229 C512 246 492 255 468 262"],
                     fold=["M424 248 C405 268 388 276 368 278", "M424 505 C406 525 392 550 386 575"]),
    "Лонгслив": _top(TEE_BODY, sleeve=LONG, trim=[CUFF], trim_f=[RIB_F], trim_b=[RIB_B],
                     stitch=["M300 606 C340 606 390 604 424 595"],
                     fold=["M424 250 C405 270 388 278 368 280", "M466 318 C486 310 500 300 508 288",
                           "M492 485 C510 488 525 484 538 476"]),
    "Свитшот": _top(SWEAT_BODY, sleeve=SWEAT_SLEEVE, trim=[SWEAT_CUFF, WAIST_RIB],
                    trim_f=[RIB_F], trim_b=[RIB_B],
                    stitch=["M360 92 C356 112 336 136 300 137"],
                    fold=["M432 265 C410 285 390 292 372 294", "M430 525 C405 540 385 550 355 548",
                          "M490 495 C510 505 530 500 545 488"]),
    "Худи": _top(SWEAT_BODY, sleeve=SWEAT_SLEEVE, trim=[SWEAT_CUFF, WAIST_RIB],
                 trim_f=["M300 30 C352 30 386 56 384 100 C382 134 350 160 300 188 Z"],
                 trim_b=["M300 38 C356 38 378 78 374 112 C366 170 334 200 300 208 Z"],
                 hole_f=["M300 56 C336 56 356 74 354 102 C350 128 326 150 300 168 Z"],
                 line_b=["M300 38 L300 208"],
                 line_f=["M300 430 L374 430 L406 540 L300 540", "M314 160 C322 200 312 240 318 292",
                         "M314 292 L322 292 L321 312 L315 312 Z"],
                 stitch_f=["M300 437 L369 437 L398 533 L300 533"],
                 fold=["M432 265 C410 285 390 292 372 294", "M430 520 C422 530 416 540 408 544",
                       "M490 495 C510 505 530 500 545 488"]),
    "Рубашка": {
        "nf": "M300 116 C326 112 344 98 348 74", "nb": NECK_B,
        "body": "L432 106 C426 150 422 200 430 242 C416 340 414 440 428 585 "
                "C398 590 372 630 300 624",
        "sleeve": LONG, "trim": ["M545 512 L554 556 L502 566 L495 522 Z"],
        "trim_f": ["M300 116 L348 70 L372 90 L348 148 Z", "M288 118 L312 118 L312 623 L288 623 Z"],
        "trim_b": ["M300 72 C328 72 346 66 348 62 L366 92 C344 100 324 102 300 102 Z"],
        "line_b": ["M300 148 C350 148 395 140 428 132"],
        "line_f": ["M330 205 L390 205 L390 268 L360 284 L330 268"],
        "stitch": ["M300 614 C370 620 396 582 422 577", "M541 500 L492 510"],
        "button_f": [(300, y) for y in (165, 250, 335, 420, 505, 585)],
        "fold": ["M424 250 C405 270 388 278 368 280", "M466 318 C486 310 500 300 508 288",
                 "M420 440 C404 452 390 470 384 500"]},
    "Куртка": _top("L436 108 C430 158 428 210 436 248 C434 360 432 470 434 562 L300 564",
                   sleeve=SWEAT_SLEEVE, trim=[SWEAT_CUFF, WAIST_RIB],
                   trim_f=["M300 112 C330 110 346 98 348 76 L346 50 C330 62 316 68 300 68 Z"],
                   trim_b=["M300 88 C322 88 342 84 348 76 L346 50 C330 56 316 58 300 58 Z"],
                   line_f=["M300 112 L300 606", "M362 405 L392 500", "M372 401 L402 496",
                           "M362 405 L372 401", "M392 500 L402 496"],
                   line_b=["M300 165 C350 165 396 155 433 145"],
                   zip_f=["M300 112 L300 560"],
                   stitch=["M309 114 L309 556", "M434 552 L300 554"],
                   fold=["M430 262 C410 282 392 290 374 292", "M428 515 C405 532 388 540 362 540"]),
    "Пиджак": {
        "nf": "M300 250 C318 185 342 125 348 72", "nb": NECK_B,
        "body": "L434 106 C430 160 428 205 436 245 C422 320 406 380 410 420 "
                "C418 480 432 540 438 600 C400 612 350 616 318 596 L300 530",
        "sleeve": LONG,
        "trim_f": ["M300 250 C318 185 342 125 348 72 L368 88 L360 135 L388 148 Z"],
        "trim_b": ["M300 72 C328 72 346 66 348 62 L366 90 C344 100 324 102 300 102 Z"],
        "line_f": ["M300 250 L300 530", "M340 432 L408 432 L406 452 L342 452 Z",
                   "M338 235 L386 228"],
        "line_b": ["M300 102 L300 612"],
        "line": ["M380 160 C372 260 372 340 378 430"],
        "stitch": ["M541 495 L492 505"],
        "button_f": [(310, 265), (310, 335)],
        "fold": ["M428 255 C412 275 402 285 388 290", "M466 318 C486 310 500 300 508 288"]},
    "Пальто": {
        "nf": "M300 265 C318 195 342 130 348 72", "nb": NECK_B,
        "body": "L436 106 C432 160 430 205 438 245 C426 320 412 355 414 385 "
                "C430 480 452 580 468 672 C420 682 360 686 300 686",
        "sleeve": LONG,
        "trim_f": ["M300 265 C318 195 342 125 348 68 L374 90 L366 145 L398 158 Z"],
        "trim_b": ["M300 66 C328 66 346 62 348 58 L372 96 C346 110 324 112 300 112 Z"],
        "trim": ["M300 372 L414 372 L415 398 L300 398 Z"],
        "line_f": ["M300 265 L300 684", "M350 458 L418 450 L422 474 L354 482 Z",
                   "M306 398 L318 480 L334 476 L318 398"],
        "line_b": ["M300 398 L300 600", "M300 600 L314 608 L314 685"],
        "button_f": [(x, y) for x in (274, 326) for y in (300, 345, 445)],
        "stitch": ["M300 672 C360 672 420 668 464 658", "M541 495 L492 505"],
        "fold": ["M412 405 C416 470 428 540 436 600", "M374 410 C380 500 390 580 396 650",
                 "M430 258 C414 275 404 284 390 290"]},
    "Жилет": {
        "nf": "M300 290 C322 230 344 150 348 76", "nb": NECK_B,
        "body": "L384 90 C378 170 392 232 436 262 C428 360 422 440 434 560 L332 606 L300 574",
        "line_f": ["M300 290 L300 574", "M340 430 L400 418 L402 430 L342 442 Z"],
        "line": ["M362 100 C352 200 362 270 370 300 L372 570"],
        "line_b": ["M370 440 L432 440"],
        "stitch": ["M377 93 C371 175 388 240 429 270"],
        "button_f": [(308, y) for y in (325, 385, 445, 505)],
        "fold": ["M422 360 C408 380 396 388 382 390"]},
    "Майка": {
        "nf": "M300 176 C336 176 352 140 352 80", "nb": "M300 130 C336 130 352 110 352 80",
        "body": "L382 80 C378 170 392 228 434 250 C422 360 418 470 430 600 "
                "C390 610 340 612 300 612",
        "stitch": ["M300 596 C340 596 390 594 428 586", "M376 83 C372 175 388 236 430 260"],
        "stitch_f": ["M300 184 C342 184 360 144 360 81"],
        "stitch_b": ["M300 138 C342 138 360 112 360 81"],
        "fold": ["M424 265 C408 285 394 292 378 294", "M422 500 C406 520 394 545 390 570"]},
    "Топ": {
        "nf": "M300 196 C330 205 358 180 362 120", "nb": "M300 200 C330 200 356 170 362 120",
        "body": "L376 120 C374 190 386 228 416 245 C408 300 396 350 406 420 "
                "C370 426 335 428 300 428",
        "trim": ["M300 398 L402 398 L406 420 C370 426 335 428 300 428 Z"],
        "line_f": ["M350 190 C340 260 342 330 350 398"], "line_b": ["M300 200 L300 398"],
        "stitch_f": ["M300 204 C334 212 366 186 370 122"],
        "fold": ["M408 262 C392 280 376 284 360 282"]},
    "Платье": {
        "nf": "M300 156 C332 156 348 118 350 76", "nb": "M300 108 C330 108 346 98 350 76",
        "body": "L386 86 C378 150 386 192 416 214 C398 256 376 290 374 316 "
                "C398 420 446 540 484 648 C426 672 362 678 300 678",
        "line": ["M300 316 L374 316", "M348 205 C340 250 338 285 336 316"],
        "line_b": ["M300 108 L300 430"],
        "stitch": ["M300 664 C362 664 422 658 478 635"],
        "stitch_f": ["M300 164 C338 164 357 120 358 79"],
        "fold": ["M322 322 C330 440 340 560 344 660", "M354 324 C384 440 410 550 428 648",
                 "M370 330 C396 400 430 490 450 560"]},
    "Юбка": {
        "nf": "M300 180", "nb": "M300 180",
        "body": "L380 180 C396 300 450 470 494 582 C438 606 370 612 300 612",
        "trim": ["M300 180 L380 180 L383 212 L300 212 Z"],
        "line_b": ["M300 212 L300 340"], "button_f": [(300, 196)],
        "stitch": ["M300 598 C370 598 436 590 488 570"],
        "fold": ["M320 214 C326 350 334 480 340 606", "M350 214 C374 350 402 470 424 596",
                 "M372 225 C392 310 430 420 452 480"]},
    "Юбка-карандаш": {
        "nf": "M300 150", "nb": "M300 150",
        "body": "L374 150 C384 200 420 240 418 292 C416 380 398 500 388 582 L300 582",
        "trim": ["M300 150 L374 150 L380 178 L300 178 Z"],
        "line": ["M340 178 C342 220 340 250 336 270"],
        "line_b": ["M300 178 L300 582", "M300 490 L312 496 L312 582"],
        "stitch": ["M300 570 L388 570"],
        "fold": ["M414 300 C390 312 372 314 355 312"]},
    "Брюки": {
        "nf": "M300 80", "nb": "M300 80",
        "body": "L384 80 C390 130 408 190 410 250 C414 380 428 520 434 642 L352 648 "
                "C340 520 318 380 300 262",
        "trim": ["M300 80 L384 80 L387 110 L300 110 Z"],
        "line_f": ["M300 110 L300 262", "M344 110 C350 150 370 175 401 182"],
        "stitch_f": ["M314 110 L314 215 C312 232 308 238 300 242"],
        "line_b": ["M300 110 L300 262", "M322 150 L374 146 L374 200 L349 214 L322 204 Z",
                   "M300 136 L388 120"],
        "button_f": [(300, 95)],
        "stitch": ["M349 634 L432 628"],
        "fold": ["M362 150 C368 300 384 480 392 640", "M304 262 C320 270 336 268 350 258"]},
    "Шорты": {
        "nf": "M300 180", "nb": "M300 180",
        "body": "L390 180 C398 250 430 370 452 450 L322 466 C318 420 310 370 300 322",
        "trim": ["M300 180 L390 180 L394 210 L300 210 Z"],
        "line_f": ["M300 210 L300 322", "M346 210 C352 252 376 276 411 282"],
        "stitch_f": ["M314 210 L314 280 C312 296 308 300 300 304"],
        "line_b": ["M300 210 L300 322", "M320 248 L378 244 L378 300 L350 314 L320 304 Z"],
        "button_f": [(300, 195)],
        "stitch": ["M321 454 L448 438"],
        "fold": ["M356 250 C366 320 378 390 388 456", "M304 322 C322 330 338 326 352 314"]},
}


BLANK = "Свой эскиз"
SHAPES[BLANK] = {}  # чистый лист под свой крой


def parse(text):
    path = QPainterPath()
    for cmd, args in re.findall(r"([MLCQZ])([^MLCQZ]*)", text):
        v = [float(n) for n in args.split()]
        if cmd == "M":
            path.moveTo(*v)
        elif cmd == "L":
            path.lineTo(*v)
        elif cmd == "C":
            path.cubicTo(*v)
        elif cmd == "Q":
            path.quadTo(*v)
        else:
            path.closeSubpath()
    return path


def mirror(path):
    return QTransform(-1, 0, 0, 1, 600, 0).map(path)


def pieces(name, side, plain_neck=False):
    """Готовые контуры изделия для нужной стороны."""
    if name == BLANK:
        sheet = QPainterPath()
        sheet.addRect(20, 20, 560, 660)
        empty = ("sleeves", "trim", "hole", "line", "stitch", "fold", "zip", "buttons")
        return {"neck": [], "body": sheet, "inner": None, **{key: [] for key in empty}}
    g = SHAPES[name]
    suffix = "_f" if side == "front" else "_b"

    # без воротника глубокий вырез пиджака и пальто становится обычной горловиной
    plain = plain_neck and name in ("Пиджак", "Пальто", "Жилет", "Рубашка")
    front_neck, back_neck = (NECK_F, NECK_B) if plain else (g["nf"], g["nb"])

    def body_path(neck):
        body = g["body"]
        half = parse(neck + " " + body)
        whole = mirror(half).toReversed()
        whole.connectPath(half)
        whole.closeSubpath()
        return whole

    def pairs(key):
        paths = []
        for text in g.get(key, []) + g.get(key + suffix, []):
            paths.append(parse(text))
            paths.append(mirror(paths[-1]))
        return paths

    def merged(*keys):
        """Половинки с общей центральной линией склеиваются без шва."""
        result = []
        for text in (t for key in keys for t in g.get(key, [])):
            right = parse(text)
            left = mirror(right)
            touches = right.boundingRect().left() <= 300.5
            result += [right.united(left).simplified()] if touches else [right, left]
        return result

    body = body_path(front_neck if side == "front" else back_neck)
    sleeves = []
    if "sleeve" in g:
        right = parse(g["sleeve"])
        sleeves = [right, mirror(right)]
    result = {"body": body, "sleeves": sleeves, "trim": merged("trim"), "neck": merged("trim" + suffix),
              "hole": merged("hole", "hole" + suffix),
              "line": pairs("line"), "stitch": pairs("stitch"), "fold": pairs("fold"),
              "zip": [parse(t) for t in g.get("zip" + suffix, [])],
              "buttons": g.get("button" + suffix, []), "inner": None}
    if side == "front" and front_neck != back_neck:
        result["inner"] = body_path(back_neck).subtracted(body)
    return result


PATTERNS = ["Однотон", "Полоска", "Горизонталь", "Пинстрайп", "Диагональ", "Клетка",
            "Шахматка", "Горох", "Мелкий горох", "Ёлочка", "Зигзаг", "Камуфляж"]
MATERIALS = ["Гладкая", "Деним", "Трикотаж", "Вельвет", "Лён", "Кожа", "Букле"]


def fabric(color, pattern, pattern_color, material="Гладкая"):
    tile = QPixmap(64, 64)
    tile.fill(QColor(color))
    p = QPainter(tile)
    p.setRenderHint(QPainter.Antialiasing)
    ink = QColor(pattern_color)
    if pattern == "Полоска":
        for x in (0, 32):
            p.fillRect(x, 0, 12, 64, ink)
    elif pattern == "Горизонталь":
        for y in (0, 32):
            p.fillRect(0, y, 64, 12, ink)
    elif pattern == "Пинстрайп":
        for x in range(0, 64, 16):
            p.fillRect(x, 0, 1, 64, ink)
    elif pattern in ("Горох", "Мелкий горох"):
        step, r = (32, 6) if pattern == "Горох" else (16, 2)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        for x in range(step // 2, 64, step):
            for y in range(step // 2, 64, step):
                p.drawEllipse(QPointF(x, y), r, r)
    elif pattern == "Клетка":
        ink.setAlpha(120)
        for v in (0, 32):
            p.fillRect(v, 0, 10, 64, ink)
            p.fillRect(0, v, 64, 10, ink)
    elif pattern == "Шахматка":
        for x in range(4):
            for y in range(x % 2, 4, 2):
                p.fillRect(x * 16, y * 16, 16, 16, ink)
    elif pattern == "Диагональ":
        p.setPen(QPen(ink, 6))
        for s in range(-64, 65, 32):
            p.drawLine(s, 64, s + 64, 0)
    elif pattern in ("Ёлочка", "Зигзаг"):
        p.setPen(QPen(ink, 2 if pattern == "Ёлочка" else 4))
        step = 8 if pattern == "Ёлочка" else 16
        for y in range(-16, 80, step):
            for x in (0, 32):
                p.drawLine(x, y + 12, x + 16, y)
                p.drawLine(x + 16, y, x + 32, y + 12)
    elif pattern == "Камуфляж":
        p.setPen(Qt.NoPen)
        for n, (x, y, w, h) in enumerate(((2, 4, 30, 18), (34, 10, 22, 26), (8, 34, 24, 20),
                                          (38, 44, 24, 16), (24, 22, 14, 14))):
            c = QColor(ink)
            c.setAlpha(230 if n % 2 else 140)
            p.setBrush(c)
            p.drawEllipse(x, y, w, h)
    _texture(p, material)
    p.end()
    return QBrush(tile)


def _texture(p, material):
    """Фактура поверх цвета: полупрозрачные светлые и тёмные штрихи."""
    light, dark = QColor(255, 255, 255, 45), QColor(0, 0, 0, 45)
    if material == "Деним":
        for s in range(-64, 64, 4):
            p.setPen(QPen(light if s % 8 else dark, 1))
            p.drawLine(s, 64, s + 64, 0)
    elif material == "Трикотаж":
        p.setPen(QPen(dark, 1))
        for x in range(0, 64, 8):
            for y in range(0, 64, 8):
                p.drawLine(x, y, x + 4, y + 6)
                p.drawLine(x + 4, y + 6, x + 8, y)
    elif material == "Вельвет":
        for x in range(0, 64, 8):
            p.fillRect(x, 0, 3, 64, dark)
            p.fillRect(x + 4, 0, 2, 64, light)
    elif material == "Лён":
        for v in range(0, 64, 4):
            p.fillRect(v, 0, 1, 64, light if v % 8 else dark)
            p.fillRect(0, v + 2, 64, 1, dark if v % 12 else light)
    elif material in ("Кожа", "Букле"):
        rnd = random.Random(7)
        size = 2 if material == "Кожа" else 5
        p.setPen(Qt.NoPen)
        for n in range(260 if material == "Кожа" else 130):
            p.setBrush(light if n % 2 else dark)
            p.drawEllipse(rnd.randrange(64), rnd.randrange(64), size, size)
