"""Каталог, права доступа и операции с заказами «Чудо Обувь»."""

import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path


def previous_month(today: date) -> tuple[date, date]:
    """Первое число прошлого месяца включительно и текущего исключительно."""
    end = today.replace(day=1)
    start = (end - timedelta(days=1)).replace(day=1)
    return start, end


def rubles(kopecks: int) -> Decimal:
    return Decimal(kopecks).scaleb(-2)


def checked_lines(lines):
    """Проверка корзины до записи в БД. Каждая складская позиция уникальна."""
    result = {}
    for line in lines:
        stock_id = line.get("stock_id")
        quantity = line.get("quantity")
        if type(stock_id) is not int or stock_id < 1:
            raise ValueError("Укажите размер товара.")
        if type(quantity) is not int or not 1 <= quantity <= 2_147_483_647:
            raise ValueError("Количество пар должно быть целым положительным числом.")
        if stock_id in result:
            raise ValueError("В корзине дважды указан один и тот же размер модели.")
        try:
            price = Decimal(str(line.get("price")))
        except InvalidOperation as err:
            raise ValueError("В корзине указана неверная цена.") from err
        if not price.is_finite() or price <= 0:
            raise ValueError("В корзине указана неверная цена.")
        result[stock_id] = (quantity, price)
    if not result:
        raise ValueError("В корзине нет товаров.")
    return result


