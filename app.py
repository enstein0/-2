import os
import sqlite3
from datetime import date
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'campus_secondhand.db')
PORT = int(os.environ.get('PORT', '8000'))


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def init_db(reset=False):
    conn = connect()
    cur = conn.cursor()
    if reset:
        cur.executescript('''
        DROP VIEW IF EXISTS sold_item_view;
        DROP VIEW IF EXISTS unsold_item_view;
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS item;
        DROP TABLE IF EXISTS user;
        ''')
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS user (
        user_id TEXT PRIMARY KEY,
        user_name TEXT NOT NULL,
        phone TEXT NOT NULL UNIQUE
    );

    CREATE TABLE IF NOT EXISTS item (
        item_id TEXT PRIMARY KEY,
        item_name TEXT NOT NULL,
        category TEXT NOT NULL,
        price REAL NOT NULL CHECK(price > 0),
        status INTEGER NOT NULL DEFAULT 0 CHECK(status IN (0, 1)),
        seller_id TEXT NOT NULL,
        FOREIGN KEY (seller_id) REFERENCES user(user_id)
    );

    CREATE TABLE IF NOT EXISTS orders (
        order_id TEXT PRIMARY KEY,
        item_id TEXT NOT NULL UNIQUE,
        buyer_id TEXT NOT NULL,
        order_date TEXT NOT NULL,
        FOREIGN KEY (item_id) REFERENCES item(item_id),
        FOREIGN KEY (buyer_id) REFERENCES user(user_id)
    );

    CREATE TRIGGER IF NOT EXISTS trg_order_item_must_exist_unsold
    BEFORE INSERT ON orders
    FOR EACH ROW
    BEGIN
        SELECT CASE
            WHEN (SELECT status FROM item WHERE item_id = NEW.item_id) IS NULL
                THEN RAISE(ABORT, '商品不存在')
            WHEN (SELECT status FROM item WHERE item_id = NEW.item_id) = 1
                THEN RAISE(ABORT, '该商品已售出，不能再次购买')
        END;
    END;

    CREATE TRIGGER IF NOT EXISTS trg_order_after_insert_mark_sold
    AFTER INSERT ON orders
    FOR EACH ROW
    BEGIN
        UPDATE item SET status = 1 WHERE item_id = NEW.item_id;
    END;

    CREATE TRIGGER IF NOT EXISTS trg_no_status_zero_if_order_exists
    BEFORE UPDATE OF status ON item
    FOR EACH ROW
    WHEN NEW.status = 0 AND EXISTS (SELECT 1 FROM orders WHERE item_id = NEW.item_id)
    BEGIN
        SELECT RAISE(ABORT, '已有订单的商品不能改为未售出');
    END;

    CREATE VIEW IF NOT EXISTS sold_item_view AS
        SELECT i.item_name, o.buyer_id
        FROM item i JOIN orders o ON i.item_id = o.item_id;

    CREATE VIEW IF NOT EXISTS unsold_item_view AS
        SELECT item_id, item_name, category, price, seller_id
        FROM item
        WHERE status = 0;
    ''')

    user_count = cur.execute('SELECT COUNT(*) AS c FROM user').fetchone()['c']
    if user_count == 0:
        cur.executemany('INSERT INTO user(user_id,user_name,phone) VALUES(?,?,?)', [
            ('u001', 'ZhangSan', '13800000001'),
            ('u002', 'LiSi', '13800000002'),
            ('u003', 'WangWu', '13800000003'),
            ('u004', 'ZhaoLiu', '13800000004'),
        ])
        cur.executemany('INSERT INTO item(item_id,item_name,category,price,status,seller_id) VALUES(?,?,?,?,?,?)', [
            ('i001', 'CalculusBook', 'Book', 20, 0, 'u001'),
            ('i002', 'DeskLamp', 'DailyGoods', 35, 1, 'u002'),
            ('i003', 'Microcontroller', 'Electronics', 80, 0, 'u001'),
            ('i004', 'Chair', 'Furniture', 50, 1, 'u003'),
            ('i005', 'WaterBottle', 'DailyGoods', 15, 0, 'u004'),
        ])
        # temporarily insert orders without trigger conflict: mark related items unsold first, insert order, trigger will mark sold
        cur.execute("UPDATE item SET status = 0 WHERE item_id IN ('i002','i004')")
        cur.executemany('INSERT INTO orders(order_id,item_id,buyer_id,order_date) VALUES(?,?,?,?)', [
            ('o001', 'i002', 'u001', '2024-05-01'),
            ('o002', 'i004', 'u002', '2024-05-03'),
        ])
        # 数据操作要求：插入一个新商品、修改某商品价格、删除一个未售出的商品，均真实作用于数据库
        cur.execute("INSERT INTO item(item_id,item_name,category,price,status,seller_id) VALUES('i006','Notebook','Book',12,0,'u002')")
        cur.execute("UPDATE item SET price = 22 WHERE item_id = 'i001'")
        cur.execute("INSERT INTO item(item_id,item_name,category,price,status,seller_id) VALUES('i007','OldUmbrella','DailyGoods',8,0,'u003')")
        cur.execute("DELETE FROM item WHERE item_id = 'i007' AND status = 0")
    conn.commit()
    conn.close()


def query(sql, params=()):
    with connect() as conn:
        return conn.execute(sql, params).fetchall()


def execute(sql, params=()):
    with connect() as conn:
        conn.execute(sql, params)
        conn.commit()


def next_id(prefix, table, col):
    with connect() as conn:
        rows = conn.execute(f"SELECT {col} FROM {table} WHERE {col} LIKE ?", (prefix + '%',)).fetchall()
        nums = []
        for r in rows:
            try:
                nums.append(int(str(r[col])[1:]))
            except ValueError:
                pass
        return f"{prefix}{(max(nums) + 1 if nums else 1):03d}"


def layout(title, body, msg=''):
    alert = f'<div class="alert">{escape(msg)}</div>' if msg else ''
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{escape(title)} - 校园二手交易平台</title><link rel="stylesheet" href="/static/style.css"></head><body>
    <header><h1>校园二手交易平台数据库系统</h1><nav>
    <a href="/">首页</a><a href="/items">商品列表</a><a href="/users">用户列表</a><a href="/orders">订单列表</a><a href="/queries">查询展示</a><a href="/operations">数据操作</a><a href="/security">安全与并发</a></nav></header>
    <main>{alert}<h2>{escape(title)}</h2>{body}</main><footer>SQLite + Python 标准库实现；支持数据库展示、查询、事务购买与约束校验。</footer></body></html>'''


