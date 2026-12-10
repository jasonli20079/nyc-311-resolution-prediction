"""
Step 2b - Run the SQL analysis queries and the indexing benchmark.

Outputs
  results/sql/<query_name>.csv      one file per query in 03_analysis_queries.sql
  results/index_benchmark.csv       median execution time before/after indexes
  results/sql/explain_<name>.txt    the full EXPLAIN ANALYZE plan for each benchmark

Run from the project root (after database.setup_database):
    python -m database.run_queries                    # queries + benchmark
    python -m database.run_queries --skip-benchmark   # queries only
"""

import json
import statistics

import pandas as pd

import config
from database.db import connect, read_named_queries, strip_comments

BENCHMARK_REPEATS = 7  # each benchmark query is run this many times; the median is kept


def run_analysis_queries(conn, out_dir):
    print("Analysis queries (sql/03_analysis_queries.sql):")
    for name, query in read_named_queries(config.SQL_DIR / "03_analysis_queries.sql"):
        with conn.cursor() as cur:
            cur.execute(query)
            columns = [col.name for col in cur.description]
            result = pd.DataFrame(cur.fetchall(), columns=columns)
        result.to_csv(out_dir / f"{name}.csv", index=False)
        print(f"  {name:<32} {len(result):>4} rows -> results/sql/{name}.csv")


def plan_node_types(plan):
    """Collect the node types (Seq Scan, Index Scan, ...) used anywhere in a JSON plan."""
    nodes = [plan["Node Type"]]
    for child in plan.get("Plans", []):
        nodes += plan_node_types(child)
    return nodes


def run_benchmark(conn, query, name, out_dir):
    """Run an EXPLAIN ANALYZE query several times; return median time and scan types."""
    body = strip_comments(query)
    select_part = body[len("EXPLAIN ANALYZE"):].strip()

    times = []
    with conn.cursor() as cur:
        for _ in range(BENCHMARK_REPEATS):
            cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + select_part)
            result = cur.fetchone()[0]
            result = result if isinstance(result, list) else json.loads(result)
            times.append(result[0]["Execution Time"])
        nodes = plan_node_types(result[0]["Plan"])

        # Save a readable text plan for the report.
        cur.execute("EXPLAIN ANALYZE " + select_part)
        text_plan = "\n".join(row[0] for row in cur.fetchall())
    (out_dir / f"explain_{name}.txt").write_text(text_plan + "\n")

    scans = sorted({n for n in nodes if "Scan" in n})
    return statistics.median(times), ", ".join(scans)


def run_index_benchmark(conn, out_dir):
    print("\nIndexing benchmark (sql/04_indexing_performance.sql):")
    rows = []
    for name, query in read_named_queries(config.SQL_DIR / "04_indexing_performance.sql"):
        if name.startswith("benchmark_"):
            median_ms, scans = run_benchmark(conn, query, name, out_dir)
            query_name, phase = name[len("benchmark_"):].rsplit("_", 1)
            rows.append({"query": query_name, "phase": phase,
                         "median_execution_ms": round(median_ms, 3), "scan_types": scans})
            print(f"  {query_name:<18} {phase:<7} {median_ms:8.3f} ms   [{scans}]")
        else:
            with conn.cursor() as cur:
                cur.execute(query)
            conn.commit()
            print(f"  ran {name}")

    table = pd.DataFrame(rows)
    # Put before/after next to each other and compute the speed-up.
    wide = table.pivot(index="query", columns="phase", values="median_execution_ms")
    wide = wide[["before", "after"]].rename(columns={"before": "before_ms", "after": "after_ms"})
    wide["speedup_x"] = (wide["before_ms"] / wide["after_ms"]).round(2)
    scans = table.pivot(index="query", columns="phase", values="scan_types")
    wide["plan_before"] = scans["before"]
    wide["plan_after"] = scans["after"]
    wide = wide.reset_index()
    wide.to_csv(config.RESULTS_DIR / "index_benchmark.csv", index=False)
    print("\n" + wide.to_string(index=False))
    return wide


def main(benchmark=True):
    """Run the analysis queries, and (unless benchmark=False) the index benchmark.

    The benchmark timings change slightly on every run and every computer, so
    re-running it replaces results/index_benchmark.csv with new numbers. Use
    `--skip-benchmark` to keep the saved benchmark results.
    """
    config.ensure_dirs()
    out_dir = config.RESULTS_DIR / "sql"
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        run_analysis_queries(conn, out_dir)
        if benchmark:
            run_index_benchmark(conn, out_dir)
        else:
            print("\nIndex benchmark skipped (saved results in results/index_benchmark.csv kept).")
    finally:
        conn.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run SQL analysis queries and index benchmark")
    parser.add_argument("--skip-benchmark", action="store_true",
                        help="run only the analysis queries; keep the saved benchmark timings")
    main(benchmark=not parser.parse_args().skip_benchmark)
