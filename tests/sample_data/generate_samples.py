"""Generates reproducible sample datasets for Nexora AI testing & demonstrations."""
import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent


def generate_sales_clean(path: Path) -> None:
    rng = random.Random(42)
    regions = ["North America", "EMEA", "APAC", "LATAM"]
    region_weights = [0.38, 0.28, 0.21, 0.13]
    products = [
        ("SKU-1001", "Electronics", 129.0, 74.0),
        ("SKU-1088", "Electronics", 199.0, 118.0),
        ("SKU-2044", "Apparel", 42.5, 22.0),
        ("SKU-3110", "Home Goods", 89.0, 48.0),
        ("SKU-3002", "Home Goods", 54.0, 29.0),
    ]
    start = date(2025, 1, 1)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["order_date", "region", "category", "product_sku", "units_sold", "unit_price", "revenue", "cost", "customer_id"])
        for day_idx in range(730):
            current = start + timedelta(days=day_idx)
            # Mild seasonality + Q3 dip + Q4 surge for realistic BI & forecasting tests
            season = 1.0 + 0.18 * math.sin(2 * math.pi * current.timetuple().tm_yday / 365.0)
            if current.month == 9:
                season *= 0.85
            elif current.month in (11, 12):
                season *= 1.25
            orders_today = 2 if day_idx % 2 == 0 else 1
            for _ in range(orders_today):
                region = rng.choices(regions, weights=region_weights, k=1)[0]
                sku, cat, price, unit_cost = rng.choice(products)
                units = max(1, int(round(rng.randint(3, 18) * season)))
                revenue = round(units * price, 2)
                cost = round(units * unit_cost, 2)
                cust_id = f"C-{rng.randint(1000, 1450)}"
                writer.writerow([current.isoformat(), region, cat, sku, units, price, revenue, cost, cust_id])


def generate_mixed_and_empty(out_dir: Path) -> None:
    (out_dir / "empty_headers_only.csv").write_text("order_date,region,revenue\n", encoding="utf-8")
    (out_dir / "mixed_types.csv").write_text(
        "order_date,amount,region,note\n"
        "2026-01-01,$120.50,North,Good\n"
        "2026-01-02,$240.00,South,N/A\n"
        "2026-01-03,$95.25,East,Regular\n"
        "2026-01-04,null,West,Missing price\n"
        "2026-01-05,\"$1,450.00\",North,Bulk order\n"
        "2026-01-06,$110.00,South,-\n",
        encoding="utf-8",
    )
    (out_dir / "short_series.csv").write_text(
        "month,revenue\n"
        "2026-09-01,12000\n"
        "2026-10-01,13100\n"
        "2026-11-01,14200\n"
        "2026-12-01,15000\n",
        encoding="utf-8",
    )
    (out_dir / "formula_injection.csv").write_text(
        "name,formula\n"
        "safe,hello\n"
        "bad,=CMD|' /C calc'!A0\n"
        "plus,+SUM(1,2)\n",
        encoding="utf-8",
    )


def generate_dirty_xlsx(path: Path) -> None:
    import pandas as pd

    rows = [
        {"order_date": "2026-01-01", "region": "North", "revenue": 100.0, "units": 2},
        {"order_date": "2026-01-01", "region": "North", "revenue": 100.0, "units": 2},  # duplicate
        {"order_date": "2026-01-02", "region": None, "revenue": 150.0, "units": 3},
        {"order_date": "2026-01-03", "region": "South", "revenue": None, "units": 4},
        {"order_date": "2026-01-04", "region": "East", "revenue": 120.0, "units": 2},
        {"order_date": "2026-01-05", "region": "West", "revenue": 115.0, "units": 2},
        {"order_date": "2026-01-06", "region": "North", "revenue": 130.0, "units": 3},
        {"order_date": "2026-01-07", "region": "South", "revenue": 125.0, "units": 2},
        {"order_date": "2026-01-08", "region": "East", "revenue": 9999.0, "units": 1},  # outlier
        {"order_date": "2026-01-09", "region": "West", "revenue": 118.0, "units": 2},
    ]
    pd.DataFrame(rows).to_excel(path, index=False, engine="openpyxl")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    generate_sales_clean(OUT_DIR / "sales_clean.csv")
    generate_mixed_and_empty(OUT_DIR)
    generate_dirty_xlsx(OUT_DIR / "sales_dirty.xlsx")
    print(f"Sample datasets generated in {OUT_DIR}")


if __name__ == "__main__":
    main()