def table(rows, headers=None):
    if not rows:
        return '<p class="empty">暂无数据</p>'
    if headers is None:
        headers = rows[0].keys()
    head = ''.join(f'<th>{escape(str(h))}</th>' for h in headers)
    trs = []
    for r in rows:
        trs.append('<tr>' + ''.join(f'<td>{escape(str(r[h]))}</td>' for h in headers) + '</tr>')
    return '<table><thead><tr>' + head + '</tr></thead><tbody>' + ''.join(trs) + '</tbody></table>'


def home():
    stats = query('''SELECT
        (SELECT COUNT(*) FROM user) AS users,
        (SELECT COUNT(*) FROM item) AS items,
        (SELECT COUNT(*) FROM orders) AS orders,
        (SELECT ROUND(AVG(price),2) FROM item) AS avg_price''')[0]
    body = f'''
    <section class="cards">
      <div class="card"><b>{stats['users']}</b><span>用户数</span></div>
      <div class="card"><b>{stats['items']}</b><span>商品总数</span></div>
      <div class="card"><b>{stats['orders']}</b><span>订单数</span></div>
      <div class="card"><b>{stats['avg_price']}</b><span>平均价格</span></div>
    </section>
    <p>本系统实现用户表、商品表、订单表、视图、约束、连接查询、聚合分组查询，以及“购买商品”的事务业务逻辑。</p>
    <div class="linkgrid"><a href="/items">查看商品</a><a href="/users">查看用户</a><a href="/orders">查看订单</a><a href="/queries">查看作业查询结果</a></div>
    '''
    return layout('首页（导航）', body)


def items(msg=''):
    rows = query('''SELECT item_id, item_name, category, price, CASE status WHEN 0 THEN '未售出' ELSE '已售出' END AS status, seller_id FROM item ORDER BY item_id''')
    return layout('商品列表页面', table(rows), msg)


def users():
    return layout('用户列表页面', table(query('SELECT * FROM user ORDER BY user_id')))


def orders():
    rows = query('''SELECT o.order_id, o.item_id, i.item_name, o.buyer_id, u.user_name AS buyer_name, o.order_date
                    FROM orders o JOIN item i ON o.item_id=i.item_id JOIN user u ON o.buyer_id=u.user_id
                    ORDER BY o.order_id''')
    return layout('订单列表页面', table(rows))


