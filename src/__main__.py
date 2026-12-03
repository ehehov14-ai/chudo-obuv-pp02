"""Запуск приложения командой python -m src."""

import argparse
import os
import subprocess
import sys

from PyQt5.QtCore import QLibraryInfo, QTranslator, Qt
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

from .common import resources, root
from .store import order_store
from .window import main_window, show_error


def make_app():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Чудо Обувь")
    app.setStyle("Fusion")
    if sys.platform == "win32":
        app.setFont(QFont("Segoe UI"))
    translator = QTranslator(app)
    translations = QLibraryInfo.location(QLibraryInfo.TranslationsPath)
    if translator.load("qtbase_ru", translations):
        app.installTranslator(translator)
    app.setStyleSheet((resources / "style.qss").read_text(encoding="utf-8"))
    return app


def offline_store():
    path = root / "data" / "local.sqlite3"
    path.parent.mkdir(exist_ok=True)
    store = order_store(sqlite_path=path)
    if not path.exists() or path.stat().st_size == 0:
        store.initialize()
    return store


def start_server():
    """Поднять учебную базу через Compose. Пароль не записывается в проект."""
    password, accepted = QInputDialog.getText(
        None, "Локальный сервер PostgreSQL",
        "Задайте пароль для новой базы. Если база уже создана,\n"
        "введите прежний пароль. Сохраните его для следующего запуска.",
        QLineEdit.Password,
    )
    if not accepted:
        return False
    if not password.strip():
        raise ValueError("Пароль PostgreSQL не должен быть пустым.")
    os.environ["PGHOST"] = "127.0.0.1"
    os.environ.setdefault("PGPORT", "55432")
    os.environ["PGPASSWORD"] = password
    try:
        subprocess.run(
            ["docker", "compose", "up", "-d", "--wait", "db"],
            cwd=root, check=True, timeout=600,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(
            "Не удалось запустить контейнер. Убедитесь, что Docker работает, "
            "а порт свободен. Подробности и инструкция — в docs/setup.md."
        ) from error
    return True


def main():
    parser = argparse.ArgumentParser(description="Чудо Обувь · Каталог и заказы")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--init", action="store_true", help="Заполнить пустую базу PostgreSQL и выйти")
    mode.add_argument("--offline", action="store_true", help="Работать с локальной базой SQLite")
    mode.add_argument("--docker", action="store_true", help="Запустить PostgreSQL через Docker Compose")
    args = parser.parse_args()
    app = make_app()
    try:
        if args.docker and not start_server():
            return 0
        store = offline_store() if args.offline else order_store()
        if args.init:
            store.initialize()
            QMessageBox.information(None, "Чудо Обувь", "Таблицы и учебные данные созданы.")
            return 0
        window = main_window(store)
        window.show()
        return app.exec_()
    except Exception as error:
        show_error(None, error)
        return 1


if __name__ == "__main__":
    sys.exit(main())
