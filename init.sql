CREATE TABLE users (
    user_id SERIAL PRIMARY KEY,
    email VARCHAR(100) NOT NULL,
    tier VARCHAR(20) NOT NULL, -- 'FREE', 'PRO', 'ENTERPRISE'
    country VARCHAR(50) NOT NULL,
    created_at TIMESTAMP NOT NULL
);

CREATE TABLE products(
    product_id SERIAL PRIMARY KEY,
    product_name VARCHAR(100) NOT NULL,
    category VARCHAR(50) NOT NULL,
    price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE orders (
    order_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL,
    status VARCHAR(20) NOT NULL,
    total_amount NUMERIC(10, 2) NOT NULL,
    order_date TIMESTAMP NOT NULL
);

CREATE TABLE order_items (
    item_id SERIAL PRIMARY KEY,
    order_id INT NOT NULL,
    product_id INT NOT NULL,
    quantity INT NOT NULL,
    unit_price NUMERIC(10, 2) NOT NULL
);

-- seed 20,000 Users

INSERT INTO users (email, tier, country, created_at)
SELECT 
    'user_' || i || '@example.com',
    (ARRAY['FREE', 'PRO', 'ENTERPRISE'])[1 + (i % 3)],
    (ARRAY['India', 'USA', 'UK', 'Germany', 'Singapore'])[1 + (i % 5)],
    NOW() - (random() * INTERVAL '730 days')
FROM generate_series(1, 20000) AS s(i);

-- seed 1,000 products
INSERT INTO products (product_name, category, price)
SELECT 
    'Product_' || i,
    (ARRAY['Electronics', 'Books', 'Kitchen', 'Home', 'Music'])[1+(i%5)],
    ROUND((random()*500+10)::numeric, 2)
FROM generate_series(1, 1000) AS s(i);

-- seed 100,000 orders
INSERT INTO orders (user_id, status, total_amount, order_date)
SELECT
    1 + (random() * 19999)::int,
    (ARRAY['PENDING', 'COMPLETED', 'CANCELLED'])[1 + (i % 3)],
    ROUND((random() * 1500 + 20)::numeric, 2),
    NOW() - (random() * INTERVAL '365 days')
FROM generate_series(1, 100000) AS s(i);

-- 5. Seed 250,000 Order Items
INSERT INTO order_items (order_id, product_id, quantity, unit_price)
SELECT
    1 + (random() * 99999)::int,
    1 + (random() * 999)::int,
    1 + (random() * 4)::int,
    ROUND((random() * 300 + 10)::numeric, 2)
FROM generate_series(1, 250000) AS s(i);

-- update planner statistics so EXPLAIN has accurate row counts
ANALYZE;