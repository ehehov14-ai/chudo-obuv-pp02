BEGIN;
-- Запускать один раз в пустой базе PostgreSQL. Существующие таблицы
-- не удаляются. При совпадении имён транзакция будет отменена.

CREATE TABLE roles (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE CHECK (name IN ('admin', 'manager', 'user'))
);

CREATE TABLE users (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    login TEXT NOT NULL UNIQUE CHECK (trim(login) <> ''),
    full_name TEXT NOT NULL CHECK (trim(full_name) <> '')
);

CREATE TABLE products (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL CHECK (trim(name) <> ''),
    description TEXT NOT NULL,
    manufacturer TEXT NOT NULL,
    category TEXT NOT NULL CHECK (trim(category) <> ''),
    material TEXT NOT NULL,
    image TEXT,
    price_kopecks INTEGER NOT NULL CHECK (price_kopecks > 0)
);

CREATE TABLE sizes (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    size INTEGER NOT NULL UNIQUE CHECK (size > 0)
);

CREATE TABLE stock_items (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    size_id INTEGER NOT NULL REFERENCES sizes(id),
    quantity INTEGER NOT NULL CHECK (quantity >= 0),
    UNIQUE (product_id, size_id)
);

CREATE TABLE orders (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    order_date DATE NOT NULL DEFAULT CURRENT_DATE
);

CREATE TABLE order_items (
    id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    stock_id INTEGER NOT NULL REFERENCES stock_items(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    price_kopecks INTEGER NOT NULL CHECK (price_kopecks > 0),
    UNIQUE (order_id, stock_id)
);

CREATE INDEX orders_by_date ON orders (order_date);
CREATE INDEX items_by_stock ON order_items (stock_id);

-- В новой базе идентификаторы в каждой таблице начинаются с единицы.
INSERT INTO roles (name) VALUES ('admin'), ('manager'), ('user');
INSERT INTO users (role_id, login, full_name) VALUES
    (1, 'admin',   'Шамшиев Шайбек Асылбекович'),
    (2, 'manager', 'Волкова Ольга Петровна'),
    (3, 'user',    'Иванов Артём Павлович'),
    (3, 'anna',    'Соколова Анна Олеговна');

INSERT INTO products (name, description, manufacturer, category, material, image, price_kopecks) VALUES
    ('Ретро', 'Белые кроссовки с зелёными вставками. Низкая посадка и гибкая резиновая подошва.',
     'Линия', 'Кроссовки', 'Кожа, резина', '1.png', 640000),
    ('Дюна', 'Беговая модель песочного цвета. Сетчатый верх и амортизирующая подошва.',
     'Вектор', 'Кроссовки', 'Текстиль, ЭВА', '2.png', 920000),
    ('Челси', 'Чёрные кожаные ботинки с эластичными вставками по бокам.',
     'Линия', 'Ботинки', 'Кожа, резина', '3.png', 1040000),
    ('Мокко', 'Шоколадные лоферы из мягкой замши на невысоком каблуке.',
     'Форма', 'Лоферы', 'Замша, кожа', '4.png', 740000),
    ('Вишня', 'Бордовые туфли с закруглённым носком и ремешком на подъёме.',
     'Форма', 'Туфли', 'Кожа, полиуретан', '5.png', 860000),
    ('Марина', 'Высокие тёмно-синие кеды на шнуровке. Верх из плотного хлопкового полотна.',
     'Вектор', 'Кеды', 'Хлопок, резина', '6.png', 452000),
    ('Соната', 'Бежевые балетки с мягкой подкладкой и тонкой подошвой.',
     'Линия', 'Балетки', 'Кожа, текстиль', NULL, 320000);

INSERT INTO sizes (size) VALUES (36), (37), (38), (39), (40), (41), (42), (43), (44);

-- Остатки приведены уже после двух тестовых покупок.
INSERT INTO stock_items (product_id, size_id, quantity) VALUES
    (1, 3, 2), (1, 4, 0), (1, 5, 4), (1, 6, 3), (1, 7, 2), (1, 8, 1),
    (2, 4, 2), (2, 5, 2), (2, 6, 0), (2, 7, 3), (2, 8, 1), (2, 9, 1),
    (3, 5, 0), (3, 6, 1), (3, 7, 2), (3, 8, 0),
    (4, 4, 2), (4, 5, 3), (4, 6, 0), (4, 7, 2),
    (5, 1, 1), (5, 2, 2), (5, 3, 3), (5, 4, 2),
    (6, 3, 2), (6, 4, 0), (6, 5, 1), (6, 6, 2), (6, 7, 1),
    (7, 1, 0), (7, 2, 0), (7, 3, 0), (7, 4, 0);

INSERT INTO orders (user_id, order_date) VALUES
    (3, date_trunc('month', CURRENT_DATE)::date - 1),
    (4, CURRENT_DATE);

-- В истории остаются цены на дату покупки даже после изменения цен в каталоге.
INSERT INTO order_items (order_id, stock_id, quantity, price_kopecks) VALUES
    (1, 3,  1, 480000),
    (1, 18, 1, 555000),
    (2, 7,  1, 690000);
COMMIT;
