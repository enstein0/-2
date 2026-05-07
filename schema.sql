PRAGMA foreign_keys = ON;

CREATE TABLE user (
    user_id TEXT PRIMARY KEY,
    user_name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE
);

CREATE TABLE item (
    item_id TEXT PRIMARY KEY,
    item_name TEXT NOT NULL,
    category TEXT NOT NULL,
    price REAL NOT NULL CHECK(price > 0),
    status INTEGER NOT NULL DEFAULT 0 CHECK(status IN (0, 1)),
    seller_id TEXT NOT NULL,
    FOREIGN KEY (seller_id) REFERENCES user(user_id)
);

CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL UNIQUE,
    buyer_id TEXT NOT NULL,
    order_date TEXT NOT NULL,
    FOREIGN KEY (item_id) REFERENCES item(item_id),
    FOREIGN KEY (buyer_id) REFERENCES user(user_id)
);

CREATE VIEW sold_item_view AS
    SELECT i.item_name, o.buyer_id
    FROM item i JOIN orders o ON i.item_id = o.item_id;

CREATE VIEW unsold_item_view AS
    SELECT item_id, item_name, category, price, seller_id
    FROM item
    WHERE status = 0;
