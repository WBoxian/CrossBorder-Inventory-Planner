"""Download one attributed UCI workbook and cache only the fields required for planning."""

import hashlib
from io import BytesIO
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

import duckdb
import pandas as pd
from python_calamine import CalamineWorkbook

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data/cache"
ZIP = ROOT / "data/raw/retail.zip"
URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
DIGEST = "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb"
SHEETS = ["Year 2009-2010", "Year 2010-2011"]
MARKETS = ("EIRE", "France", "Germany", "Netherlands")
CODES = ("IE", "FR", "DE", "NL")
START = "2009-12-07"
END = "2011-12-05"
TRAIN, VALID, WEEKS = 52, 78, 104
HORIZON = 4


def archive():
    if not ZIP.exists():
        ZIP.parent.mkdir(parents=True, exist_ok=True)
        with urlopen(URL, timeout=120) as response:
            data = response.read(60_000_001)
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise ValueError("Unexpected UCI archive. Check the source and fingerprint.")
        ZIP.write_bytes(data)
    if hashlib.sha256(ZIP.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Local UCI archive checksum mismatch.")
    return ZIP


def code(x):
    return str(int(x)) if isinstance(x, float) and x.is_integer() else str(x).strip()


def extract(db):
    path = archive()
    CACHE.mkdir(parents=True, exist_ok=True)
    parquet = CACHE / ("source-" + DIGEST[:12] + ".parquet")
    if not parquet.exists():
        with ZipFile(path) as z:
            book = CalamineWorkbook.from_filelike(BytesIO(z.read("online_retail_II.xlsx")))
        if book.sheet_names != SHEETS:
            raise ValueError("Unexpected sheets")
        for num, name in enumerate(SHEETS):
            sheet = book.get_sheet_by_name(name, load_merged_cells=False)
            rows = sheet.iter_rows()
            if next(rows) != [
                "Invoice",
                "StockCode",
                "Description",
                "Quantity",
                "InvoiceDate",
                "Price",
                "Customer ID",
                "Country",
            ]:
                raise ValueError("Unexpected columns")
            records = pd.DataFrame.from_records(
                ((num, code(i), code(s), q, t, p, c) for i, s, _, q, t, p, _, c in rows),
                columns=[
                    "source_sheet",
                    "invoice",
                    "sku",
                    "units",
                    "sold_at",
                    "price",
                    "market",
                ],
            )
            db.register("records", records)
            db.execute(
                ("CREATE TABLE staging AS " if not num else "INSERT INTO staging ")
                + "SELECT * FROM records"
            )
            db.unregister("records")
            del rows, records, sheet
        db.execute("COPY staging TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(parquet)])
    db.from_parquet(str(parquet)).create_view("invoice_lines")
    if db.execute("SELECT count(*) FROM invoice_lines").fetchone()[0] != 1_067_371:
        raise ValueError("Incomplete UCI workbook")


def prepare():
    with duckdb.connect() as db:
        db.execute("SET threads = 4")
        extract(db)
        db.execute((ROOT / "sql/orders.sql").read_text("utf8"))
        audit = dict(
            db.execute(
                "SELECT disposition, count(*) FROM tagged GROUP BY 1 ORDER BY 1"
            ).fetchall()
        )
        train_stats = db.sql("""
            SELECT market, count(*) AS lines, count(distinct invoice) AS orders, sum(units) AS units
            FROM tagged WHERE disposition='kept' AND sold_at < DATE '2010-12-06'
            GROUP BY 1 ORDER BY units DESC
        """).fetchall()
        db.register("targets", pd.DataFrame({"market": MARKETS, "hub": CODES}))
        db.execute((ROOT / "sql/weekly.sql").read_text("utf8"))
        weekly = db.execute("SELECT * FROM weekly ORDER BY week, hub, sku").fetchdf()
        if len(weekly) == 0 or weekly["week"].min() != 0 or weekly["week"].max() != WEEKS - 1:
            raise ValueError("Weekly coverage changed")
        totals = db.execute("""SELECT count(*) AS lines, count(DISTINCT invoice) AS invoices,
                        sum(units)::BIGINT AS units, count(DISTINCT sku) AS skus
                        FROM tagged JOIN targets USING(market) WHERE disposition='kept'""").fetchone()
        summary = {
            "source_rows": sum(audit.values()),
            "filter": audit,
            "markets": dict(zip(("lines", "invoices", "units", "skus"), totals, strict=True)),
            "test_market_units": int(weekly.loc[weekly.week >= VALID, "units"].sum()),
        }
        lines = db.execute("""
            SELECT date_diff('week', DATE '2009-12-07', sold_at)::INTEGER AS week,
                   hub, sku, sum(units)::BIGINT AS units
            FROM tagged JOIN targets USING(market) WHERE disposition='kept'
            GROUP BY week, hub, sku, sold_at, invoice ORDER BY sold_at, invoice, hub, sku
        """).fetchdf()
        lines.to_csv(CACHE / "lines.csv", index=False)
        weekly.to_csv(CACHE / "weekly.csv", index=False)
        return weekly, summary, train_stats


if __name__ == "__main__":
    weekly, meta, train = prepare()
    print("Filter counts", meta)
    print("Training only", train[:15])
    print(
        weekly[weekly.week < TRAIN]
        .groupby("hub")
        .agg({"sku": "nunique", "units": "sum", "lines": "sum"})
    )
