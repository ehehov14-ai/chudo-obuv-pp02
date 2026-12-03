"""Каталог, совместные фильтры и выбор размера."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLineEdit, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from .common import button, label, money, pairs, photo


def filter_products(products, query, category, order):
    query = query.strip().casefold()
    result = []
    for product in products:
        if category and product["category"] != category:
            continue
        matches = any(query in product[key].casefold() for key in ("name", "description"))
        if matches:
            result.append(product)
    if order:
        result.sort(key=lambda row: row["final_price"], reverse=order == 2)
    return result


def price_row(product):
    row = QHBoxLayout()
    row.addWidget(label(money(product["final_price"]), "price"))
    if product["final_price"] < product["price"]:
        row.addWidget(label(money(product["price"]), "old"))
    row.addStretch()
    count = product["quantity"]
    row.addWidget(label(pairs(count), "low" if count <= 3 else "stock"))
    return row


class product_card(QFrame):
    def __init__(self, product, open_details):
        super().__init__()
        self.open_details = open_details
        self.setObjectName("sparse" if product["quantity"] <= 3 else "card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(product["name"])
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 10, 16, 13)
        box.setSpacing(4)
        frame = photo(product["image"], 250, 126)
        if product["final_price"] < product["price"]:
            tag = label("−25%", "discount")
            tag.setParent(frame)
            tag.move(5, 5)
            tag.adjustSize()
        box.addWidget(frame)
        box.addWidget(label(product["category"] + "   /   " + product["manufacturer"], "meta"))
        box.addWidget(label(product["name"], "model", True))
        box.addWidget(label(product["material"], "material", True))
        box.addSpacing(3)
        box.addLayout(price_row(product))

    # Имена этих двух обработчиков задаёт API Qt.
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.open_details()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.open_details()
        else:
            super().keyPressEvent(event)


class product_dialog(QDialog):
    def __init__(self, host, product, sizes):
        super().__init__(host)
        self.host = host
        self.product = product
        self.stock = None
        self.setWindowTitle("Чудо Обувь · " + product["name"])
        self.setMinimumWidth(730)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)
        top = QHBoxLayout()
        top.setSpacing(24)
        top.addWidget(photo(product["image"], 325, 215), 1)
        info = QVBoxLayout()
        info.setSpacing(7)
        info.addWidget(label(product["category"] + "   /   " + product["manufacturer"], "muted"))
        info.addWidget(label(product["name"], "title", True))
        info.addWidget(label(product["description"], "", True))
        info.addWidget(label("Состав · " + product["material"], "muted", True))
        info.addStretch()
        info.addLayout(price_row(product))
        top.addLayout(info, 1)
        layout.addLayout(top)
        layout.addWidget(label("Размер и остаток", "subtitle"))
        self.group = QButtonGroup(self)
        grid = QGridLayout()
        first = None
        for index, stock in enumerate(sizes):
            in_cart = host.cart.lines.get(stock["id"], {}).get("quantity", 0)
            remaining = max(0, stock["quantity"] - in_cart)
            choice = button(str(stock["size"]), lambda s=stock: self.select(s), "size")
            choice.setCheckable(True)
            choice.setAutoDefault(False)
            choice.setEnabled(remaining > 0)
            self.group.addButton(choice, stock["id"])
            if first is None and remaining:
                first = choice
            row, column = divmod(index, 6)
            count = label(pairs(stock["quantity"]), "meta")
            count.setAlignment(Qt.AlignCenter)
            grid.addWidget(choice, row * 2, column)
            grid.addWidget(count, row * 2 + 1, column)
        layout.addLayout(grid)
        self.hint = label("", "muted")
        layout.addWidget(self.hint)
        actions = QHBoxLayout()
        actions.addWidget(label("Количество"))
        self.quantity = QSpinBox()
        self.quantity.setRange(0, 0)
        self.quantity.setMinimumWidth(85)
        self.quantity.setEnabled(first is not None)
        actions.addWidget(self.quantity)
        actions.addStretch()
        actions.addWidget(button("Закрыть", self.reject))
        self.buy = button("В корзину", lambda: host.run(self.add), "primary")
        self.buy.setDefault(True)
        self.buy.setEnabled(first is not None)
        actions.addWidget(self.buy)
        layout.addLayout(actions)
        if first is not None:
            first.click()
        elif any(stock["quantity"] for stock in sizes):
            self.hint.setText("Все доступные пары уже в корзине.")
        else:
            self.hint.setText("Этой модели сейчас нет на складе.")

    def select(self, stock):
        self.stock = stock
        in_cart = self.host.cart.lines.get(stock["id"], {}).get("quantity", 0)
        remaining = stock["quantity"] - in_cart
        self.quantity.setRange(1, remaining)
        self.quantity.setValue(1)
        self.hint.setText(
            f"Размер {stock['size']}    ·    В корзине {in_cart}    ·    Можно добавить {remaining}"
        )

    def add(self):
        self.quantity.interpretText()
        self.host.cart.add(self.product, self.stock, self.quantity.value())
        self.accept()


class catalog_page(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.products = []
        self.cards = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 12)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.addWidget(label("Каталог обуви", "title"))
        header.addStretch()
        self.count = label("", "muted")
        header.addWidget(self.count)
        layout.addLayout(header)
        filters = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Поиск по названию и описанию")
        self.category = QComboBox()
        self.category.setMinimumWidth(180)
        self.sort = QComboBox()
        self.sort.addItems(["Порядок каталога", "Сначала дешевле", "Сначала дороже"])
        self.sort.setMinimumWidth(198)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.category)
        filters.addWidget(self.sort)
        layout.addLayout(filters)
        self.view = QScrollArea()
        self.view.setWidgetResizable(True)
        self.view.setFrameShape(QFrame.NoFrame)
        layout.addWidget(self.view)
        self.search.textChanged.connect(self.apply_filters)
        self.category.currentIndexChanged.connect(self.apply_filters)
        self.sort.currentIndexChanged.connect(self.apply_filters)

    def reload(self, products):
        self.products = sorted(products, key=lambda p: p["id"])
        selected = self.category.currentData()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem("Все категории")
        for name in sorted({p["category"] for p in products}):
            self.category.addItem(name, name)
        self.category.setCurrentIndex(max(0, self.category.findData(selected)))
        self.category.blockSignals(False)
        self.apply_filters()

    def apply_filters(self):
        visible = filter_products(
            self.products, self.search.text(), self.category.currentData(), self.sort.currentIndex()
        )
        container = QWidget()
        container.setObjectName("page")
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setSpacing(14)
        self.cards.clear()
        for column in range(3):
            grid.setColumnStretch(column, 1)
        for index, product in enumerate(visible):
            card = product_card(product, lambda p=product: self.host.run(lambda: self.show_product(p)))
            self.cards[product["id"]] = card
            grid.addWidget(card, index // 3, index % 3)
        if not visible:
            grid.addWidget(label("Моделей по этому запросу нет."), 0, 0, 1, 3)
        grid.setRowStretch(grid.rowCount(), 1)
        self.view.setWidget(container)
        self.count.setText(f"Моделей {len(visible)} из {len(self.products)}")

    def show_product(self, product):
        sizes = self.host.store.sizes(product["id"])
        product = dict(product, quantity=sum(row["quantity"] for row in sizes))
        dialog = product_dialog(self.host, product, sizes)
        accepted = dialog.exec_()
        dialog.deleteLater()
        if accepted:
            self.host.info("Товар добавлен в корзину.")
