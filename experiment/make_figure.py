"""Figure of the report, from the two CSV files in results/ (needs matplotlib)."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
REAL, GUESS, GREY = "#0085A3", "#D9661F", "#8A959C"
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False})
p1 = [r for r in csv.DictReader(open(HERE / "results/part1_estimates.csv")) if r["joins"] == "0"]
p2 = list(csv.DictReader(open(HERE / "results/part2_join_orders.csv")))

fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.7))
a.bar([r["decade"] + "s" for r in p1], [int(r["real"]) / 1000 for r in p1], color=REAL, width=0.65)
guess = int(p1[0]["estimate"]) / 1000
a.axhline(guess, color=GUESS, lw=2)
a.text(-0.4, guess + 4, "DuckDB's guess, 123,604", color="#20262E")
a.set_ylabel("films (thousands)")
a.set_title("Films per decade (bars: real)", fontsize=9.5)
a.tick_params(axis="x", rotation=45)

q = {}
for r in p2:
    q.setdefault(r["query"], (float(r["duckdb_ms"]), []))[1].append(float(r["ms"]))
qs = sorted(q.values())
x = range(1, len(qs) + 1)
b.scatter(x, [max(m) for _, m in qs], color=GREY, s=22, marker="^", label="worst random order")
b.scatter(x, [d for d, _ in qs], color=GUESS, s=22, marker="o", label="DuckDB's order")
b.scatter(x, [min(m) for _, m in qs], color=REAL, s=22, marker="v", label="best random order")
b.set_ylim(0, 245)
b.set_xlabel("20 queries, sorted by DuckDB's time")
b.set_ylabel("run time (ms)")
b.set_xticks([1, 5, 10, 15, 20])
b.set_title("Join orders for 5 joins", fontsize=9.5)
b.legend(frameon=False, fontsize=8, ncol=2, loc="upper left", handletextpad=0.2, columnspacing=1)
fig.tight_layout()
fig.savefig(HERE / "results/figure_report.pdf")
