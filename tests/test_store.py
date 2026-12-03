"""Проверки хранилища «Чудо Обувь».

Из корня проекта выполните python -m unittest discover -s tests -v.
По умолчанию каждый тест получает новый временный файл SQLite.
Для PostgreSQL задайте CHUDO_TEST_POSTGRES=1 и параметры подключения PG*.
В выбранной базе должны быть разрешены создание и удаление собственных схем.
"""

import os
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from src.store import order_store, previous_month


class calendar_tests(unittest.TestCase):
    def test_calendar(self):
        """Переход через Новый год и февраль високосного года."""
        self.assertEqual(previous_month(date(2025, 1, 15)), (date(2024, 12, 1), date(2025, 1, 1)))
        self.assertEqual(previous_month(date(2024, 3, 31)), (date(2024, 2, 1), date(2024, 3, 1)))


class store_tests(unittest.TestCase):
    def setUp(self):
        self.postgres = os.environ.get("CHUDO_TEST_POSTGRES") == "1"
        if self.postgres:
            self.prepare_postgres()
        else:
            temp = TemporaryDirectory()
            self.addCleanup(temp.cleanup)
            self.store = order_store(sqlite_path=Path(temp.name) / "test.sqlite")
        self.store.initialize()
        self.admin = self.store.authenticate("admin")["id"]
        self.manager = self.store.authenticate("manager")["id"]
        self.user = self.store.authenticate("user")["id"]

    def prepare_postgres(self):
        from psycopg2 import sql

        # Схема public не входит в путь поиска. При любой ошибке подготовки
        # addCleanup удаляет только что созданную схему с уникальным именем.
        schema = "chudo_test_" + uuid4().hex
        connection = order_store()._connect()
        self.addCleanup(connection.close)
        connection.autocommit = True
        cursor = connection.cursor()
        self.addCleanup(cursor.close)
        name = sql.Identifier(schema)
        cursor.execute(sql.SQL("CREATE SCHEMA {}").format(name))
        self.addCleanup(cursor.execute, sql.SQL("DROP SCHEMA {} CASCADE").format(name))
        options = patch.dict(os.environ, PGOPTIONS="-c search_path=" + schema)
        options.start()
        self.addCleanup(options.stop)
        self.store = order_store()
        with closing(self.store._connect()) as check, check.cursor() as check_cursor:
            check_cursor.execute("SHOW search_path")
            self.assertEqual(check_cursor.fetchone()["search_path"], schema)

    def product(self, product_id):
        return next(p for p in self.store.catalog() if p["id"] == product_id)

    def line(self, product_id, quantity=1):
        size = next(row for row in self.store.sizes(product_id) if row["quantity"] >= quantity)
        return {
            "stock_id": size["id"],
            "quantity": quantity,
            "price": self.product(product_id)["final_price"],
        }

    def orders(self):
        orders = {order["id"]: order for order in self.store.orders(self.manager)}
        # Пустой заказ может не попасть в выдачу с INNER JOIN.
        # Проверяем также число записей непосредственно в таблице.
        with closing(self.store._connect()) as connection, closing(connection.cursor()) as cursor:
            cursor.execute("SELECT COUNT(*) AS count_orders FROM orders")
            self.assertEqual(len(orders), cursor.fetchone()["count_orders"])
        return orders

    def test_login(self):
        """Вход по существующему логину и отказ для неизвестного."""
        self.assertIsNone(self.store.authenticate("unknown_login"))
        for login in ("admin", "manager", "user"):
            person = self.store.authenticate(login)
            self.assertEqual(person["role"], login)
            self.assertTrue(person["full_name"].strip())

    def test_catalog(self):
        """Цена зависит от истории заказов, остаток суммируется по размерам."""
        for product in self.store.catalog():
            with self.subTest(product=product["name"]):
                rows = self.store.sizes(product["id"])
                self.assertEqual(product["quantity"], sum(row["quantity"] for row in rows))
                self.assertIsInstance(product["final_price"], Decimal)
        self.assertEqual(self.product(1)["final_price"], Decimal("6400.00"))
        self.assertEqual(self.product(2)["final_price"], Decimal("6900.00"))
        self.assertEqual(self.product(3)["quantity"], 3)
        self.assertEqual(self.product(7)["quantity"], 0)

    def test_month_boundaries(self):
        """Перенос заказа через границы месяца не меняет уже уплаченную цену."""
        line = self.line(2)
        order_id = self.store.create_order(self.user, self.user, [line])
        today = self.orders()[order_id]["order_date"]
        end = today.replace(day=1)
        last = end - timedelta(days=1)
        start = last.replace(day=1)
        days = [(start - timedelta(days=1), 6900), (start, 9200), (last, 9200), (end, 6900)]
        for day, expected_price in days:
            with self.subTest(day=day):
                self.store.update_date(self.admin, order_id, day)
                self.assertEqual(self.orders()[order_id]["order_date"], day)
                self.assertEqual(self.product(2)["final_price"], expected_price)
                self.assertEqual(self.store.items(self.admin, order_id)[0]["price"], line["price"])
                if expected_price != line["price"]:
                    with self.assertRaises(ValueError):
                        self.store.create_order(self.user, self.user, [line])

    def test_create_and_delete_order(self):
        """Менеджер заказывает для клиента, при удалении все пары возвращаются."""
        before = [self.store.sizes(1), self.store.sizes(2)]
        lines = [self.line(1, 2), self.line(2)]
        order_id = self.store.create_order(self.manager, self.user, lines)
        order = self.orders()[order_id]
        self.assertEqual(order["full_name"], self.store.authenticate("user")["full_name"])
        self.assertEqual(order["total"], 6400 * 2 + 6900)
        items = self.store.items(self.manager, order_id)
        self.assertEqual(len(items), 2)
        self.assertEqual(sum(item["total"] for item in items), order["total"])
        self.assertEqual(self.product(1)["quantity"], 10)
        self.assertEqual(self.product(2)["quantity"], 8)
        self.store.delete_order(self.manager, order_id)
        self.assertNotIn(order_id, self.orders())
        self.assertEqual([self.store.sizes(1), self.store.sizes(2)], before)

    def test_delete_items(self):
        """Администратор удаляет позиции по одной. Пустой заказ удаляется."""
        before = [self.store.sizes(1), self.store.sizes(2)]
        order_id = self.store.create_order(self.user, self.user, [self.line(1), self.line(2)])
        first, second = self.store.items(self.admin, order_id)
        self.store.delete_item(self.admin, order_id, first["id"])
        self.assertEqual(self.orders()[order_id]["total"], second["total"])
        self.assertEqual(self.store.items(self.manager, order_id), [second])
        self.store.delete_item(self.admin, order_id, second["id"])
        self.assertNotIn(order_id, self.orders())
        self.assertEqual([self.store.sizes(1), self.store.sizes(2)], before)

    def test_permissions(self):
        """Ограничения ролей действуют и при обращении без интерфейса."""
        before = self.orders()
        order_id = next(iter(before))
        item_id = self.store.items(self.manager, order_id)[0]["id"]
        other_user = self.store.authenticate("anna")["id"]
        requests = [
            (self.store.orders, self.user),
            (self.store.items, self.user, order_id),
            (self.store.customers, self.user),
            (self.store.delete_order, self.user, order_id),
            (self.store.create_order, self.user, other_user, [self.line(1)]),
            (self.store.update_date, self.manager, order_id, date(2024, 1, 1)),
            (self.store.delete_item, self.manager, order_id, item_id),
        ]
        for method, *args in requests:
            with self.subTest(method=method.__name__), self.assertRaises(ValueError):
                method(*args)
        self.assertEqual(self.orders(), before)

    def test_validation(self):
        """Пустая корзина, некорректное количество и старая цена отклоняются."""
        line = self.line(1)
        before = self.orders(), self.store.sizes(1)
        baskets = [[], [dict(line, price=line["price"] - 1)]]
        # Пять пар есть в сумме по модели, но ни в одном из размеров.
        for quantity in (0, -1, "два", 5):
            baskets.append([dict(line, quantity=quantity)])
        for basket in baskets:
            with self.subTest(basket=basket), self.assertRaises(ValueError):
                self.store.create_order(self.user, self.user, basket)
        self.assertEqual((self.orders(), self.store.sizes(1)), before)

    def test_rollback_during_insert(self):
        """Ошибка БД на второй позиции откатывает заказ и списание пар."""
        # Триггер действует только внутри временной тестовой базы или схемы.
        # До ошибки первая позиция уже записана в текущей транзакции.
        if self.postgres:
            import psycopg2

            error = psycopg2.Error
            trigger = """
                CREATE FUNCTION fail_second() RETURNS trigger AS $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM order_items WHERE order_id = NEW.order_id) THEN
                        RAISE EXCEPTION 'test_insert_failure';
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
                CREATE TRIGGER stop_insert BEFORE INSERT ON order_items
                FOR EACH ROW EXECUTE FUNCTION fail_second();
            """
        else:
            error = sqlite3.DatabaseError
            trigger = """
                CREATE TRIGGER stop_insert BEFORE INSERT ON order_items
                WHEN EXISTS (SELECT 1 FROM order_items WHERE order_id = NEW.order_id)
                BEGIN
                    SELECT RAISE(ABORT, 'test_insert_failure');
                END;
            """
        with closing(self.store._connect()) as connection, connection:
            connection.cursor().execute(trigger)
        before = self.orders(), self.store.sizes(1), self.store.sizes(2)
        with self.assertRaisesRegex(error, "test_insert_failure"):
            self.store.create_order(self.user, self.user, [self.line(1), self.line(2)])
        self.assertEqual((self.orders(), self.store.sizes(1), self.store.sizes(2)), before)

    def test_last_pair(self):
        """Из двух одновременных попыток купить последнюю пару проходит одна."""
        size = next(row for row in self.store.sizes(1) if row["quantity"] == 1)
        line = dict(self.line(1), stock_id=size["id"])
        before = len(self.orders())
        barrier = Barrier(2)
        allowed_errors = (ValueError,)
        if self.postgres:
            from psycopg2.errors import SerializationFailure

            # PostgreSQL может прервать конкурирующую транзакцию до проверки остатка.
            allowed_errors = (ValueError, SerializationFailure)

        def buy():
            barrier.wait(timeout=10)
            try:
                return self.store.create_order(self.user, self.user, [line])
            except allowed_errors:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(buy), pool.submit(buy)]
            results = [attempt.result(timeout=30) for attempt in attempts]
        self.assertEqual(results.count(None), 1)
        self.assertEqual(len(self.orders()), before + 1)
        quantities = {row["id"]: row["quantity"] for row in self.store.sizes(1)}
        self.assertEqual(quantities[size["id"]], 0)


if __name__ == "__main__":
    unittest.main()
