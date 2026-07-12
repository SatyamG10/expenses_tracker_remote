import random
from fastmcp import FastMCP
import aiosqlite
import os
import asyncio


# OLD READ-ONLY METHOD:
db_path = os.path.join(os.path.dirname(__file__), "expenses.db")
categories_path = os.path.join(os.path.dirname(__file__), "categories.json")

# NEW WRITABLE METHOD:
# Points to the container's designated storage directory
# db_path = "/tmp/expenses.db"

categories_path = os.path.join(os.path.dirname(__file__), "categories.json")

# Create a FastMCP sever instance
mcp = FastMCP(name="expense_server")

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
        await cursor.execute(query, params)
        cols = [columns[0] for columns in cursor.description]
        return [dict(zip(cols,i)) for i in cursor.fetchall()]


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

        query += "group by category order by category ASC"

        await cursor.execute(query, params)
        cols = [columns[0] for columns in cursor.description]
        return [dict(zip(cols,i)) for i in cursor.fetchall()]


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
    asyncio.run(mcp.run(transport="http", host = "0.0.0.0", port = 8000))


