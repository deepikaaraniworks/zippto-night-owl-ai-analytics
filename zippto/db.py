"""DuckDB connection with the cleaned tables registered, plus helpers to run SQL files."""
import duckdb

from . import config


def connect(tables):
    con = duckdb.connect()
    for name, frame in tables.items():
        con.register("_tmp", frame)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM _tmp")
        con.unregister("_tmp")
    return con


def question_files():
    return sorted(config.SQL_DIR.glob("q[0-9][0-9]_*.sql"))


def question_text(path):
    return path.read_text(encoding="utf-8").splitlines()[0].lstrip("- ").strip()


def run_questions(con):
    results = []
    for path in question_files():
        sql = path.read_text(encoding="utf-8")
        results.append({"id": path.name[:3].upper(), "question": question_text(path),
                        "file": f"sql/{path.name}", "sql": sql, "result": con.execute(sql).df()})
    return results
