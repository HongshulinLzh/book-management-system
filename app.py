import sqlite3
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "books.db"

app = Flask(__name__, static_folder="static", static_url_path="")


def infer_category(title: str, author: str = "") -> str:
    text = f"{title} {author}".lower()
    rules = [
        ("python", "Python"),
        ("flask", "Python"),
        ("django", "Python"),
        ("javascript", "JavaScript"),
        ("java", "Java"),
        ("vue", "前端"),
        ("react", "前端"),
        ("css", "前端"),
        ("html", "前端"),
        ("mysql", "数据库"),
        ("数据库", "数据库"),
        ("sql", "数据库"),
        ("算法", "算法"),
        ("数据结构", "算法"),
        ("操作系统", "操作系统"),
        ("计算机网络", "网络"),
        ("网络", "网络"),
        ("linux", "运维"),
        ("shell", "运维"),
        ("设计模式", "软件工程"),
        ("重构", "软件工程"),
        ("代码整洁", "软件工程"),
    ]
    for keyword, category in rules:
        if keyword in text:
            return category
    return "综合"


def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS books (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                author TEXT NOT NULL,
                published_year INTEGER,
                isbn TEXT,
                category TEXT,
                is_borrowed INTEGER NOT NULL DEFAULT 0,
                borrowed_by TEXT,
                borrowed_at TEXT,
                returned_at TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(books)").fetchall()}
        if "is_borrowed" not in columns:
            conn.execute("ALTER TABLE books ADD COLUMN is_borrowed INTEGER NOT NULL DEFAULT 0")
        if "category" not in columns:
            conn.execute("ALTER TABLE books ADD COLUMN category TEXT")
        if "borrowed_by" not in columns:
            conn.execute("ALTER TABLE books ADD COLUMN borrowed_by TEXT")
        if "borrowed_at" not in columns:
            conn.execute("ALTER TABLE books ADD COLUMN borrowed_at TEXT")
        if "returned_at" not in columns:
            conn.execute("ALTER TABLE books ADD COLUMN returned_at TEXT")

        uncategorized_rows = conn.execute(
            "SELECT id, title, author FROM books WHERE category IS NULL OR TRIM(category) = ''"
        ).fetchall()
        for row in uncategorized_rows:
            conn.execute(
                "UPDATE books SET category = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (infer_category(row["title"], row["author"]), row["id"]),
            )
        conn.commit()


def validate_book_payload(payload: dict[str, Any], is_update: bool = False) -> dict[str, str]:
    errors: dict[str, str] = {}
    required_fields = ["title", "author"]

    for field in required_fields:
        value = payload.get(field)
        if (not is_update or field in payload) and (value is None or str(value).strip() == ""):
            errors[field] = f"{field} is required"

    if "published_year" in payload and payload.get("published_year") not in (None, ""):
        try:
            year = int(payload["published_year"])
            if year < 0 or year > 2100:
                errors["published_year"] = "published_year must be between 0 and 2100"
        except (ValueError, TypeError):
            errors["published_year"] = "published_year must be an integer"

    if "isbn" in payload and payload.get("isbn") not in (None, ""):
        isbn = str(payload["isbn"]).replace("-", "").strip()
        if len(isbn) not in (10, 13):
            errors["isbn"] = "isbn must be 10 or 13 characters (excluding '-')"

    if "category" in payload and payload.get("category") not in (None, ""):
        if len(str(payload["category"]).strip()) > 30:
            errors["category"] = "category max length is 30"

    return errors


def row_to_book_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "author": row["author"],
        "published_year": row["published_year"],
        "isbn": row["isbn"],
        "category": row["category"] or infer_category(row["title"], row["author"]),
        "is_borrowed": bool(row["is_borrowed"]),
        "borrowed_by": row["borrowed_by"],
        "borrowed_at": row["borrowed_at"],
        "returned_at": row["returned_at"],
        "status": "borrowed" if row["is_borrowed"] else "available",
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@app.route("/api/books", methods=["GET"])
def list_books():
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            ORDER BY id DESC
            """
        ).fetchall()
    return jsonify([row_to_book_dict(row) for row in rows])


@app.route("/api/stats", methods=["GET"])
def system_stats():
    with get_db_connection() as conn:
        total = conn.execute("SELECT COUNT(*) AS c FROM books").fetchone()["c"]
        borrowed = conn.execute("SELECT COUNT(*) AS c FROM books WHERE is_borrowed = 1").fetchone()["c"]
        subscribers = conn.execute("SELECT COUNT(*) AS c FROM subscriptions").fetchone()["c"]
    return jsonify(
        {
            "total_books": total,
            "borrowed_books": borrowed,
            "available_books": total - borrowed,
            "subscriber_count": subscribers,
        }
    )


@app.route("/api/subscriptions", methods=["POST"])
def create_subscription():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip().lower()
    if not email:
        return jsonify({"error": "email is required"}), 400
    if "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "invalid email format"}), 400

    with get_db_connection() as conn:
        try:
            conn.execute("INSERT INTO subscriptions (email) VALUES (?)", (email,))
            conn.commit()
        except sqlite3.IntegrityError:
            return jsonify({"error": "email already subscribed"}), 409
    return jsonify({"message": "subscribed"}), 201


@app.route("/api/books/borrowed", methods=["GET"])
def list_borrowed_books():
    borrowed_by = (request.args.get("borrowed_by") or "").strip()
    if not borrowed_by:
        return jsonify({"error": "borrowed_by is required"}), 400

    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            WHERE is_borrowed = 1 AND borrowed_by = ?
            ORDER BY borrowed_at DESC, id DESC
            """,
            (borrowed_by,),
        ).fetchall()
    return jsonify([row_to_book_dict(row) for row in rows])