class order_store:
    """Основная БД — PostgreSQL. SQLite используется только по явному выбору."""

    def __init__(self, sqlite_path=None):
        self.sqlite_path = sqlite_path

    def _connect(self):
        if self.sqlite_path is not None:
            connection = sqlite3.connect(self.sqlite_path, timeout=5)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            return connection

        import psycopg2
        from psycopg2.extras import RealDictCursor

        # libpq читает пароль из PGPASSWORD или файла паролей пользователя.
        connection = psycopg2.connect(
            host=os.getenv("PGHOST", "localhost"),
            port=os.getenv("PGPORT", "5432"),
            dbname=os.getenv("PGDATABASE", "chudo_obuv"),
            user=os.getenv("PGUSER", "postgres"),
            connect_timeout=5,
            client_encoding="UTF8",
            cursor_factory=RealDictCursor,
        )
        connection.set_session(isolation_level="REPEATABLE READ")
        return connection

    def initialize(self):
        """Создать и заполнить пустую БД. Удаление старой схемы запрещено."""
        path = Path(__file__).resolve().parents[1] / "db" / "init.sql"
        script = path.read_text(encoding="utf-8")
        with closing(self._connect()) as connection:
            # В файле уже есть BEGIN и COMMIT. При ошибке незавершённая
            # транзакция отменяется при закрытии отдельного подключения.
            if self.sqlite_path is None:
                connection.autocommit = True
                with connection.cursor() as cursor:
                    cursor.execute(script)
                return
            # В автономной базе меняется только синтаксис ключей и дат.
            script = script.replace(
                "INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY",
                "INTEGER PRIMARY KEY AUTOINCREMENT",
            )
            script = script.replace(
                "date_trunc('month', CURRENT_DATE)::date - 1",
                "date('now', 'localtime', 'start of month', '-1 day')",
            )
            script = script.replace("CURRENT_DATE", "(date('now', 'localtime'))")
            connection.executescript(script)

    @contextmanager
    def _transaction(self, write=False):
        # Выход из with connection фиксирует успех и откатывает исключения.
        # Отдельный closing нужен, т.к. контекст транзакции не закрывает БД.
        with closing(self._connect()) as connection:
            with connection, closing(connection.cursor()) as cursor:
                if self.sqlite_path is not None:
                    cursor.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                else:
                    cursor.execute("SET LOCAL statement_timeout = '8s'")
                yield cursor

    def _execute(self, cursor, query, params=()):
        # Обе СУБД получают параметры отдельно от текста запроса.
        if self.sqlite_path is not None:
            query = query.replace("%s", "?")
        cursor.execute(query, params)
        return cursor

    def _today(self, cursor):
        query = "SELECT CURRENT_DATE AS today"
        if self.sqlite_path is not None:
            query = "SELECT date('now', 'localtime') AS today"
        row = self._execute(cursor, query).fetchone()
        return date.fromisoformat(str(row["today"]))

    def authenticate(self, login):
        with self._transaction() as cursor:
            row = self._execute(
                cursor,
                """SELECT u.id, u.full_name, r.name AS role
                   FROM users u JOIN roles r ON r.id = u.role_id
                   WHERE u.login = %s""",
                (login.strip(),),
            ).fetchone()
            return dict(row) if row else None

    def _check_role(self, cursor, actor_id, allowed=("manager", "admin")):
        row = self._execute(
            cursor,
            """SELECT r.name FROM users u JOIN roles r ON r.id = u.role_id
               WHERE u.id = %s""",
            (actor_id,),
        ).fetchone()
        if not row or row["name"] not in allowed:
            raise ValueError("У вас нет прав на эту операцию.")
        return row["name"]

    def customers(self, actor_id):
        with self._transaction() as cursor:
            self._check_role(cursor, actor_id)
            self._execute(cursor, "SELECT id, full_name, login FROM users ORDER BY full_name, id")
            return [dict(row) for row in cursor.fetchall()]

    def _products(self, cursor, today, stock_id=None):
        start, end = previous_month(today)
        # Склад и продажи считаются раздельно. Обычный JOIN с историей
        # повторил бы остаток размера столько раз, сколько его заказывали.
        query = """
            SELECT p.*,
                   (SELECT COALESCE(SUM(s.quantity), 0)
                    FROM stock_items s WHERE s.product_id = p.id) AS quantity,
                   EXISTS (
                       SELECT 1 FROM stock_items s
                       JOIN order_items i ON i.stock_id = s.id
                       JOIN orders o ON o.id = i.order_id
                       WHERE s.product_id = p.id
                         AND o.order_date >= %s AND o.order_date < %s
                   ) AS ordered
            FROM products p
        """
        params = [start.isoformat(), end.isoformat()]
        if stock_id is not None:
            query += " WHERE p.id = (SELECT product_id FROM stock_items WHERE id = %s)"
            params.append(stock_id)
        self._execute(cursor, query + " ORDER BY p.id", params)
        result = []
        for row in cursor.fetchall():
            product = dict(row)
            price = product.pop("price_kopecks")
            product["price"] = rubles(price)
            # Целые копейки. При дробной части ровно 1/2 округляем вверх.
            if not product.pop("ordered"):
                price = (price * 3 + 2) // 4
            product["final_price"] = rubles(price)
            result.append(product)
        return result

    def catalog(self):
        with self._transaction() as cursor:
            return self._products(cursor, self._today(cursor))

    def sizes(self, product_id):
        with self._transaction() as cursor:
            self._execute(
                cursor,
                """SELECT s.id, z.size, s.quantity
                   FROM stock_items s JOIN sizes z ON z.id = s.size_id
                   WHERE s.product_id = %s ORDER BY z.size""",
                (product_id,),
            )
            return [dict(row) for row in cursor.fetchall()]

    def create_order(self, actor_id, customer_id, lines):
        basket = checked_lines(lines)
        with self._transaction(write=True) as cursor:
            role = self._check_role(cursor, actor_id, ("user", "manager", "admin"))
            if role == "user" and actor_id != customer_id:
                raise ValueError("Покупатель может оформить заказ только на своё имя.")
            self._execute(cursor, "SELECT id FROM users WHERE id = %s", (customer_id,))
            if not cursor.fetchone():
                raise ValueError("Выбранный покупатель не найден.")
            today = self._today(cursor)
            query = "INSERT INTO orders (user_id, order_date) VALUES (%s, %s)"
            if self.sqlite_path is None:
                query += " RETURNING id"
            self._execute(cursor, query, (customer_id, today.isoformat()))
            order_id = cursor.fetchone()["id"] if self.sqlite_path is None else cursor.lastrowid

            # Порядок блокировок один для всех корзин. UPDATE проверяет
            # остаток и списывает пары одним действием под блокировкой строки.
            for stock_id in sorted(basket):
                quantity, expected_price = basket[stock_id]
                products = self._products(cursor, today, stock_id)
                if not products:
                    raise ValueError("Товар больше недоступен. Обновите корзину.")
                product = products[0]
                price = product["final_price"]
                if price != expected_price:
                    raise ValueError(f"Цена модели «{product['name']}» изменилась. Обновите корзину.")
                self._execute(
                    cursor,
                    """UPDATE stock_items SET quantity = quantity - %s
                       WHERE id = %s AND quantity >= %s""",
                    (quantity, stock_id, quantity),
                )
                if cursor.rowcount != 1:
                    raise ValueError(f"Недостаточно пар модели «{product['name']}» выбранного размера.")
                self._execute(
                    cursor,
                    """INSERT INTO order_items (order_id, stock_id, quantity, price_kopecks)
                       VALUES (%s, %s, %s, %s)""",
                    (order_id, stock_id, quantity, int(price * 100)),
                )
            return order_id

    def orders(self, actor_id):
        with self._transaction() as cursor:
            self._check_role(cursor, actor_id)
            self._execute(
                cursor,
                """SELECT o.id, o.order_date, u.full_name,
                          SUM(CAST(i.price_kopecks AS BIGINT) * i.quantity) AS total
                   FROM orders o
                   JOIN users u ON u.id = o.user_id
                   JOIN order_items i ON i.order_id = o.id
                   GROUP BY o.id, o.order_date, u.full_name
                   ORDER BY o.order_date DESC, o.id DESC""",
            )
            orders = []
            for row in cursor.fetchall():
                order = dict(row)
                order["order_date"] = date.fromisoformat(str(row["order_date"]))
                order["total"] = rubles(row["total"])
                orders.append(order)
            return orders

    def items(self, actor_id, order_id):
        with self._transaction() as cursor:
            self._check_role(cursor, actor_id)
            self._execute(
                cursor,
                """SELECT i.id, p.name, z.size, i.quantity, i.price_kopecks
                   FROM order_items i
                   JOIN stock_items s ON s.id = i.stock_id
                   JOIN products p ON p.id = s.product_id
                   JOIN sizes z ON z.id = s.size_id
                   WHERE i.order_id = %s ORDER BY i.id""",
                (order_id,),
            )
            items = []
            for row in cursor.fetchall():
                item = dict(row)
                item["price"] = rubles(item.pop("price_kopecks"))
                item["total"] = item["price"] * item["quantity"]
                items.append(item)
            return items

    def update_date(self, actor_id, order_id, order_date):
        if type(order_date) is not date:
            raise ValueError("Выберите корректную дату заказа.")
        with self._transaction(write=True) as cursor:
            self._check_role(cursor, actor_id, ("admin",))
            self._execute(
                cursor,
                "UPDATE orders SET order_date = %s WHERE id = %s",
                (order_date.isoformat(), order_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Заказ не найден. Обновите список.")

    def _remove(self, cursor, order_id, item_id=None):
        # Меняем версию строки даже при удалении одной позиции. Поэтому
        # одновременные удаления из одного заказа в REPEATABLE READ
        # не оставят пустой заказ и не вернут одну пару на склад дважды.
        self._execute(cursor, "UPDATE orders SET order_date = order_date WHERE id = %s", (order_id,))
        if cursor.rowcount != 1:
            raise ValueError("Заказ не найден. Обновите список.")
        self._execute(
            cursor,
            "SELECT id, stock_id, quantity FROM order_items WHERE order_id = %s ORDER BY stock_id",
            (order_id,),
        )
        rows = cursor.fetchall()
        selected = [row for row in rows if item_id is None or row["id"] == item_id]
        if not selected:
            raise ValueError("Позиция не найдена в выбранном заказе.")
        for row in selected:
            self._execute(
                cursor,
                "UPDATE stock_items SET quantity = quantity + %s WHERE id = %s",
                (row["quantity"], row["stock_id"]),
            )
        if len(selected) == len(rows):
            # Связанные позиции удаляются через ON DELETE CASCADE.
            self._execute(cursor, "DELETE FROM orders WHERE id = %s", (order_id,))
        else:
            self._execute(cursor, "DELETE FROM order_items WHERE id = %s", (item_id,))

    def delete_order(self, actor_id, order_id):
        with self._transaction(write=True) as cursor:
            self._check_role(cursor, actor_id)
            self._remove(cursor, order_id)

    def delete_item(self, actor_id, order_id, item_id):
        if item_id is None:
            raise ValueError("Выберите позицию для удаления.")
        with self._transaction(write=True) as cursor:
            self._check_role(cursor, actor_id, ("admin",))
            self._remove(cursor, order_id, item_id)
