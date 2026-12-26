from pathlib import Path
import duckdb

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/"data"
con=duckdb.connect(str(ROOT/"zippto.duckdb"))
tables={
 "raw_orders":"raw_orders.csv",
 "experiment_assignment":"experiment_assignment.csv",
 "cleaned_delivered_orders":"cleaned_delivered_orders.csv",
 "night_store_calendar":"night_store_calendar.csv",
 "experiment_customer_outcomes":"experiment_customer_outcomes.csv"
}
for table,file in tables.items():
    path=str(DATA/file).replace("\\","/")
    con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM read_csv_auto('{path}', sample_size=-1)")
print("DuckDB database created at",ROOT/"zippto.duckdb")
