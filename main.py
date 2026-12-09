import os
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite
from fastmcp import FastMCP

BASE_DIR = Path(__file__).resolve().parent
db_path = Path(os.environ.get("EXPENSES_DB_PATH", str(BASE_DIR / "expenses.db")))
categories_path = BASE_DIR / "categories.json"


async def initialize_database():
    async with aiosqlite.connect(db_path) as conn:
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
    await initialize_database()
    yield {}


mcp = FastMCP(name="expense_server", lifespan=startup)

async def initialize_database():
    """Initialize the SQLite database and create the expenses table if it doesn't exist."""
    async with aiosqlite.connect(db_path) as conn:
        cursor = await conn.cursor()
        await cursor.execute("""
            CREATE TABLE IF NOT EXISTS expenses(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                subcategory TEXT NOT NULL,
                description TEXT DEFAULT ''
                )
                """)


# asyncio.run(initialize_database())


@mcp.resource("expenses://categories", mime_type='application/json')
async def get_categories() -> str:
    """Return the categories and subcategories to be added in the expenses table."""
    with open(categories_path, 'r') as f:
        return f.read()


@mcp.tool
async def add_expense(date: str, amount: float, category: str, subcategory: str, description: str = "") -> dict:
    """Add a new expense to the expenses table."""
    async with aiosqlite.connect(db_path) as conn:
        cursor = await conn.cursor()
        await cursor.execute("""
        Insert into expenses(date, amount, category, subcategory, description) 
        VALUES (?, ?, ?, ?, ?)
        """, (date, amount, category, subcategory, description)
        )
        await conn.commit()
        return {"Status":"Success","id":cursor.lastrowid}


@mcp.tool
async def list_expenses(start_date: str, end_date: str, category: str =None) -> list[dict]:
    """List the expenses within a date range."""
    async with aiosqlite.connect(db_path) as conn:
        cursor = await conn.cursor()
        query = """Select * from expenses where date between ? and ?"""
        if category:
            query += " and category = ?"
        params = [start_date, end_date, category] if category else [start_date, end_date]
        cols = [column[0] for column in cursor.description]
        rows = await cursor.fetchall()
        return [dict(zip(cols, row)) for row in rows]


@mcp.tool
async def summarize_expenses(start_date: str, end_date: str, category: str = None) -> list[dict]:
    """Summarize transactions by category in a given date range."""
    async with aiosqlite.connect(db_path) as conn:
        cursor = await conn.cursor()
        query = ("""
        Select category, sum(amount) as total_amount from expenses 
        where date between ? and ?
        """)
        params = [start_date, end_date]

        if category:
            query += " and category = ?"
            params.append(category)

        query += " GROUP BY category ORDER BY category ASC"

        cols = [column[0] for column in cursor.description]
        rows = await cursor.fetchall()
        return [dict(zip(cols, row)) for row in rows]


@mcp.tool
async def edit_expense(expense_id: int, new_amount: float) -> dict:
    """ Edit an expense amount based on the expense_id shared by user.
    """
    async with aiosqlite.connect(db_path) as conn:
        cursor = await conn.cursor()
        await cursor.execute("""
        Update expenses set amount = ? where id = ?
        """, (new_amount, expense_id))
        await conn.commit()
        return {'Status': f"Success, Transaction for ID {expense_id} Updated to {new_amount}"}



if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000)


