# 校园二手交易平台数据库系统

在线访问网址：部署到 Render / Railway / PythonAnywhere 后填写生成的网址，例如 `https://campus-secondhand-db.onrender.com`。

## 本项目完成内容

- 首页（导航）
- 商品列表页面
- 用户列表页面
- 订单列表页面
- 基本查询、连接查询、聚合与分组查询页面
- 已售商品视图、未售商品视图
- 插入新商品、修改商品价格、删除未售出商品
- 购买商品业务逻辑：新增订单并修改商品状态，已售商品不能再次购买
- 安全性、并发与恢复说明页面

## 运行方法

1. 安装 Python 3.10 或以上版本。
2. 进入项目目录：
   ```bash
   cd campus_secondhand_db
   ```
3. 启动系统：
   ```bash
   python app.py
   ```
4. 浏览器打开：
   ```text
   http://127.0.0.1:8000
   ```

## 获得在线网址的方法（Render 示例）

1. 将本项目文件上传到 GitHub 仓库。
2. 登录 Render，点击 New Web Service。
3. 选择该 GitHub 仓库。
4. Runtime 选择 Python。
5. Build Command 留空。
6. Start Command 填写：`python app.py`。
7. 点击 Deploy，部署完成后 Render 会生成一个可直接访问的网址。
8. 将该网址填写到项目说明文档最开头。

## 数据库说明

数据库文件：`campus_secondhand.db`，首次运行自动创建。

数据表：

- `user(user_id, user_name, phone)`
- `item(item_id, item_name, category, price, status, seller_id)`
- `orders(order_id, item_id, buyer_id, order_date)`

约束与规则：

- 主键：`user.user_id`、`item.item_id`、`orders.order_id`
- 外键：`item.seller_id -> user.user_id`、`orders.buyer_id -> user.user_id`、`orders.item_id -> item.item_id`
- `orders.item_id` 设置 UNIQUE，保证每个商品最多只能交易一次
- `item.status` 只能为 0 或 1
- 触发器保证新增订单时商品必须未售出，并自动把商品状态改为已售出

## 初始数据与数据操作

系统首次运行会插入作业给定的用户、商品、订单数据；同时真实执行以下数据操作：

1. 插入新商品 `i006 Notebook Book 12 u002`
2. 修改商品 `i001` 价格为 22
3. 插入未售商品 `i007 OldUmbrella` 后删除，演示“删除未售出的商品”

## 页面查询功能

查询展示页面包含：

1. 查询所有未售出的商品
2. 查询价格大于 30 的商品
3. 查询 DailyGoods（生活用品）类商品
4. 查询 u001 发布的所有商品
5. 查询所有已售商品及其买家姓名
6. 查询每个订单：商品名 + 买家名 + 日期
7. 查询卖家是 u001 的商品是否被购买
8. 统计商品总数
9. 统计每类商品数量
10. 计算所有商品平均价格
11. 查询发布商品数量最多的用户
12. 已售商品视图
13. 未售商品视图

## 安全性简答

1. 如何防止普通用户删除数据：真实部署时将普通用户使用的数据库账号设置为无 DELETE 权限；Web 后端也只开放查询和购买接口，删除接口只给管理员登录后使用。本项目演示版把删除操作限定为“未售出商品”，并在 SQL 中加 `status=0` 条件，避免删除已成交商品。
2. 如何限制用户只能查询数据：给普通用户分配只读数据库账号，只授予 SELECT 权限；或者在后端做角色判断，普通用户请求只路由到查询页面，不暴露插入、修改、删除接口。

## 并发与恢复简答

1. 两个用户同时购买同一商品可能出现超卖或重复订单，即两个请求同时看到商品未售出，然后都尝试写入订单。
2. 解决方法：购买操作必须放在事务中，并对订单表 `item_id` 设置 UNIQUE 约束，同时检查商品 `status`。SQLite 中使用 `BEGIN IMMEDIATE` 先获得写锁；其他数据库可使用行锁，例如 `SELECT ... FOR UPDATE`。
3. 如果系统崩溃，使用事务日志/WAL 恢复，已提交事务可以恢复，未提交事务会回滚；订单数据应定期备份，必要时根据日志和备份恢复。