@app.route("/api/books", methods=["POST"])
def create_book():
    payload = request.get_json(silent=True) or {}
    errors = validate_book_payload(payload)
    if errors:
        return jsonify({"errors": errors}), 400

    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO books (title, author, published_year, isbn, category, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            (
                str(payload.get("title", "")).strip(),
                str(payload.get("author", "")).strip(),
                int(payload["published_year"]) if payload.get("published_year") not in (None, "") else None,
                str(payload.get("isbn", "")).strip() or None,
                str(payload.get("category", "")).strip()
                or infer_category(str(payload.get("title", "")), str(payload.get("author", ""))),
            ),
        )
        conn.commit()
        book_id = cursor.lastrowid

    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            WHERE id = ?
            """,
            (book_id,),
        ).fetchone()

    return jsonify(row_to_book_dict(row)), 201


@app.route("/api/books/<int:book_id>", methods=["PUT"])
def update_book(book_id: int):
    payload = request.get_json(silent=True) or {}
    if not payload:
        return jsonify({"error": "request body cannot be empty"}), 400

    errors = validate_book_payload(payload, is_update=True)
    if errors:
        return jsonify({"errors": errors}), 400

    with get_db_connection() as conn:
        existing = conn.execute("SELECT id FROM books WHERE id = ?", (book_id,)).fetchone()
        if existing is None:
            return jsonify({"error": "book not found"}), 404

        fields = []
        values: list[Any] = []

        if "title" in payload:
            fields.append("title = ?")
            values.append(str(payload.get("title", "")).strip())
        if "author" in payload:
            fields.append("author = ?")
            values.append(str(payload.get("author", "")).strip())
        if "published_year" in payload:
            year_val = payload.get("published_year")
            values.append(int(year_val) if year_val not in (None, "") else None)
            fields.append("published_year = ?")
        if "isbn" in payload:
            isbn_val = str(payload.get("isbn", "")).strip()
            fields.append("isbn = ?")
            values.append(isbn_val or None)
        if "category" in payload:
            cat_val = str(payload.get("category", "")).strip()
            if not cat_val and ("title" in payload or "author" in payload):
                title_val = str(payload.get("title", "")).strip()
                author_val = str(payload.get("author", "")).strip()
                current = conn.execute("SELECT title, author FROM books WHERE id = ?", (book_id,)).fetchone()
                title_fallback = title_val or (current["title"] if current else "")
                author_fallback = author_val or (current["author"] if current else "")
                cat_val = infer_category(title_fallback, author_fallback)
            fields.append("category = ?")
            values.append(cat_val or None)
        elif "title" in payload or "author" in payload:
            current = conn.execute("SELECT title, author, category FROM books WHERE id = ?", (book_id,)).fetchone()
            if current and (current["category"] is None or str(current["category"]).strip() == ""):
                title_val = str(payload.get("title", current["title"])).strip()
                author_val = str(payload.get("author", current["author"])).strip()
                fields.append("category = ?")
                values.append(infer_category(title_val, author_val))

        if not fields:
            return jsonify({"error": "no valid fields to update"}), 400

        fields.append("updated_at = CURRENT_TIMESTAMP")
        values.append(book_id)

        conn.execute(f"UPDATE books SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            WHERE id = ?
            """,
            (book_id,),
        ).fetchone()

    return jsonify(row_to_book_dict(row))


