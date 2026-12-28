"""Bonus experiment: how good are DuckDB's guesses on the IMDb data of the lab?

Uses the four IMDb tables of the Executor lab (this is NOT the full Join Order
Benchmark, which has 21 tables and 113 queries).

Part 1  Estimated against real number of rows, from 0 to 5 joins.
Part 2  Run time of DuckDB's join order against random join orders.

Run: pip install duckdb
     python duckdb_experiment.py [path to tp-executor-student.zip]
"""
import csv
import json
import random
import statistics as st
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
OUT.mkdir(exist_ok=True)
if len(sys.argv) > 1:
    ZIP = Path(sys.argv[1])
else:
    ZIP = next(HERE.parent.parent.glob("Lab*Executor/tp-executor-student.zip"))

# ---------------------------------------------------------------- load
con = duckdb.connect()
con.execute("SET threads=4")
TABLES = {
    "person": {"idP": "VARCHAR", "name": "VARCHAR", "birthY": "INT"},
    "casting": {"idP": "VARCHAR", "idF": "VARCHAR"},
    "film": {"idF": "VARCHAR", "title": "VARCHAR", "year": "INT"},
    "film_genre": {"idF": "VARCHAR", "genre": "VARCHAR"},
}
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(ZIP) as z:
        for t, cols in TABLES.items():
            path = z.extract(f"tp-executor/data/{t}.tsv", tmp)
            con.execute(
                f"CREATE TABLE {t} AS SELECT * FROM read_csv(?, delim='\t', header=true, "
                f"quote='', escape='', nullstr='\\N', columns={cols})", [path])
con.execute("ANALYZE")
print("DuckDB", duckdb.__version__,
      {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES})

# ---------------------------------------------------------------- queries
# One family of questions: films of a genre and a decade, with an actor of one
# generation and an actor of the next one. Each size adds one table.
GENRES = ["Drama", "Comedy", "Action", "Romance", "Thriller", "Crime",
          "Horror", "Adventure", "Musical", "Western"]
DECADES = list(range(1930, 2020, 10))
BIRTHS = [1900, 1920, 1940, 1960]

JOINS = {
    0: "film f",
    1: "film f JOIN film_genre g ON g.idF = f.idF",
    2: "film f JOIN film_genre g ON g.idF = f.idF JOIN casting c1 ON c1.idF = f.idF",
    3: "film f JOIN film_genre g ON g.idF = f.idF JOIN casting c1 ON c1.idF = f.idF "
       "JOIN person p1 ON p1.idP = c1.idP",
}
JOINS[4] = JOINS[3] + " JOIN casting c2 ON c2.idF = f.idF"
JOINS[5] = JOINS[4] + " JOIN person p2 ON p2.idP = c2.idP"


def where(k, decade, genre, birth):
    parts = [f"f.year BETWEEN {decade} AND {decade + 9}"]
    if k >= 1:
        parts.append(f"g.genre = '{genre}'")
    if k >= 3:
        parts.append(f"p1.birthY BETWEEN {birth} AND {birth + 19}")
    if k >= 5:
        parts.append(f"p2.birthY BETWEEN {birth + 20} AND {birth + 39}")
    return " AND ".join(parts)


def estimate(sql):
    """Estimated rows of the operator just below the final count(*)."""
    plan = json.loads(con.execute("EXPLAIN (FORMAT json) " + sql).fetchall()[0][1])
    node = plan[0]
    while "AGGREGATE" in node["name"] or node["name"] == "PROJECTION":
        node = node["children"][0]
    return int(node["extra_info"]["Estimated Cardinality"])


# ---------------------------------------------------------------- part 1
def real_sizes(k):
    """Real sizes of all queries with k joins, counted in one grouped query."""
    keys = ["f.year // 10 * 10"]
    cond = ["f.year BETWEEN 1930 AND 2019"]
    if k >= 1:
        keys.append("g.genre")
    if k >= 3:
        keys.append("p1.birthY // 20 * 20")
    if k >= 5:
        cond.append("p2.birthY // 20 = p1.birthY // 20 + 1")
    sql = f"SELECT {', '.join(keys)}, count(*) FROM {JOINS[k]} WHERE {' AND '.join(cond)} GROUP BY ALL"
    return {r[:-1]: r[-1] for r in con.execute(sql).fetchall()}


rows = []
for k in JOINS:
    sizes = real_sizes(k)
    for d in DECADES:
        for g in (GENRES if k >= 1 else [None]):
            for b in (BIRTHS if k >= 3 else [None]):
                est = estimate(f"SELECT count(*) FROM {JOINS[k]} WHERE {where(k, d, g, b)}")
                real = sizes.get(tuple(x for x in (d, g, b) if x is not None), 0)
                ratio = max(est, 1) / max(real, 1)
                rows.append(dict(joins=k, decade=d, genre=g, birth=b, estimate=est, real=real,
                                 ratio=ratio, q_error=max(ratio, 1 / ratio)))
