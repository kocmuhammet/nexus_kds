"""Rotalama algoritmaları: TSP (kesin + 2-opt) ve zaman pencereli rotalama (VRPTW)."""
from __future__ import annotations

import itertools


def route_cost(order, D, closed=True) -> float:
    c = sum(D[a][b] for a, b in zip(order, order[1:]))
    if closed and len(order) > 1:
        c += D[order[-1]][order[0]]
    return float(c)


def nearest_neighbor(D, start=0) -> list[int]:
    n = len(D)
    unvisited = set(range(n)) - {start}
    order = [start]
    while unvisited:
        nxt = min(unvisited, key=lambda j: D[order[-1]][j])
        order.append(nxt)
        unvisited.remove(nxt)
    return order


def two_opt(order, D, closed=True, max_pass=100):
    best = list(order)
    best_cost = route_cost(best, D, closed)
    improved, passes = True, 0
    while improved and passes < max_pass:
        improved = False
        passes += 1
        for i in range(1, len(best) - 1):
            for j in range(i + 1, len(best)):
                cand = best[:i] + best[i:j + 1][::-1] + best[j + 1:]
                c = route_cost(cand, D, closed)
                if c < best_cost - 1e-9:
                    best, best_cost, improved = cand, c, True
    return best, best_cost


def solve_tsp(D, start=0, closed=True, exact_limit=8) -> dict:
    """Küçük problemde (<= exact_limit durak) kesin çözüm, büyükte En Yakın Komşu + 2-opt.

    Dönüş: order, cost, baseline_order, baseline_cost (greedy), improvement_pct, method
    """
    n = len(D)
    base_order = nearest_neighbor(D, start)
    base_cost = route_cost(base_order, D, closed)
    if n <= 2:
        return {"order": base_order, "cost": base_cost, "baseline_order": base_order,
                "baseline_cost": base_cost, "improvement_pct": 0.0, "method": "Tek durak"}
    others = [i for i in range(n) if i != start]
    if len(others) <= exact_limit:
        best_order, best_cost = base_order, base_cost
        for perm in itertools.permutations(others):
            cand = [start, *perm]
            c = route_cost(cand, D, closed)
            if c < best_cost - 1e-9:
                best_order, best_cost = cand, c
        method = "Kesin çözüm (tüm permütasyonlar)"
    else:
        best_order, best_cost = two_opt(base_order, D, closed)
        method = "En Yakın Komşu + 2-opt iyileştirme"
    imp = (base_cost - best_cost) / base_cost * 100 if base_cost > 0 else 0.0
    return {"order": best_order, "cost": best_cost, "baseline_order": base_order,
            "baseline_cost": base_cost, "improvement_pct": imp, "method": method}


# ------------------------------------------------------------------------- VRPTW
def _eval_schedule(order, T, service, tw_s, tw_e) -> dict:
    """Depodan (düğüm 0) çıkıp sırayla durakları gezer; bekleme ve gecikmeyi hesaplar (dakika)."""
    t, prev = 0.0, 0
    sched, late_total, wait_total = [], 0.0, 0.0
    for node in order:
        travel = T[prev][node]
        arrival = t + travel
        wait = max(0.0, tw_s[node] - arrival)
        start = arrival + wait
        late = max(0.0, start - tw_e[node])
        depart = start + service[node]
        sched.append({"node": node, "travel": travel, "arrival": arrival, "wait": wait,
                      "start": start, "service": service[node], "depart": depart, "late": late})
        late_total += late
        wait_total += wait
        t, prev = depart, node
    return {"order": list(order), "schedule": sched, "late": late_total, "wait": wait_total, "end": t}


def solve_vrptw(T, service, tw_s, tw_e, exact_limit=7) -> dict:
    """Tek araçlı, zaman pencereli rotalama (açık rota, depo = düğüm 0).

    T       : (n+1)x(n+1) seyahat süresi matrisi (dakika)
    service : düğüm başına servis süresi (dk), uzunluk n+1 (0. eleman kullanılmaz)
    tw_s/tw_e : zaman penceresi başlangıç/bitiş (dk)
    Amaç (sözlük sırası): önce toplam gecikmeyi sıfırla/minimize et, sonra toplam süreyi minimize et.
    """
    n = len(T) - 1
    nodes = list(range(1, n + 1))
    if n == 0:
        return {**_eval_schedule([], T, service, tw_s, tw_e), "method": "Boş rota", "feasible": True}

    def key(r):
        return (round(r["late"], 6), r["end"])

    if n <= exact_limit:
        best = None
        for perm in itertools.permutations(nodes):
            r = _eval_schedule(perm, T, service, tw_s, tw_e)
            if best is None or key(r) < key(best):
                best = r
        method = "Kesin çözüm (tüm sıralamalar)"
    else:
        order = sorted(nodes, key=lambda j: tw_e[j])  # en erken bitiş (EDD) başlangıç çözümü
        best = _eval_schedule(order, T, service, tw_s, tw_e)
        improved = True
        while improved:
            improved = False
            for i in range(n - 1):
                for j in range(i + 1, n):
                    cand = best["order"][:]
                    cand[i], cand[j] = cand[j], cand[i]
                    r = _eval_schedule(cand, T, service, tw_s, tw_e)
                    if key(r) < key(best):
                        best, improved = r, True
        method = "EDD + 2-değişim yerel arama"
    best["method"] = method
    best["feasible"] = best["late"] <= 1e-6
    return best