@app.route("/api/books/<int:book_id>", methods=["DELETE"])
def delete_book(book_id: int):
    with get_db_connection() as conn:
        existing = conn.execute("SELECT id FROM books WHERE id = ?", (book_id,)).fetchone()
        if existing is None:
            return jsonify({"error": "book not found"}), 404

        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()

    return jsonify({"message": "book deleted"})


@app.route("/api/books/<int:book_id>/duplicate", methods=["POST"])
def duplicate_book(book_id: int):
    with get_db_connection() as conn:
        existing = conn.execute(
            """
            SELECT title, author, published_year, isbn, category
            FROM books
            WHERE id = ?
            """,
            (book_id,),
        ).fetchone()
        if existing is None:
            return jsonify({"error": "book not found"}), 404

        new_title = f"{existing['title']} (Copy)"
        cursor = conn.execute(
            """
            INSERT INTO books (title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, updated_at)
            VALUES (?, ?, ?, ?, ?, 0, NULL, NULL, NULL, CURRENT_TIMESTAMP)
            """,
            (
                new_title,
                existing["author"],
                existing["published_year"],
                existing["isbn"],
                existing["category"] or infer_category(existing["title"], existing["author"]),
            ),
        )
        conn.commit()
        new_id = cursor.lastrowid

        row = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            WHERE id = ?
            """,
            (new_id,),
        ).fetchone()

    return jsonify(row_to_book_dict(row)), 201


@app.route("/api/books/<int:book_id>/borrow", methods=["POST"])
def borrow_book(book_id: int):
    payload = request.get_json(silent=True) or {}
    borrowed_by = str(payload.get("borrowed_by", "")).strip()
    if not borrowed_by:
        return jsonify({"error": "borrowed_by is required"}), 400

    with get_db_connection() as conn:
        row = conn.execute("SELECT id, is_borrowed FROM books WHERE id = ?", (book_id,)).fetchone()
        if row is None:
            return jsonify({"error": "book not found"}), 404
        if row["is_borrowed"] == 1:
            return jsonify({"error": "book is already borrowed"}), 409

        conn.execute(
            """
            UPDATE books
            SET is_borrowed = 1, borrowed_by = ?, borrowed_at = CURRENT_TIMESTAMP, returned_at = NULL, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (borrowed_by, book_id),
        )
        conn.commit()

        updated = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            WHERE id = ?
            """,
            (book_id,),
        ).fetchone()

    return jsonify(row_to_book_dict(updated))


@app.route("/api/books/<int:book_id>/return", methods=["POST"])
def return_book(book_id: int):
    payload = request.get_json(silent=True) or {}
    borrowed_by = str(payload.get("borrowed_by", "")).strip()
    if not borrowed_by:
        return jsonify({"error": "borrowed_by is required"}), 400

    with get_db_connection() as conn:
        row = conn.execute("SELECT id, is_borrowed, borrowed_by FROM books WHERE id = ?", (book_id,)).fetchone()
        if row is None:
            return jsonify({"error": "book not found"}), 404
        if row["is_borrowed"] == 0:
            return jsonify({"error": "book is not borrowed"}), 409
        if (row["borrowed_by"] or "") != borrowed_by:
            return jsonify({"error": "only current borrower can return this book"}), 403

        conn.execute(
            """
            UPDATE books
            SET is_borrowed = 0, borrowed_by = NULL, returned_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (book_id,),
        )
        conn.commit()

        updated = conn.execute(
            """
            SELECT id, title, author, published_year, isbn, category, is_borrowed, borrowed_by, borrowed_at, returned_at, created_at, updated_at
            FROM books
            WHERE id = ?
            """,
            (book_id,),
        ).fetchone()

    return jsonify(row_to_book_dict(updated))


@app.route("/")
def home_page():
    return send_from_directory("static", "home.html")


@app.route("/borrow")
def reader_page():
    return send_from_directory("static", "index.html")


@app.route("/admin")
def admin_page():
    return send_from_directory("static", "admin.html")


init_db()


if __name__ == "__main__":
    app.run(debug=True)