with open(OUT / "part1_estimates.csv", "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys())
    w.writeheader()
    w.writerows(rows)


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(p * len(v)))]


print("\nPart 1. q-error = factor between the estimate and the real size")
print(f"{'joins':>5}{'queries':>9}{'empty':>7}{'median':>9}{'90th':>10}{'max':>11}{'>=10x':>8}{'too high':>10}")
for label, keep in (("all queries", lambda r: True), ("non-empty results only", lambda r: r["real"] > 0)):
    print(label)
    for k in JOINS:
        s = [r for r in rows if r["joins"] == k and keep(r)]
        q = [r["q_error"] for r in s]
        print(f"{k:>5}{len(s):>9}{sum(r['real'] == 0 for r in s):>7}{st.median(q):>9.1f}{pct(q, .9):>10.0f}"
              f"{max(q):>11.0f}{sum(x >= 10 for x in q) / len(q):>8.0%}"
              f"{sum(r['ratio'] > 1 for r in s) / len(s):>10.0%}")

# ---------------------------------------------------------------- part 2
EDGES = {("f", "g"): "g.idF = f.idF", ("f", "c1"): "c1.idF = f.idF", ("c1", "p1"): "p1.idP = c1.idP",
         ("f", "c2"): "c2.idF = f.idF", ("c2", "p2"): "p2.idP = c2.idP"}
NAMES = {"f": "film f", "g": "film_genre g", "c1": "casting c1", "p1": "person p1",
         "c2": "casting c2", "p2": "person p2"}


def random_order(rng):
    """Start from a random table and keep adding a random connected one."""
    done = [rng.choice(list(NAMES))]
    sql = NAMES[done[0]]
    while len(done) < len(NAMES):
        a, b = rng.choice([e for e in EDGES if (e[0] in done) != (e[1] in done)])
        new = b if a in done else a
        sql += f" JOIN {NAMES[new]} ON {EDGES[(a, b)]}"
        done.append(new)
    return tuple(done), sql


def run(sql, repeats=3):
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        res = con.execute(sql).fetchone()[0]
        times.append(time.perf_counter() - t)
    return res, st.median(times) * 1000


rng = random.Random(2026)
pool = [r for r in rows if r["joins"] == 5 and r["real"] > 0]
chosen = rng.sample(pool, 20)
out2 = []
for i, r in enumerate(chosen):
    cond = where(5, r["decade"], r["genre"], r["birth"])
    con.execute("SET disabled_optimizers=''")
    n, duck = run(f"SELECT count(*) FROM {JOINS[5]} WHERE {cond}")
    con.execute("SET disabled_optimizers='join_order'")   # keep the order as written
    orders = {}
    while len(orders) < 12:
        o, sql = random_order(rng)
        orders[o] = sql
    for o, sql in orders.items():
        m, ms = run(f"SELECT count(*) FROM {sql} WHERE {cond}")
        assert m == n, "a join order changed the result"
        out2.append(dict(query=i, decade=r["decade"], genre=r["genre"], birth=r["birth"], real=n,
                         estimate=r["estimate"], q_error=r["q_error"], order=" ".join(o),
                         ms=ms, duckdb_ms=duck))
con.execute("SET disabled_optimizers=''")
with open(OUT / "part2_join_orders.csv", "w", newline="") as f:
    w = csv.DictWriter(f, out2[0].keys())
    w.writeheader()
    w.writerows(out2)

print("\nPart 2. 20 random queries with 5 joins, 12 random join orders each (ms, median of 3)")
print(f"{'query':32}{'q-error':>8}{'DuckDB':>8}{'best':>7}{'median':>8}{'worst':>8}")
summary = []
for i in range(len(chosen)):
    s = [r for r in out2 if r["query"] == i]
    ms = [r["ms"] for r in s]
    d = s[0]["duckdb_ms"]
    summary.append((d / min(ms), st.median(ms) / d, max(ms) / d))
    print(f"{s[0]['genre']:>10} {s[0]['decade']}s, born {s[0]['birth']}+   {s[0]['q_error']:>8.0f}{d:>8.0f}"
          f"{min(ms):>7.0f}{st.median(ms):>8.0f}{max(ms):>8.0f}")
print(f"DuckDB against the best random order:   median {st.median(x[0] for x in summary):.2f}x, worst {max(x[0] for x in summary):.2f}x")
print(f"median random order against DuckDB:     median {st.median(x[1] for x in summary):.2f}x")
print(f"worst random order against DuckDB:      median {st.median(x[2] for x in summary):.1f}x, max {max(x[2] for x in summary):.1f}x")
