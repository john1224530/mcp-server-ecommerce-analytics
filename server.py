"""
MCP Server: E-Commerce Analytics
=================================
Provides Claude with tools to query and analyze a simulated e-commerce
SQLite database. The database is automatically created and seeded with
realistic demo data on first run.

Tools:
    - query_sales_report: Revenue, order counts, and top products by date range.
    - get_customer_insights: Deep dive into individual customer behavior.
    - check_inventory_status: Stock levels with low-stock alerts.
    - search_orders: Flexible multi-filter order search.
    - get_business_summary: High-level dashboard with trends and rankings.

Author: Ryusei
License: MIT
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DB_PATH = Path(__file__).parent / "ecommerce_demo.db"

CATEGORIES = ["Electronics", "Clothing", "Home & Kitchen", "Books", "Sports"]

ORDER_STATUSES = ["completed", "pending", "shipped", "cancelled", "refunded"]

SEED = 42  # Fixed seed for reproducible demo data

# ---------------------------------------------------------------------------
# Pydantic response models
# ---------------------------------------------------------------------------


class SalesReport(BaseModel):
    """Aggregated sales data for a given period."""

    start_date: str
    end_date: str
    category_filter: Optional[str] = None
    total_revenue: float
    order_count: int
    average_order_value: float
    top_products: list[dict[str, Any]]


class CustomerInsight(BaseModel):
    """Detailed profile and purchase behaviour of a single customer."""

    customer_id: int
    name: str
    email: str
    signup_date: str
    total_orders: int
    total_spent: float
    average_order_value: float
    favorite_categories: list[dict[str, Any]]
    last_order_date: Optional[str] = None
    recent_orders: list[dict[str, Any]]


class InventoryItem(BaseModel):
    """Stock information for a single product."""

    product_id: int
    name: str
    category: str
    price: float
    stock_quantity: int
    is_low_stock: bool


class InventoryReport(BaseModel):
    """Inventory overview, optionally filtered by category."""

    category_filter: Optional[str] = None
    low_stock_threshold: int
    total_products: int
    low_stock_count: int
    items: list[InventoryItem]


class OrderResult(BaseModel):
    """A single order row returned by search."""

    order_id: int
    customer_name: str
    customer_email: str
    order_date: str
    status: str
    total_amount: float
    item_count: int


class OrderSearchResult(BaseModel):
    """Paginated order search results."""

    filters_applied: dict[str, Any]
    total_results: int
    orders: list[OrderResult]


class CategoryRevenue(BaseModel):
    category: str
    revenue: float
    order_count: int


class MonthlyTrend(BaseModel):
    month: str
    revenue: float
    order_count: int


class TopCustomer(BaseModel):
    customer_id: int
    name: str
    email: str
    total_spent: float
    order_count: int


class BusinessSummary(BaseModel):
    """High-level business dashboard snapshot."""

    total_revenue: float
    total_customers: int
    total_orders: int
    average_order_value: float
    revenue_by_category: list[CategoryRevenue]
    monthly_trends: list[MonthlyTrend]
    top_customers: list[TopCustomer]


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------


def _get_connection() -> sqlite3.Connection:
    """Return a connection to the SQLite database with row-factory enabled."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _init_database() -> None:
    """Create tables and seed data if the database does not exist yet."""
    if DB_PATH.exists():
        return

    conn = _get_connection()
    cur = conn.cursor()

    # -- Schema ---------------------------------------------------------------

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS products (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL,
            category    TEXT    NOT NULL,
            price       REAL    NOT NULL,
            stock       INTEGER NOT NULL DEFAULT 0,
            created_at  TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS customers (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL,
            email       TEXT    NOT NULL UNIQUE,
            signup_date TEXT    NOT NULL
        );

        CREATE TABLE IF NOT EXISTS orders (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            order_date  TEXT    NOT NULL,
            status      TEXT    NOT NULL,
            total       REAL    NOT NULL DEFAULT 0,
            FOREIGN KEY (customer_id) REFERENCES customers(id)
        );

        CREATE TABLE IF NOT EXISTS order_items (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id    INTEGER NOT NULL,
            product_id  INTEGER NOT NULL,
            quantity    INTEGER NOT NULL,
            unit_price  REAL    NOT NULL,
            FOREIGN KEY (order_id)   REFERENCES orders(id),
            FOREIGN KEY (product_id) REFERENCES products(id)
        );

        CREATE INDEX IF NOT EXISTS idx_orders_customer  ON orders(customer_id);
        CREATE INDEX IF NOT EXISTS idx_orders_date      ON orders(order_date);
        CREATE INDEX IF NOT EXISTS idx_orders_status     ON orders(status);
        CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
        """
    )

    # -- Seed data ------------------------------------------------------------

    rng = random.Random(SEED)

    # Products ................................................................

    product_templates: dict[str, list[tuple[str, float, float]]] = {
        "Electronics": [
            ("Wireless Bluetooth Headphones", 49.99, 89.99),
            ("USB-C Hub Adapter", 29.99, 59.99),
            ("Portable Power Bank 20000mAh", 24.99, 44.99),
            ("Mechanical Keyboard RGB", 69.99, 129.99),
            ("Webcam 1080p HD", 39.99, 79.99),
            ("Smart LED Desk Lamp", 34.99, 64.99),
            ("Noise Cancelling Earbuds", 59.99, 119.99),
            ("Wireless Mouse Ergonomic", 19.99, 39.99),
            ("Laptop Stand Adjustable", 29.99, 49.99),
            ("USB Microphone Condenser", 44.99, 99.99),
        ],
        "Clothing": [
            ("Classic Fit Cotton T-Shirt", 14.99, 29.99),
            ("Slim Fit Denim Jeans", 39.99, 69.99),
            ("Lightweight Zip Hoodie", 34.99, 59.99),
            ("Athletic Performance Shorts", 19.99, 34.99),
            ("Merino Wool Crew Socks 3-Pack", 12.99, 24.99),
            ("Waterproof Rain Jacket", 49.99, 89.99),
            ("Casual Chino Pants", 29.99, 54.99),
            ("Graphic Print Sweatshirt", 29.99, 49.99),
            ("Stretch Fit Polo Shirt", 24.99, 44.99),
            ("Insulated Winter Vest", 44.99, 79.99),
        ],
        "Home & Kitchen": [
            ("Stainless Steel Water Bottle", 14.99, 29.99),
            ("Non-Stick Frying Pan 12 inch", 24.99, 44.99),
            ("Bamboo Cutting Board Set", 19.99, 34.99),
            ("Digital Kitchen Scale", 12.99, 24.99),
            ("Insulated Coffee Mug", 9.99, 19.99),
            ("Silicone Cooking Utensil Set", 19.99, 39.99),
            ("Airtight Food Storage Containers", 24.99, 44.99),
            ("Electric Kettle 1.7L", 29.99, 49.99),
            ("Kitchen Herb Garden Kit", 14.99, 29.99),
            ("Microfiber Cleaning Cloth 10-Pack", 9.99, 16.99),
        ],
        "Books": [
            ("The Pragmatic Programmer", 39.99, 49.99),
            ("Designing Data-Intensive Applications", 34.99, 44.99),
            ("Clean Code", 29.99, 39.99),
            ("System Design Interview Vol. 1", 29.99, 36.99),
            ("Deep Learning with Python", 44.99, 54.99),
            ("Atomic Habits", 14.99, 19.99),
            ("The Art of Problem Solving", 24.99, 34.99),
            ("Python Crash Course 3rd Ed.", 29.99, 39.99),
            ("Staff Engineer: Leadership Beyond", 24.99, 34.99),
            ("Thinking, Fast and Slow", 14.99, 19.99),
        ],
        "Sports": [
            ("Yoga Mat Non-Slip 6mm", 19.99, 34.99),
            ("Resistance Bands Set", 14.99, 29.99),
            ("Adjustable Dumbbell 25lb", 49.99, 89.99),
            ("Jump Rope Speed Cable", 9.99, 19.99),
            ("Foam Roller 18 inch", 14.99, 29.99),
            ("Sports Duffle Bag", 29.99, 49.99),
            ("Compression Sleeve Pair", 12.99, 24.99),
            ("Pull-Up Bar Doorway", 24.99, 39.99),
            ("Insulated Sports Bottle 32oz", 14.99, 24.99),
            ("Fitness Tracker Watch", 39.99, 79.99),
        ],
    }

    today = date.today()

    for category, templates in product_templates.items():
        for name, lo_price, hi_price in templates:
            price = round(rng.uniform(lo_price, hi_price), 2)
            stock = rng.randint(0, 150)
            created = today - timedelta(days=rng.randint(30, 730))
            cur.execute(
                "INSERT INTO products (name, category, price, stock, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (name, category, price, stock, created.isoformat()),
            )

    # Customers ...............................................................

    first_names = [
        "James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael",
        "Linda", "David", "Elizabeth", "William", "Barbara", "Richard", "Susan",
        "Joseph", "Jessica", "Thomas", "Sarah", "Christopher", "Karen",
        "Charles", "Lisa", "Daniel", "Nancy", "Matthew", "Betty", "Anthony",
        "Margaret", "Mark", "Sandra", "Donald", "Ashley", "Steven", "Kimberly",
        "Paul", "Emily", "Andrew", "Donna", "Joshua", "Michelle", "Kenneth",
        "Carol", "Kevin", "Amanda", "Brian", "Dorothy", "George", "Melissa",
        "Timothy", "Deborah", "Ronald", "Stephanie", "Edward", "Rebecca",
        "Jason", "Sharon", "Jeffrey", "Laura", "Ryan", "Cynthia", "Jacob",
        "Kathleen", "Gary", "Amy", "Nicholas", "Angela", "Eric", "Shirley",
        "Jonathan", "Anna", "Stephen", "Brenda", "Larry", "Pamela", "Justin",
        "Emma", "Scott", "Nicole", "Brandon", "Helen", "Benjamin", "Samantha",
        "Samuel", "Katherine", "Raymond", "Christine", "Gregory", "Debra",
        "Frank", "Rachel", "Alexander", "Carolyn", "Patrick", "Janet",
        "Jack", "Catherine", "Dennis", "Maria", "Jerry", "Heather",
    ]

    last_names = [
        "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller",
        "Davis", "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez",
        "Wilson", "Anderson", "Thomas", "Taylor", "Moore", "Jackson", "Martin",
        "Lee", "Perez", "Thompson", "White", "Harris", "Sanchez", "Clark",
        "Ramirez", "Lewis", "Robinson", "Walker", "Young", "Allen", "King",
        "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores", "Green",
        "Adams", "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell",
        "Carter", "Roberts",
    ]

    customers_data: list[tuple[str, str, str]] = []
    used_emails: set[str] = set()

    for i in range(200):
        first = rng.choice(first_names)
        last = rng.choice(last_names)
        full_name = f"{first} {last}"

        # Ensure unique emails by appending a number if needed
        base_email = f"{first.lower()}.{last.lower()}"
        email = f"{base_email}@example.com"
        counter = 1
        while email in used_emails:
            email = f"{base_email}{counter}@example.com"
            counter += 1
        used_emails.add(email)

        signup = today - timedelta(days=rng.randint(1, 730))
        customers_data.append((full_name, email, signup.isoformat()))

    cur.executemany(
        "INSERT INTO customers (name, email, signup_date) VALUES (?, ?, ?)",
        customers_data,
    )

    # Orders & order items ....................................................

    product_ids = list(range(1, 51))  # 50 products
    customer_ids = list(range(1, 201))  # 200 customers

    # We want 1000+ orders with a realistic distribution
    num_orders = 1200

    for _ in range(num_orders):
        cust_id = rng.choice(customer_ids)
        order_date = today - timedelta(days=rng.randint(0, 365))
        status = rng.choices(
            ORDER_STATUSES,
            weights=[50, 15, 20, 10, 5],  # realistic distribution
            k=1,
        )[0]

        # Each order has 1-5 line items
        num_items = rng.randint(1, 5)
        chosen_products = rng.sample(product_ids, k=min(num_items, len(product_ids)))

        cur.execute(
            "INSERT INTO orders (customer_id, order_date, status, total) "
            "VALUES (?, ?, ?, 0)",
            (cust_id, order_date.isoformat(), status),
        )
        order_id = cur.lastrowid

        order_total = 0.0
        for pid in chosen_products:
            row = cur.execute(
                "SELECT price FROM products WHERE id = ?", (pid,)
            ).fetchone()
            unit_price = row["price"]
            qty = rng.randint(1, 4)
            line_total = round(unit_price * qty, 2)
            order_total += line_total

            cur.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price) "
                "VALUES (?, ?, ?, ?)",
                (order_id, pid, qty, unit_price),
            )

        cur.execute(
            "UPDATE orders SET total = ? WHERE id = ?",
            (round(order_total, 2), order_id),
        )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------------------


def _parse_date(value: str, label: str = "date") -> date:
    """Parse an ISO-format date string or raise a clear error."""
    try:
        return date.fromisoformat(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"Invalid {label} '{value}'. Expected ISO format YYYY-MM-DD."
        ) from exc


# ---------------------------------------------------------------------------
# FastMCP server instance
# ---------------------------------------------------------------------------

mcp = FastMCP(
    "E-Commerce Analytics",
    description=(
        "MCP server that provides Claude with tools to query and analyze "
        "a simulated e-commerce SQLite database. Includes sales reports, "
        "customer insights, inventory checks, order search, and a "
        "high-level business dashboard."
    ),
)


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------


@mcp.tool()
def query_sales_report(
    start_date: str,
    end_date: str,
    category: Optional[str] = None,
) -> dict[str, Any]:
    """Generate a sales report for a given date range.

    Returns total revenue, order count, average order value, and the top 10
    best-selling products. Optionally filter results to a single product
    category.

    Args:
        start_date: Start of the reporting period (YYYY-MM-DD).
        end_date: End of the reporting period (YYYY-MM-DD).
        category: Optional product category to filter by
                  (e.g. "Electronics", "Clothing").
    """
    sd = _parse_date(start_date, "start_date")
    ed = _parse_date(end_date, "end_date")
    if sd > ed:
        raise ValueError("start_date must be on or before end_date.")

    conn = _get_connection()
    try:
        # Base conditions
        conditions = ["o.order_date BETWEEN ? AND ?", "o.status != 'cancelled'"]
        params: list[Any] = [sd.isoformat(), ed.isoformat()]

        if category:
            if category not in CATEGORIES:
                raise ValueError(
                    f"Unknown category '{category}'. "
                    f"Valid categories: {', '.join(CATEGORIES)}"
                )
            conditions.append("p.category = ?")
            params.append(category)

        where = " AND ".join(conditions)

        # Aggregate metrics
        agg_sql = f"""
            SELECT
                COALESCE(SUM(oi.quantity * oi.unit_price), 0) AS total_revenue,
                COUNT(DISTINCT o.id) AS order_count
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p     ON p.id = oi.product_id
            WHERE {where}
        """
        row = conn.execute(agg_sql, params).fetchone()
        total_revenue = round(row["total_revenue"], 2)
        order_count = row["order_count"]
        avg_order_value = round(total_revenue / order_count, 2) if order_count else 0.0

        # Top 10 products
        top_sql = f"""
            SELECT
                p.id,
                p.name,
                p.category,
                SUM(oi.quantity)                AS units_sold,
                ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p     ON p.id = oi.product_id
            WHERE {where}
            GROUP BY p.id
            ORDER BY revenue DESC
            LIMIT 10
        """
        top_products = [
            {
                "product_id": r["id"],
                "name": r["name"],
                "category": r["category"],
                "units_sold": r["units_sold"],
                "revenue": r["revenue"],
            }
            for r in conn.execute(top_sql, params).fetchall()
        ]

        report = SalesReport(
            start_date=sd.isoformat(),
            end_date=ed.isoformat(),
            category_filter=category,
            total_revenue=total_revenue,
            order_count=order_count,
            average_order_value=avg_order_value,
            top_products=top_products,
        )
        return report.model_dump()
    finally:
        conn.close()


@mcp.tool()
def get_customer_insights(
    customer_id: Optional[int] = None,
    email: Optional[str] = None,
) -> dict[str, Any]:
    """Retrieve a detailed profile for a single customer.

    Look up a customer by their ID or email address and return their
    purchase history, total spend, favourite categories, and recent orders.

    Args:
        customer_id: The numeric customer ID.
        email: The customer's email address.
    """
    if customer_id is None and email is None:
        raise ValueError("Provide at least one of customer_id or email.")

    conn = _get_connection()
    try:
        if customer_id is not None:
            cust = conn.execute(
                "SELECT * FROM customers WHERE id = ?", (customer_id,)
            ).fetchone()
        else:
            cust = conn.execute(
                "SELECT * FROM customers WHERE email = ?", (email,)
            ).fetchone()

        if not cust:
            identifier = customer_id if customer_id is not None else email
            raise ValueError(f"Customer not found: {identifier}")

        cid = cust["id"]

        # Aggregate order stats
        stats = conn.execute(
            """
            SELECT
                COUNT(*)          AS total_orders,
                COALESCE(SUM(total), 0) AS total_spent,
                MAX(order_date)   AS last_order_date
            FROM orders
            WHERE customer_id = ? AND status != 'cancelled'
            """,
            (cid,),
        ).fetchone()

        total_orders = stats["total_orders"]
        total_spent = round(stats["total_spent"], 2)
        avg_value = round(total_spent / total_orders, 2) if total_orders else 0.0

        # Favourite categories (by spend)
        fav_cats = conn.execute(
            """
            SELECT
                p.category,
                ROUND(SUM(oi.quantity * oi.unit_price), 2) AS spent,
                COUNT(DISTINCT o.id) AS order_count
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p     ON p.id = oi.product_id
            WHERE o.customer_id = ? AND o.status != 'cancelled'
            GROUP BY p.category
            ORDER BY spent DESC
            """,
            (cid,),
        ).fetchall()

        # Recent orders (last 10)
        recent = conn.execute(
            """
            SELECT id, order_date, status, total
            FROM orders
            WHERE customer_id = ?
            ORDER BY order_date DESC
            LIMIT 10
            """,
            (cid,),
        ).fetchall()

        insight = CustomerInsight(
            customer_id=cid,
            name=cust["name"],
            email=cust["email"],
            signup_date=cust["signup_date"],
            total_orders=total_orders,
            total_spent=total_spent,
            average_order_value=avg_value,
            favorite_categories=[
                {
                    "category": r["category"],
                    "spent": r["spent"],
                    "order_count": r["order_count"],
                }
                for r in fav_cats
            ],
            last_order_date=stats["last_order_date"],
            recent_orders=[
                {
                    "order_id": r["id"],
                    "date": r["order_date"],
                    "status": r["status"],
                    "total": r["total"],
                }
                for r in recent
            ],
        )
        return insight.model_dump()
    finally:
        conn.close()


@mcp.tool()
def check_inventory_status(
    category: Optional[str] = None,
    low_stock_threshold: int = 10,
) -> dict[str, Any]:
    """Check current inventory levels across all products.

    Returns stock quantities for every product, flags items that are at or
    below the low-stock threshold, and provides an overall summary.
    Optionally filter to a single category.

    Args:
        category: Optional category to filter by
                  (e.g. "Electronics", "Books").
        low_stock_threshold: Stock level at or below which a product is
                             considered low-stock. Defaults to 10.
    """
    conn = _get_connection()
    try:
        conditions: list[str] = []
        params: list[Any] = []

        if category:
            if category not in CATEGORIES:
                raise ValueError(
                    f"Unknown category '{category}'. "
                    f"Valid categories: {', '.join(CATEGORIES)}"
                )
            conditions.append("category = ?")
            params.append(category)

        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        rows = conn.execute(
            f"SELECT * FROM products {where} ORDER BY stock ASC, name ASC",
            params,
        ).fetchall()

        items: list[InventoryItem] = []
        low_count = 0
        for r in rows:
            is_low = r["stock"] <= low_stock_threshold
            if is_low:
                low_count += 1
            items.append(
                InventoryItem(
                    product_id=r["id"],
                    name=r["name"],
                    category=r["category"],
                    price=r["price"],
                    stock_quantity=r["stock"],
                    is_low_stock=is_low,
                )
            )

        report = InventoryReport(
            category_filter=category,
            low_stock_threshold=low_stock_threshold,
            total_products=len(items),
            low_stock_count=low_count,
            items=items,
        )
        return report.model_dump()
    finally:
        conn.close()


@mcp.tool()
def search_orders(
    status: Optional[str] = None,
    customer_email: Optional[str] = None,
    min_amount: Optional[float] = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Search orders with flexible filtering.

    Combine any of the optional filters to narrow down results. Returns
    matching orders sorted by date (most recent first) with customer info
    and item counts.

    Args:
        status: Filter by order status
                (completed, pending, shipped, cancelled, refunded).
        customer_email: Filter by customer email address.
        min_amount: Minimum order total to include.
        limit: Maximum number of results to return (default 20, max 100).
    """
    limit = max(1, min(limit, 100))

    conn = _get_connection()
    try:
        conditions: list[str] = []
        params: list[Any] = []
        filters_applied: dict[str, Any] = {}

        if status:
            if status not in ORDER_STATUSES:
                raise ValueError(
                    f"Unknown status '{status}'. "
                    f"Valid statuses: {', '.join(ORDER_STATUSES)}"
                )
            conditions.append("o.status = ?")
            params.append(status)
            filters_applied["status"] = status

        if customer_email:
            conditions.append("c.email = ?")
            params.append(customer_email)
            filters_applied["customer_email"] = customer_email

        if min_amount is not None:
            conditions.append("o.total >= ?")
            params.append(min_amount)
            filters_applied["min_amount"] = min_amount

        where = ("WHERE " + " AND ".join(conditions)) if conditions else ""

        # Total matching count (before LIMIT)
        count_row = conn.execute(
            f"""
            SELECT COUNT(*) AS cnt
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            {where}
            """,
            params,
        ).fetchone()
        total_results = count_row["cnt"]

        # Fetch orders
        rows = conn.execute(
            f"""
            SELECT
                o.id        AS order_id,
                c.name      AS customer_name,
                c.email     AS customer_email,
                o.order_date,
                o.status,
                o.total,
                (SELECT COUNT(*) FROM order_items WHERE order_id = o.id) AS item_count
            FROM orders o
            JOIN customers c ON c.id = o.customer_id
            {where}
            ORDER BY o.order_date DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

        orders = [
            OrderResult(
                order_id=r["order_id"],
                customer_name=r["customer_name"],
                customer_email=r["customer_email"],
                order_date=r["order_date"],
                status=r["status"],
                total_amount=r["total"],
                item_count=r["item_count"],
            )
            for r in rows
        ]

        result = OrderSearchResult(
            filters_applied=filters_applied,
            total_results=total_results,
            orders=orders,
        )
        return result.model_dump()
    finally:
        conn.close()


@mcp.tool()
def get_business_summary() -> dict[str, Any]:
    """Generate a high-level business dashboard.

    Returns an overview of the entire e-commerce operation including total
    revenue, customer and order counts, revenue broken down by category,
    monthly trends for the last 6 months, and the top 5 customers by
    lifetime spend. Only completed, shipped, and pending orders are
    included in revenue calculations (cancelled and refunded are excluded).
    """
    conn = _get_connection()
    try:
        # Overall metrics
        overall = conn.execute(
            """
            SELECT
                COALESCE(SUM(total), 0) AS total_revenue,
                COUNT(*)                AS total_orders
            FROM orders
            WHERE status NOT IN ('cancelled', 'refunded')
            """
        ).fetchone()

        total_revenue = round(overall["total_revenue"], 2)
        total_orders = overall["total_orders"]
        avg_order = round(total_revenue / total_orders, 2) if total_orders else 0.0

        total_customers = conn.execute(
            "SELECT COUNT(*) AS cnt FROM customers"
        ).fetchone()["cnt"]

        # Revenue by category
        cat_rows = conn.execute(
            """
            SELECT
                p.category,
                ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue,
                COUNT(DISTINCT o.id) AS order_count
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            JOIN products p     ON p.id = oi.product_id
            WHERE o.status NOT IN ('cancelled', 'refunded')
            GROUP BY p.category
            ORDER BY revenue DESC
            """
        ).fetchall()

        revenue_by_category = [
            CategoryRevenue(
                category=r["category"],
                revenue=r["revenue"],
                order_count=r["order_count"],
            )
            for r in cat_rows
        ]

        # Monthly trends (last 6 months)
        six_months_ago = (date.today().replace(day=1) - timedelta(days=180)).replace(
            day=1
        )
        trend_rows = conn.execute(
            """
            SELECT
                strftime('%Y-%m', order_date) AS month,
                ROUND(SUM(total), 2)          AS revenue,
                COUNT(*)                      AS order_count
            FROM orders
            WHERE status NOT IN ('cancelled', 'refunded')
              AND order_date >= ?
            GROUP BY month
            ORDER BY month ASC
            """,
            (six_months_ago.isoformat(),),
        ).fetchall()

        monthly_trends = [
            MonthlyTrend(
                month=r["month"],
                revenue=r["revenue"],
                order_count=r["order_count"],
            )
            for r in trend_rows
        ]

        # Top 5 customers by spend
        top_rows = conn.execute(
            """
            SELECT
                c.id,
                c.name,
                c.email,
                ROUND(SUM(o.total), 2) AS total_spent,
                COUNT(o.id)            AS order_count
            FROM customers c
            JOIN orders o ON o.customer_id = c.id
            WHERE o.status NOT IN ('cancelled', 'refunded')
            GROUP BY c.id
            ORDER BY total_spent DESC
            LIMIT 5
            """
        ).fetchall()

        top_customers = [
            TopCustomer(
                customer_id=r["id"],
                name=r["name"],
                email=r["email"],
                total_spent=r["total_spent"],
                order_count=r["order_count"],
            )
            for r in top_rows
        ]

        summary = BusinessSummary(
            total_revenue=total_revenue,
            total_customers=total_customers,
            total_orders=total_orders,
            average_order_value=avg_order,
            revenue_by_category=revenue_by_category,
            monthly_trends=monthly_trends,
            top_customers=top_customers,
        )
        return summary.model_dump()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Server entry point
# ---------------------------------------------------------------------------

# Initialize the database (creates + seeds on first run only)
_init_database()

if __name__ == "__main__":
    mcp.run()
