import os
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from fastmcp import FastMCP


BASE_DIR = Path(__file__).resolve().parent
CATEGORIES_PATH = BASE_DIR / "categories.json"

# Temporary default for testing writes on the hosted server.
configured_db_path = os.environ.get("EXPENSES_DB_PATH")
DB_PATH = Path(configured_db_path or "/tmp/expenses-write-test.db").resolve()

db_startup_info = {}


async def initialize_database():
    """Create the expenses table if it does not already exist."""
    async with aiosqlite.connect(DB_PATH) as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT NOT NULL,
                description TEXT DEFAULT ''
            )
        """)
        await conn.commit()


@asynccontextmanager
async def startup(server):
    """Record which database this server instance opens at startup."""
    db_startup_info["path"] = str(DB_PATH)
    db_startup_info["path_source"] = (
        "EXPENSES_DB_PATH" if configured_db_path else "temporary default"
    )
    db_startup_info["exists_before"] = DB_PATH.is_file()

    await initialize_database()

    db_startup_info["exists_after"] = DB_PATH.is_file()
    yield {}


mcp = FastMCP(name="expense_server", lifespan=startup)


@mcp.tool
def database_status() -> dict:
    """Show the database path and whether the file existed at startup."""
    return dict(db_startup_info)


@mcp.resource("expenses://categories", mime_type="application/json")
def get_categories() -> str:
    """Return the available expense categories and subcategories."""
    return CATEGORIES_PATH.read_text(encoding="utf-8")


@mcp.tool
async def add_expense(
    date: str,
    amount: float,
    category: str,
    subcategory: str,
    description: str = "",
) -> dict:
    """Add an expense using a date in YYYY-MM-DD format."""
    async with aiosqlite.connect(DB_PATH) as conn:
        cursor = await conn.execute(
            """
            INSERT INTO expenses (date, amount, category, subcategory, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            (date, amount, category, subcategory, description),
        )
        await conn.commit()
        return {"Status": "Success", "id": cursor.lastrowid}


@mcp.tool
async def list_expenses(
    start_date: str,
    end_date: str,
    category: str | None = None,
) -> list[dict]:
    """List expenses in an inclusive YYYY-MM-DD date range."""
    query = "SELECT * FROM expenses WHERE date BETWEEN ? AND ?"
    params = [start_date, end_date]

    if category:
        query += " AND category = ?"
        params.append(category)

    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(query, params) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


@mcp.tool
async def summarize_expenses(
    start_date: str,
    end_date: str,
    category: str | None = None,
) -> list[dict]:
    """Total expenses by category for an inclusive YYYY-MM-DD date range."""
    query = """
        SELECT category, SUM(amount) AS total_amount
        FROM expenses
        WHERE date BETWEEN ? AND ?
    """
    params = [start_date, end_date]

    if category:
        query += " AND category = ?"
        params.append(category)

    query += " GROUP BY category ORDER BY category ASC"

    async with aiosqlite.connect(DB_PATH) as conn:
        conn.row_factory = aiosqlite.Row
        async with conn.execute(query, params) as cursor:
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]


@mcp.tool
async def edit_expense(expense_id: int, new_amount: float) -> dict:
    """Update the amount of an existing expense by its ID."""
    async with aiosqlite.connect(DB_PATH) as conn:
        cursor = await conn.execute(
            "UPDATE expenses SET amount = ? WHERE id = ?",
            (new_amount, expense_id),
        )
        await conn.commit()

        if cursor.rowcount == 0:
            return {"Status": f"No expense found with ID {expense_id}"}

        return {"Status": f"Success, Transaction for ID {expense_id} Updated to {new_amount}"}


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000)