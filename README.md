# 图书管理系统（Flask + SQLite + Vue 3）

## 功能
- 宣传首页：展示图书馆特色与统计数据，引导用户订阅新书通知
- 借阅者前台：图书卡片式浏览、关键字搜索（书名/作者）
- 借阅者前台：状态标签位于卡片右上角，显示可借阅 / 已被借阅 / 已归还可借阅
- 借阅者前台：借阅大厅只提供“借阅”入口；“归还”仅在“我的借阅”列表中提供
- 借阅者前台：展示图书统计（总数、已借阅数）
- 借阅者前台：支持按图书类型标签筛选
- 借阅者前台：借阅时弹窗输入借阅证号，并自动记住上次输入
- 管理员后台：图书新增 / 编辑 / 删除
- 管理员后台：支持“复制图书”快速录入相似图书
- 图书类型标签：自动为历史数据补齐类型（基于书名/作者关键字推断）
- 前后端双重表单验证

## 技术栈
- 后端：Python Flask
- 数据库：SQLite
- 前端：Vue 3（CDN，三页面：首页 + 借阅前台 + 管理后台）

## 启动方式
1. 创建并激活虚拟环境（可选）
2. 使用项目内 pip 镜像配置（可避免 SSL/网络问题）：
   ```bash
   export PIP_CONFIG_FILE=$PWD/.pip/pip.conf
   ```
3. 安装依赖：
   ```bash
   pip install -r requirements.txt
   ```
4. 启动服务：
   ```bash
   python app.py
   ```
5. 浏览器打开：
   - 首页：`http://127.0.0.1:5000`
   - 借阅前台：`http://127.0.0.1:5000/borrow`
   - 管理后台：`http://127.0.0.1:5000/admin`

## API
- `GET /api/books`：获取图书列表
- `GET /api/stats`：获取系统统计（图书总数、借阅数、订阅数）
- `POST /api/subscriptions`：邮箱订阅新书通知
- `POST /api/books`：新增图书
- `PUT /api/books/<id>`：更新图书
- `DELETE /api/books/<id>`：删除图书
- `POST /api/books/<id>/duplicate`：复制图书
- `POST /api/books/<id>/borrow`：借阅图书（请求体需 `borrowed_by`，已被借阅时返回冲突）
- `POST /api/books/<id>/return`：归还图书（请求体需 `borrowed_by`，且必须是当前借阅人）
- `GET /api/books/borrowed?borrowed_by=<借阅证号>`：查询某借阅人的借阅中图书

## 字段说明
- `title`（必填）
- `author`（必填）
- `published_year`（可选，0-2100 整数）
- `isbn`（可选，10 或 13 位，允许包含 `-`）
- `category`（可选，最多 30 字符；为空时后端自动推断）

首次运行会自动在项目根目录创建 `books.db`。