def queries_page():
    sections = []
    tests = [
        ('查询所有未售出的商品', "SELECT item_id,item_name,category,price,seller_id FROM item WHERE status=0 ORDER BY item_id"),
        ('查询价格大于 30 的商品', "SELECT item_id,item_name,category,price,status,seller_id FROM item WHERE price>30 ORDER BY price"),
        ('查询“生活用品”类商品（DailyGoods）', "SELECT item_id,item_name,category,price,status,seller_id FROM item WHERE category='DailyGoods' ORDER BY item_id"),
        ('查询 u001 发布的所有商品', "SELECT item_id,item_name,category,price,status FROM item WHERE seller_id='u001' ORDER BY item_id"),
        ('查询所有已售商品及其买家姓名', "SELECT i.item_id,i.item_name,u.user_name AS buyer_name,o.order_date FROM item i JOIN orders o ON i.item_id=o.item_id JOIN user u ON o.buyer_id=u.user_id ORDER BY o.order_id"),
        ('查询每个订单：商品名 + 买家名 + 日期', "SELECT o.order_id,i.item_name,u.user_name AS buyer_name,o.order_date FROM orders o JOIN item i ON o.item_id=i.item_id JOIN user u ON o.buyer_id=u.user_id ORDER BY o.order_id"),
        ('查询卖家是 u001 的商品是否被购买', "SELECT i.item_id,i.item_name,CASE WHEN o.order_id IS NULL THEN '未购买' ELSE '已购买' END AS purchased FROM item i LEFT JOIN orders o ON i.item_id=o.item_id WHERE i.seller_id='u001' ORDER BY i.item_id"),
        ('统计商品总数', "SELECT COUNT(*) AS item_total FROM item"),
        ('统计每类商品数量', "SELECT category, COUNT(*) AS count FROM item GROUP BY category ORDER BY count DESC"),
        ('计算所有商品平均价格', "SELECT ROUND(AVG(price),2) AS avg_price FROM item"),
        ('查询发布商品数量最多的用户', "SELECT u.user_id,u.user_name,COUNT(i.item_id) AS item_count FROM user u LEFT JOIN item i ON u.user_id=i.seller_id GROUP BY u.user_id,u.user_name ORDER BY item_count DESC LIMIT 1"),
        ('已售商品视图（商品名 + 买家ID）', "SELECT * FROM sold_item_view"),
        ('未售商品视图', "SELECT * FROM unsold_item_view"),
    ]
    for title, sql in tests:
        rows = query(sql)
        sections.append(f'<section class="panel"><h3>{escape(title)}</h3><code>{escape(sql)}</code>{table(rows)}</section>')
    return layout('查询展示页面', ''.join(sections))


def operations(msg=''):
    users_rows = query('SELECT user_id, user_name FROM user ORDER BY user_id')
    unsold = query('SELECT item_id,item_name,price FROM item WHERE status=0 ORDER BY item_id')
    body = '''<div class="ops">'''
    body += '''<section class="panel"><h3>插入新商品</h3><form method="post" action="/add_item">
    <label>商品编号 <input name="item_id" placeholder="如 i008" required></label><label>商品名 <input name="item_name" required></label>
    <label>类别 <input name="category" placeholder="Book / DailyGoods" required></label><label>价格 <input type="number" step="0.01" name="price" required></label>
    <label>卖家ID <input name="seller_id" placeholder="u001" required></label><button>插入</button></form></section>'''
    body += '''<section class="panel"><h3>修改商品价格</h3><form method="post" action="/update_price">
    <label>商品编号 <input name="item_id" placeholder="i001" required></label><label>新价格 <input type="number" step="0.01" name="price" required></label><button>修改</button></form></section>'''
    body += '''<section class="panel"><h3>删除未售出商品</h3><form method="post" action="/delete_item">
    <label>商品编号 <input name="item_id" placeholder="只能删除 status=0 的商品" required></label><button>删除</button></form></section>'''
    body += '''<section class="panel"><h3>购买商品（事务）</h3><form method="post" action="/buy">
    <label>未售商品ID <input name="item_id" placeholder="如 i001" required></label><label>买家ID <input name="buyer_id" placeholder="如 u002" required></label><button>购买</button></form>
    <p>购买时系统会在一个事务中新增 orders 记录，并把 item.status 改为 1；已售商品会被唯一约束与触发器阻止重复购买。</p></section>'''
    body += '</div><h3>当前未售出商品</h3>' + table(unsold) + '<h3>用户参考</h3>' + table(users_rows)
    return layout('数据操作页面', body, msg)


