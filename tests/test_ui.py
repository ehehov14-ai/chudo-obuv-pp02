"""Проверка виджетов без дисплея. Для каждого окна создаётся отдельная SQLite."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import psycopg2
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QLabel, QMessageBox

from src.__main__ import make_app
from src.catalog import product_dialog
from src.common import photo
from src.store import order_store
from src.window import main_window


class interface_tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = make_app()

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = order_store(Path(temp.name) / "test.sqlite3")
        self.store.initialize()
        self.window = main_window(self.store)
        self.window.show()
        self.addCleanup(self.window.close)
        # Тест не должен ждать нажатия кнопок в модальном окне.
        self.messages = []
        self.window.info = self.messages.append
        self.window.confirm = lambda message: True
        for name in ("warning", "critical"):
            mock = patch.object(QMessageBox, name, return_value=QMessageBox.Ok)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)

    def login(self, login):
        self.window.login.setText(login)
        QTest.keyClick(self.window.login, Qt.Key_Return)
        self.app.processEvents()
        self.critical.assert_not_called()

    def test_login_and_tabs(self):
        self.login("unknown")
        self.warning.assert_called_once()
        self.assertIsNone(self.window.user)
        for login, count in (("user", 2), ("manager", 3), ("admin", 3)):
            with self.subTest(login=login):
                self.login(login)
                self.assertEqual(self.window.stack.count(), count)
                self.assertEqual(hasattr(self.window.orders, "edit_button"), login == "admin")
                name = self.window.centralWidget().findChild(QLabel, "identity")
                self.assertEqual(name.text(), self.window.user["full_name"])
                self.window.sign_out()

    def test_filters_and_missing_image(self):
        self.login("user")
        page = self.window.catalog
        self.assertEqual(page.cards[3].objectName(), "sparse")
        image = page.cards[7].findChild(QLabel, "photo").pixmap().toImage()
        self.assertFalse(image.isNull())
        fallback = photo("missing.png", 250, 126)
        self.assertEqual(image, fallback.pixmap().toImage())
        page.category.setCurrentText("Кроссовки")
        page.sort.setCurrentIndex(2)
        self.assertEqual(list(page.cards), [2, 1])
        page.search.setText("ПЕСОЧНОГО")
        self.assertEqual(list(page.cards), [2])
        page.search.setText("РеТрО")
        self.assertEqual(list(page.cards), [1])
        page.category.setCurrentText("Лоферы")
        self.assertFalse(page.cards)

    def test_purchase(self):
        self.login("admin")
        window = self.window
        cart = window.cart
        retro, dune = window.catalog.products[:2]
        with patch.object(window.catalog, "show_product") as show:
            QTest.mouseClick(window.catalog.cards[2], Qt.LeftButton)
            show.assert_called_once_with(dune)
        for product, stock_id, count in ((retro, 3, 1), (dune, 10, 2)):
            dialog = product_dialog(window, product, self.store.sizes(product["id"]))
            dialog.group.button(stock_id).click()
            dialog.quantity.setValue(count)
            dialog.buy.click()
        dialog = product_dialog(window, dune, self.store.sizes(2))
        self.assertFalse(dialog.group.button(9).isEnabled())
        dialog.group.button(10).click()
        self.assertEqual(dialog.quantity.maximum(), 1)
        self.assertEqual(cart.total.text(), "20 200 ₽")
        window.nav.button(1).click()
        cart.customer.setCurrentIndex(cart.customer.findData(3))
        cart.submit.click()
        self.critical.assert_not_called()
        self.warning.assert_not_called()
        self.assertEqual(window.stack.currentWidget(), window.orders)
        self.assertFalse(cart.lines)
        self.assertEqual(window.orders.order_rows[0]["total"], 20200)
        self.assertEqual(len(window.orders.item_rows), 2)
        self.assertEqual(window.catalog.products[1]["quantity"], 7)
        window.orders.delete_button.click()
        self.assertEqual(window.catalog.products[1]["quantity"], 9)

    def test_database_error(self):
        self.window.login.setText("admin")
        with patch.object(self.store, "authenticate", side_effect=psycopg2.OperationalError):
            self.window.run(self.window.sign_in)
        self.critical.assert_called_once()
        self.assertIn("PostgreSQL", self.critical.call_args.args[2])
        self.assertIsNone(self.window.user)
        self.assertTrue(self.window.isVisible())
        self.critical.reset_mock()
        self.login("user")
        self.assertEqual(self.window.user["role"], "user")
