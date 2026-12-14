import sys
import traceback
from datetime import datetime

from PySide6.QtCore import QLibraryInfo, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox

from app.db import DATA_DIR
from app.tour import first_run
from app.settings import apply_theme
from app.window import MainWindow
from app.i18n import LANG, tr


def report(kind, value, trace):
    """Ошибка не роняет программу молча: пишем в журнал и показываем окно."""
    DATA_DIR.mkdir(exist_ok=True)
    with open(DATA_DIR / "errors.log", "a", encoding="utf-8") as log:
        log.write(f"\n{datetime.now()}\n" + "".join(traceback.format_exception(kind, value, trace)))
    QMessageBox.critical(None, "Lemi", tr('Что-то пошло не так: {}\n\nПодробности в data/errors.log').format(value))


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_theme()
    sys.excepthook = report
    # кнопки стандартных окон на выбранном языке
    translator = QTranslator(app)
    if LANG != "en" and translator.load(f"qtbase_{LANG}", QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(translator)
    window = MainWindow()
    window.showMaximized()
    window.editor.recover()
    window.remind()
    first_run(window)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