def security():
    body = '''
    <section class="panel"><h3>八、安全性说明</h3>
    <p><b>如何防止普通用户删除数据：</b>真实部署时将普通用户使用的数据库账号设置为无 DELETE 权限；Web 后端也只开放查询和购买接口，删除接口只给管理员登录后使用。本项目演示版把删除操作限定为“未售出商品”，并在 SQL 中加 <code>status=0</code> 条件，避免删除已成交商品。</p>
    <p><b>如何限制用户只能查询数据：</b>给普通用户分配只读数据库账号，只授予 SELECT 权限；或者在后端做角色判断，普通用户请求只路由到查询页面，不暴露插入、修改、删除接口。</p>
    </section>
    <section class="panel"><h3>九、并发与恢复说明</h3>
    <p><b>两个用户同时购买同一商品的问题：</b>可能出现超卖或重复订单，即两个请求同时看到商品未售出，然后都尝试写入订单。</p>
    <p><b>解决方法：</b>购买操作必须放在事务中，并对订单表 item_id 设置 UNIQUE 约束，同时检查商品 status。SQLite 中使用 <code>BEGIN IMMEDIATE</code> 先获得写锁；其他数据库可使用行锁，例如 <code>SELECT ... FOR UPDATE</code>。</p>
    <p><b>系统崩溃后的恢复：</b>使用事务日志/WAL，已提交事务可以恢复，未提交事务会回滚。订单数据应定期备份，必要时根据日志和备份恢复。</p>
    </section>'''
    return layout('安全性、并发与恢复说明', body)


class Handler(BaseHTTPRequestHandler):
    def send_html(self, html, status=200):
        data = html.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/static/style.css':
            css = open(os.path.join(BASE_DIR, 'static', 'style.css'), encoding='utf-8').read().encode('utf-8')
            self.send_response(200); self.send_header('Content-Type','text/css; charset=utf-8'); self.end_headers(); self.wfile.write(css); return
        if path == '/reset':
            init_db(reset=True); self.send_html(home()); return
        routes = {'/': home, '/items': items, '/users': users, '/orders': orders, '/queries': queries_page, '/operations': operations, '/security': security}
        self.send_html(routes.get(path, lambda: layout('404', '<p>页面不存在</p>'))())

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        data = parse_qs(self.rfile.read(length).decode('utf-8'))
        path = urlparse(self.path).path
        msg = ''
        try:
            if path == '/add_item':
                execute('INSERT INTO item(item_id,item_name,category,price,status,seller_id) VALUES(?,?,?,?,0,?)',
                        (data['item_id'][0].strip(), data['item_name'][0].strip(), data['category'][0].strip(), float(data['price'][0]), data['seller_id'][0].strip()))
                msg = '新商品已插入数据库。'
            elif path == '/update_price':
                execute('UPDATE item SET price=? WHERE item_id=?', (float(data['price'][0]), data['item_id'][0].strip()))
                msg = '商品价格已修改。'
            elif path == '/delete_item':
                with connect() as conn:
                    cur = conn.execute('DELETE FROM item WHERE item_id=? AND status=0', (data['item_id'][0].strip(),))
                    conn.commit()
                    msg = '未售出商品已删除。' if cur.rowcount else '删除失败：商品不存在或已售出。'
            elif path == '/buy':
                item_id = data['item_id'][0].strip(); buyer_id = data['buyer_id'][0].strip()
                order_id = next_id('o', 'orders', 'order_id')
                conn = connect()
                try:
                    conn.execute('BEGIN IMMEDIATE')
                    row = conn.execute('SELECT status FROM item WHERE item_id=?', (item_id,)).fetchone()
                    if row is None:
                        raise ValueError('商品不存在')
                    if row['status'] == 1:
                        raise ValueError('该商品已售出，不能再次购买')
                    conn.execute('INSERT INTO orders(order_id,item_id,buyer_id,order_date) VALUES(?,?,?,?)', (order_id, item_id, buyer_id, str(date.today())))
                    conn.commit()
                    msg = f'购买成功：生成订单 {order_id}，商品状态已改为已售出。'
                except Exception:
                    conn.rollback(); raise
                finally:
                    conn.close()
        except Exception as e:
            msg = '操作失败：' + str(e)
        self.send_html(operations(msg))


if __name__ == '__main__':
    init_db()
    print(f'Open http://127.0.0.1:{PORT}')
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
