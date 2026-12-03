"""Корзина и подтверждение заказа."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QMessageBox,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .common import button, label, money, pairs, photo


class cart_page(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.actor_id = window.user["id"]
        self.staff = window.user["role"] in ("manager", "admin")
        self.lines = {}
        self.limits = {}
        page = QVBoxLayout(self)
        page.setContentsMargins(24, 24, 24, 24)
        page.setSpacing(14)

        header = QHBoxLayout()
        header.addWidget(label("Корзина", "title"))
        header.addStretch()
        header.addWidget(button("К каталогу", lambda: window.navigate(0)))
        page.addLayout(header)

        buyer = QHBoxLayout()
        buyer.addWidget(label("Клиент", "muted"))
        if self.staff:
            self.customer = QComboBox()
            self.customer.setMinimumWidth(420)
            self.customer.setPlaceholderText("Выберите клиента")
            buyer.addWidget(self.customer)
        else:
            buyer.addWidget(label(window.user["full_name"]))
        buyer.addStretch()
        page.addLayout(buyer)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        page.addWidget(self.scroll, 1)
        footer = QHBoxLayout()
        self.count = label("", "muted")
        self.total = label("", "price")
        footer.addWidget(self.count)
        footer.addStretch()
        footer.addWidget(label("Итого", "muted"))
        footer.addWidget(self.total)
        self.submit = button("Оформить заказ", lambda: window.run(self.checkout), "primary")
        footer.addWidget(self.submit)
        page.addLayout(footer)
        self.submit.setEnabled(False)

    def add(self, product, stock, quantity):
        key = stock["id"]
        current = self.lines.get(key)
        if type(quantity) is not int or quantity < 1:
            raise ValueError("Укажите положительное целое количество пар.")
        if current:
            quantity += current["quantity"]
            if current["price"] != product["final_price"]:
                raise ValueError("Цена изменилась. Обновите корзину.")
        if quantity > stock["quantity"]:
            raise ValueError("С учётом корзины превышен остаток выбранного размера.")
        self.limits[key] = stock["quantity"]
        self.lines[key] = {
            "stock_id": key,
            "product_id": product["id"],
            "name": product["name"],
            "image": product["image"],
            "price": product["final_price"],
            "size": stock["size"],
            "quantity": quantity,
        }
        self.render()

    def reload(self, products):
        if self.staff:
            selected = self.customer.currentData() if self.customer.count() else self.actor_id
            customers = self.host.store.customers(self.actor_id)
            self.customer.clear()
            for customer in customers:
                name = f"{customer['full_name']} ({customer['login']})"
                self.customer.addItem(name, customer["id"])
            self.customer.setCurrentIndex(self.customer.findData(selected))

        by_id = {product["id"]: product for product in products}
        wanted = {line["product_id"] for line in self.lines.values()}
        # Читаем каждый размерный ряд один раз и только затем меняем корзину.
        available = {}
        for product_id in wanted.intersection(by_id):
            for size in self.host.store.sizes(product_id):
                available[size["id"]] = size["quantity"]
        changes = []
        for key, line in self.lines.items():
            title = f"{line['name']}, размер {line['size']}"
            limit = available.get(key, 0)
            previous_limit = self.limits[key]
            self.limits[key] = limit
            if not limit:
                if previous_limit:
                    changes.append(f"{title} — нет в наличии. Удалите позицию.")
                continue
            if line["quantity"] > limit:
                changes.append(f"{title} — осталось {pairs(limit)}. Количество уменьшено.")
                line["quantity"] = limit
            price = by_id[line["product_id"]]["final_price"]
            if price != line["price"]:
                changes.append(
                    f"{title} — цена изменилась с {money(line['price'])} до {money(price)}."
                )
                line["price"] = price
        self.render()
        if changes:
            QMessageBox.warning(self, "Изменения в корзине", "\n".join(changes))

    def render(self):
        body = QWidget()
        body.setObjectName("page")
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(10)
        if not self.lines:
            rows.addStretch()
            rows.addWidget(label("Добавьте обувь из каталога", "subtitle"), 0, Qt.AlignCenter)
        for key, line in self.lines.items():
            rows.addWidget(self.make_row(key, line))
        rows.addStretch()
        # Отложенное удаление безопасно и при нажатии кнопки внутри строки.
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll.setWidget(body)
        self.update_summary()

    def make_row(self, key, line):
        panel = QFrame()
        panel.setObjectName("panel")
        row = QHBoxLayout(panel)
        row.setContentsMargins(12, 8, 16, 8)
        row.setSpacing(16)
        thumbnail = photo(line["image"], 106, 74)
        thumbnail.setFixedWidth(106)
        row.addWidget(thumbnail)
        details = QVBoxLayout()
        details.setSpacing(4)
        details.setAlignment(Qt.AlignVCenter)
        details.addWidget(label(line["name"], "model", True))
        text = f"Размер {line['size']}   ·   {money(line['price'])} за пару"
        details.addWidget(label(text, "muted"))
        row.addLayout(details, 1)
        amount = label(money(line["quantity"] * line["price"]), "price")
        amount.setMinimumWidth(110)
        amount.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        def change_quantity(value):
            line["quantity"] = value
            amount.setText(money(value * line["price"]))
            self.update_summary()

        limit = self.limits[key]
        if limit:
            count = QSpinBox()
            count.setRange(1, limit)
            count.setValue(line["quantity"])
            count.setMinimumWidth(78)
            count.setAlignment(Qt.AlignCenter)
            count.setAccessibleName("Количество пар")
            count.setToolTip(f"В наличии {pairs(limit)}")
            count.valueChanged.connect(change_quantity)
            row.addWidget(label("Пар", "muted"))
            row.addWidget(count)
        else:
            row.addWidget(label("Нет в наличии", "low"))
        row.addWidget(amount)
        row.addWidget(button("Удалить", lambda: self.remove(key), "danger"))
        return panel

    def remove(self, key):
        del self.lines[key]
        del self.limits[key]
        self.render()

    def update_summary(self):
        count = sum(line["quantity"] for line in self.lines.values())
        amount = sum(line["quantity"] * line["price"] for line in self.lines.values())
        self.count.setText(pairs(count))
        self.total.setText(money(amount))
        self.submit.setEnabled(bool(count) and all(self.limits[key] for key in self.lines))
        self.host.update_count()

    def checkout(self):
        if not self.lines:
            raise ValueError("Корзина пуста.")
        customer_id = self.customer.currentData() if self.staff else self.actor_id
        if customer_id is None:
            raise ValueError("Выберите клиента.")
        name = self.customer.currentText() if self.staff else self.host.user["full_name"]
        prompt = f"Оформить заказ?\n{name}\n{self.count.text()} на {self.total.text()}"
        if not self.host.confirm(prompt):
            return
        # Если сервер отклонил заказ, корзина останется доступной для исправления.
        order_id = self.host.store.create_order(
            self.actor_id, customer_id, list(self.lines.values())
        )
        self.lines.clear()
        self.limits.clear()
        self.render()
        self.host.info(f"Заказ № {order_id} оформлен.")
        self.host.refresh_data(order_id)
        self.host.navigate(2 if self.staff else 0)
