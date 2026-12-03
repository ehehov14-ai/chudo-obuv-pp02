"""Главное окно, вход по логину и обработка ошибок."""

import sqlite3
import traceback

import psycopg2
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QFrame, QHBoxLayout, QLineEdit, QMainWindow,
    QMessageBox, QStackedWidget, QVBoxLayout, QWidget,
)

from .cart import cart_page
from .catalog import catalog_page
from .common import button, label, photo
from .orders import orders_page

role_names = {"admin": "Администратор", "manager": "Менеджер", "user": "Покупатель"}


def show_error(parent, error):
    if isinstance(error, ValueError):
        QMessageBox.warning(parent, "Проверьте данные", str(error))
        return
    if isinstance(error, psycopg2.Error):
        if error.pgcode in ("40001", "40P01", "57014"):
            message = "Данные изменились или сервер занят. Нажмите «Обновить» и проверьте заказ."
        elif error.pgcode == "42P01":
            message = "Не найдена таблица. Проверьте выбранную базу и выполните db/init.sql."
        elif error.pgcode == "42P07":
            message = "Таблицы уже есть. Для обычного запуска уберите параметр --init."
        elif isinstance(error, psycopg2.OperationalError):
            message = (
                "Нет связи с PostgreSQL. Проверьте сервер, имя базы, порт и пароль. "
                "Если связь прервалась при покупке, проверьте список заказов перед повтором."
            )
        else:
            message = f"PostgreSQL отклонил операцию. Код {error.pgcode or 'не указан'}."
    elif isinstance(error, sqlite3.Error):
        message = f"Проверьте доступ к локальной базе.\n{error}"
    elif isinstance(error, OSError):
        message = f"Не удалось открыть файл.\n{error}"
    else:
        traceback.print_exception(type(error), error, error.__traceback__)
        message = "Не удалось выполнить действие. Подробности выведены в терминал."
    QMessageBox.critical(parent, "Чудо Обувь", message)


class main_window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.mode = "PostgreSQL" if store.sqlite_path is None else "Локально · SQLite"
        self.setWindowTitle("Чудо Обувь · Каталог и заказы")
        self.setMinimumSize(920, 580)
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1180, screen.width() - 48), min(800, screen.height() - 64))
        self.show_login()

    def run(self, callback):
        # Qt вызывает обработчики из цикла событий. Ошибка в запросе
        # должна оставить окно открытым и позволить повторить действие.
        try:
            return callback()
        except Exception as error:
            show_error(QApplication.activeModalWidget() or self, error)

    def info(self, message):
        QMessageBox.information(self, "Чудо Обувь", message)

    def confirm(self, message):
        answer = QMessageBox.question(
            self, "Подтверждение", message,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        return answer == QMessageBox.Yes

    def show_login(self):
        self.user = None
        page = QWidget()
        page.setObjectName("page")
        columns = QHBoxLayout(page)
        columns.setContentsMargins(0, 0, 0, 0)
        left = QFrame()
        left.setObjectName("welcome")
        welcome = QVBoxLayout(left)
        welcome.setContentsMargins(44, 40, 44, 40)
        welcome.addStretch()
        welcome.addWidget(label("Чудо Обувь", "hero"))
        welcome.addWidget(label("Каталог и заказы", "identity"))
        welcome.addSpacing(32)
        welcome.addWidget(photo("1.png", 320, 210))
        welcome.addStretch()
        columns.addWidget(left, 5)
        form = QVBoxLayout()
        form.setContentsMargins(58, 24, 58, 24)
        form.setSpacing(14)
        form.addStretch()
        form.addWidget(label("Вход в систему", "title"))
        form.addWidget(label(self.mode, "muted"))
        form.addSpacing(16)
        form.addWidget(label("Логин"))
        self.login = QLineEdit()
        self.login.setPlaceholderText("Например, user")
        self.login.setMaxLength(128)
        self.login.returnPressed.connect(lambda: self.run(self.sign_in))
        form.addWidget(self.login)
        form.addWidget(button("Войти", lambda: self.run(self.sign_in), "primary"))
        form.addWidget(label("Учебные логины    admin  ·  manager  ·  user", "muted", True))
        form.addStretch()
        columns.addLayout(form, 6)
        self.setCentralWidget(page)
        self.login.setFocus()

    def sign_in(self):
        login = self.login.text().strip()
        if not login:
            raise ValueError("Введите логин.")
        user = self.store.authenticate(login)
        if not user:
            raise ValueError("Пользователь с таким логином не найден.")
        self.user = user
        page = QWidget()
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.stack = QStackedWidget()
        self.catalog = catalog_page(self)
        self.cart = cart_page(self)
        self.orders = None
        self.stack.addWidget(self.catalog)
        self.stack.addWidget(self.cart)
        if user["role"] in ("admin", "manager"):
            self.orders = orders_page(self)
            self.stack.addWidget(self.orders)
        layout.addWidget(self.make_bar())
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(page)
        self.navigate(0)
        self.refresh_data()

    def make_bar(self):
        bar = QFrame()
        bar.setObjectName("bar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(22, 12, 20, 12)
        row.setSpacing(5)
        row.addWidget(label("Чудо Обувь", "brand"))
        row.addSpacing(12)
        self.nav = QButtonGroup(bar)
        titles = ("Каталог", "Корзина", "Заказы")
        for index in range(self.stack.count()):
            tab = button(titles[index], lambda i=index: self.navigate(i), "nav")
            tab.setCheckable(True)
            self.nav.addButton(tab, index)
            row.addWidget(tab)
        update = button("↻", lambda: self.run(self.refresh_data), "nav")
        update.setToolTip("Обновить (F5)")
        update.setAccessibleName("Обновить")
        update.setShortcut("F5")
        row.addWidget(update)
        row.addStretch()
        profile = QVBoxLayout()
        profile.setSpacing(2)
        profile.addWidget(label(self.user["full_name"], "identity"), 0, Qt.AlignRight)
        profile.addWidget(label(role_names[self.user["role"]] + "   /   " + self.mode, "mode"), 0, Qt.AlignRight)
        row.addLayout(profile)
        row.addWidget(button("Выйти", self.sign_out, "nav"))
        return bar

    def navigate(self, index):
        self.stack.setCurrentIndex(index)
        self.nav.button(index).setChecked(True)

    def update_count(self):
        count = sum(line["quantity"] for line in self.cart.lines.values())
        self.nav.button(1).setText(f"Корзина · {count}" if count else "Корзина")

    def refresh_data(self, selected_id=None):
        products = self.store.catalog()
        self.catalog.reload(products)
        self.cart.reload(products)
        if self.orders is not None:
            self.orders.reload(selected_id)

    def new_order(self):
        if self.cart.lines:
            self.info("В корзине уже есть товары. Проверьте их перед оформлением.")
            self.navigate(1)
        else:
            self.catalog.search.clear()
            self.catalog.category.setCurrentIndex(0)
            self.navigate(0)

    def sign_out(self):
        if self.cart.lines and not self.confirm("Выйти из системы? Корзина будет очищена."):
            return
        self.show_login()
