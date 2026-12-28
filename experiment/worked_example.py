"""Our own small example: how one wrong guess leads to a bad plan.

We build a tiny film database, estimate the size of each step with the
textbook formulas used by PostgreSQL (paper, section 2.3), count the real
sizes, and then run the last join with two algorithms.

Run: python worked_example.py      (standard library only)
"""
import random
import time

random.seed(7)

# 200 actors, 10 of them born in Paris
actors = [(a, "Paris" if a < 10 else "elsewhere") for a in range(200)]

# 400 films. The 20 French films are all in French, and so are 20 films from
# Belgium and Canada. This is the first correlation (inside one table).
def film(f):
    if f < 20:
        return (f, "FR", "French")
    if f < 40:
        return (f, random.choice(["BE", "CA"]), "French")
    return (f, "other", "other")
films = [film(f) for f in range(400)]

# 2,000 roles, 10 per actor. Paris actors mostly play in French films: 8 roles
# out of 10. This is the second correlation (across a join).
casting = []
for a in range(10):
    casting += [(a, f) for f in random.sample(range(20), 8)]
    casting += [(a, f) for f in random.sample(range(20, 400), 2)]
slots = [a for a in range(10, 200) for _ in range(10)]
french_slots = set(random.sample(range(len(slots)), 20))
for i, a in enumerate(slots):
    casting.append((a, random.randrange(20) if i in french_slots else random.randrange(20, 400)))

# 10,000 reviews, 25 per film
reviews = [(f, n) for f in range(400) for n in range(25)]
random.shuffle(reviews)


# ---- 1. The estimates (uniformity + independence) ----
def share(rows, col, value):
    return sum(r[col] == value for r in rows) / len(rows)

est_actor = len(actors) * share(actors, 1, "Paris")
est_film = len(films) * share(films, 1, "FR") * share(films, 2, "French")
est_ac = len(casting) * est_actor / len(actors)          # |C||A| / max(dom)
est_acf = est_ac * est_film / len(films)                 # |AC||F| / max(dom)

# ---- 2. The real sizes ----
A = {a for a, city in actors if city == "Paris"}
F = {f for f, country, lang in films if country == "FR" and lang == "French"}
AC = [r for r in casting if r[0] in A]
ACF = [r for r in AC if r[1] in F]

print(f"{'step':38}{'estimate':>10}{'real':>8}")
for name, e, r in [("actors born in Paris", est_actor, len(A)),
                   ("French films in French", est_film, len(F)),
                   ("their roles", est_ac, len(AC)),
                   ("their roles in French films in French", est_acf, len(ACF))]:
    print(f"{name:38}{e:>10.1f}{r:>8}")
rounded = max(1, round(est_acf))
print(f"\nThe optimizer rounds {est_acf:.1f} up to {rounded} row, the real size is {len(ACF)}.")

# ---- 3. The last join: + reviews, with no index on reviews ----
print(f"\n{'rows to look at':22}{'nested loop':>13}{'hash join':>11}")
for label, n in [("what it expects", rounded), ("what happens", len(ACF))]:
    print(f"{label:22}{n * len(reviews):>13,}{n + len(reviews):>11,}")


def nested_loop(left, right):
    looked_at, out = 0, []
    for l in left:
        for r in right:
            looked_at += 1
            if l[1] == r[0]:
                out.append(l + r)
    return out, looked_at


def hash_join(left, right):
    looked_at, table, out = 0, {}, []
    for l in left:
        looked_at += 1
        table.setdefault(l[1], []).append(l)
    for r in right:
        looked_at += 1
        for l in table.get(r[0], ()):
            out.append(l + r)
    return out, looked_at


print()
sizes = set()
for algo in (nested_loop, hash_join):
    times = []
    for _ in range(5):
        t = time.perf_counter()
        out, looked_at = algo(ACF, reviews)
        times.append(time.perf_counter() - t)
    sizes.add(len(out))
    print(f"{algo.__name__:12} {len(out):,} result rows, {looked_at:>7,} rows looked at, "
          f"{sorted(times)[2] * 1000:.1f} ms (median of 5)")
assert len(sizes) == 1
