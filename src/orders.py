"""Список заказов и состав выбранного заказа."""

from PyQt5.QtCore import QDate, QLocale, Qt
from PyQt5.QtWidgets import (
    QAbstractItemView,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .common import money


def make_table(headers, text_column, price_columns):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(40)
    header = table.horizontalHeader()
    header.setMinimumSectionSize(120)
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    header.setSectionResizeMode(text_column, QHeaderView.Stretch)
    for column in range(len(headers)):
        if column == text_column:
            alignment = Qt.AlignLeft
        elif column in price_columns:
            alignment = Qt.AlignRight
        else:
            alignment = Qt.AlignHCenter
        table.horizontalHeaderItem(column).setTextAlignment(alignment | Qt.AlignVCenter)
    return table


def selected_record(table, records):
    rows = table.selectionModel().selectedRows()
    if not rows:
        return None
    return records[rows[0].row()]


def fill_table(table, records, format_row, selected_id):
    # Во время перестроения таблицы выбор временно сбрасывается. Блокировка
    # сигналов не даёт прочитать позицию из ещё не заполненной строки.
    previous = table.blockSignals(True)
    try:
        table.setRowCount(0)
        table.setRowCount(len(records))
        selected_row = 0
        for row, record in enumerate(records):
            if record["id"] == selected_id:
                selected_row = row
            for column, value in enumerate(format_row(record)):
                cell = QTableWidgetItem(str(value))
                cell.setToolTip(str(value))
                cell.setTextAlignment(table.horizontalHeaderItem(column).textAlignment())
                table.setItem(row, column, cell)
        if records:
            table.setCurrentCell(selected_row, 0)
            table.scrollToItem(table.item(selected_row, 0))
    finally:
        table.blockSignals(previous)


def order_values(order):
    return (
        order["id"],
        order["order_date"].strftime("%d.%m.%Y"),
        order["full_name"],
        money(order["total"]),
    )


def item_values(item):
    return (
        item["name"],
        item["size"],
        item["quantity"],
        money(item["price"]),
        money(item["total"]),
    )


class orders_page(QWidget):
    def __init__(self, window):
        super().__init__()
        self.host = window
        self.actor_id = window.user["id"]
        self.is_admin = window.user["role"] == "admin"
        self.order_rows = []
        self.item_rows = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        tools = QHBoxLayout()
        title = QLabel("Заказы")
        title.setObjectName("title")
        tools.addWidget(title)
        tools.addStretch()
        if self.is_admin:
            self.edit_button = self.add_button(tools, "Изменить дату", self.edit_date)
        self.delete_button = self.add_button(
            tools, "Удалить заказ", self.delete_order, "danger"
        )
        self.add_button(tools, "Новый заказ", self.host.new_order, "primary")
        layout.addLayout(tools)
        self.order_table = make_table(
            ["№ заказа", "Дата", "Клиент", "Сумма"], 2, [3]
        )
        layout.addWidget(self.order_table, 3)

        details = QHBoxLayout()
        self.detail_title = QLabel()
        self.detail_title.setObjectName("subtitle")
        details.addWidget(self.detail_title)
        details.addStretch()
        self.total_label = QLabel()
        self.total_label.setObjectName("subtitle")
        details.addWidget(self.total_label)
        if self.is_admin:
            self.remove_button = self.add_button(
                details, "Удалить позицию", self.delete_item, "danger"
            )
        layout.addLayout(details)
        self.item_table = make_table(
            ["Товар", "Размер", "Пар", "Цена за пару", "Сумма"], 0, [3, 4]
        )
        layout.addWidget(self.item_table, 2)
        self.order_table.itemSelectionChanged.connect(
            lambda: self.host.run(self.load_items)
        )
        self.item_table.itemSelectionChanged.connect(self.update_buttons)
        self.update_buttons()

    def add_button(self, layout, label, action, style=""):
        button = QPushButton(label)
        button.setObjectName(style)
        button.clicked.connect(lambda: self.host.run(action))
        layout.addWidget(button)
        return button

    def update_buttons(self):
        has_order = bool(self.order_table.selectionModel().selectedRows())
        self.delete_button.setEnabled(has_order)
        if self.is_admin:
            self.edit_button.setEnabled(has_order)
            has_item = bool(self.item_table.selectionModel().selectedRows())
            self.remove_button.setEnabled(has_order and has_item)

    def reload(self, selected_id=None):
        order = selected_record(self.order_table, self.order_rows)
        item = selected_record(self.item_table, self.item_rows)
        if selected_id is None and order:
            selected_id = order["id"]
        self.order_rows = self.host.store.orders(self.actor_id)
        fill_table(self.order_table, self.order_rows, order_values, selected_id)
        self.load_items(item["id"] if item else None)

    def load_items(self, selected_id=None):
        order = selected_record(self.order_table, self.order_rows)
        # Убираем прежний состав до запроса, чтобы при ошибке БД не показать
        # позиции одного клиента под номером заказа другого клиента.
        self.item_table.setRowCount(0)
        self.item_rows = []
        self.total_label.clear()
        self.update_buttons()
        if not order:
            title = "Выберите заказ" if self.order_rows else "Заказов пока нет"
            self.detail_title.setText(title)
            return
        self.detail_title.setText(f"Состав заказа № {order['id']}")
        self.item_rows = self.host.store.items(self.actor_id, order["id"])
        fill_table(self.item_table, self.item_rows, item_values, selected_id)
        total = sum(row["total"] for row in self.item_rows)
        self.total_label.setText(f"Итого  {money(total)}")
        self.update_buttons()

    def delete_order(self):
        order = selected_record(self.order_table, self.order_rows)
        if not order:
            return
        prompt = (
            f"Удалить заказ № {order['id']} на {money(order['total'])}?\n"
            "Все пары вернутся на склад."
        )
        if self.host.confirm(prompt):
            self.host.store.delete_order(self.actor_id, order["id"])
            self.host.refresh_data()

    def delete_item(self):
        order = selected_record(self.order_table, self.order_rows)
        item = selected_record(self.item_table, self.item_rows)
        if not self.is_admin or not order or not item:
            return
        prompt = (
            f"Удалить «{item['name']}» (размер {item['size']}) "
            f"из заказа № {order['id']}?\n"
            "Товар вернётся на склад."
        )
        if len(self.item_rows) == 1:
            prompt += "\nЭто последняя позиция. Сам заказ тоже будет удалён."
        if self.host.confirm(prompt):
            self.host.store.delete_item(self.actor_id, order["id"], item["id"])
            self.host.refresh_data()

    def edit_date(self):
        order = selected_record(self.order_table, self.order_rows)
        if not self.is_admin or not order:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Дата заказа № {order['id']}")
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Новая дата заказа"))
        field = QDateEdit(QDate(order["order_date"]))
        field.setLocale(QLocale(QLocale.Russian, QLocale.Russia))
        field.setCalendarPopup(True)
        field.setDisplayFormat("dd.MM.yyyy")
        layout.addWidget(field)
        buttons = QHBoxLayout()
        cancel = QPushButton("Отмена")
        cancel.clicked.connect(dialog.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Сохранить")
        save.setObjectName("primary")
        save.setDefault(True)
        save.clicked.connect(dialog.accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        result = dialog.exec_()
        dialog.deleteLater()
        if result == QDialog.Accepted:
            new_date = field.date().toPyDate()
            if new_date != order["order_date"]:
                self.host.store.update_date(self.actor_id, order["id"], new_date)
                self.host.refresh_data()
