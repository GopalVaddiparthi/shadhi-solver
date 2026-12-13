import math
import random
import time
from collections import defaultdict

from .models import SolveRequest, SolveResponse, TableAssignment

HARD_SEPARATE_PENALTY = 10_000.0
HARD_TOGETHER_PENALTY = 5_000.0


def solve_seating(req: SolveRequest) -> SolveResponse:
    t0 = time.perf_counter()
    rng = random.Random(req.seed)

    n = len(req.guests)
    m = len(req.tables)
    total_capacity = sum(t.capacity for t in req.tables)

    if n > total_capacity:
        return SolveResponse(
            status="infeasible",
            total_score=0.0,
            hard_violations=n - total_capacity,
            solve_time_ms=round((time.perf_counter() - t0) * 1000, 2),
            assignments=[],
            unassigned_guests=[g.id for g in req.guests[total_capacity:]],
        )

    guest_idx = {g.id: i for i, g in enumerate(req.guests)}
    table_idx = {t.id: j for j, t in enumerate(req.tables)}
    capacities = [t.capacity for t in req.tables]

    # Pairwise net delta when two guests share a table vs sit apart:
    # +soft_affinity - hard_separate_penalty + hard_together_penalty
    pair_weights: list[dict[int, float]] = [defaultdict(float) for _ in range(n)]
    sep_pairs: list[tuple[int, int, str]] = []
    tog_pairs: list[tuple[int, int, str]] = []

    def add_weight(u: int, v: int, w: float) -> None:
        if u != v and w != 0.0:
            pair_weights[u][v] += w
            pair_weights[v][u] += w

    # Group affinity bonus
    groups: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(req.guests):
        if g.group:
            groups[g.group].append(i)
    if req.same_group_bonus != 0.0:
        for members in groups.values():
            for a_pos in range(len(members)):
                for b_pos in range(a_pos + 1, len(members)):
                    add_weight(members[a_pos], members[b_pos], req.same_group_bonus)

    for c in req.prefer_together:
        if c.guest_a in guest_idx and c.guest_b in guest_idx:
            add_weight(guest_idx[c.guest_a], guest_idx[c.guest_b], c.weight)

    for c in req.must_separate:
        if c.guest_a in guest_idx and c.guest_b in guest_idx:
            u, v = guest_idx[c.guest_a], guest_idx[c.guest_b]
            add_weight(u, v, -HARD_SEPARATE_PENALTY)
            sep_pairs.append((u, v, c.reason or f"Conflict: {c.guest_a} & {c.guest_b}"))

    # Union-Find to cluster must_sit_together guests for initial placement
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for c in req.must_sit_together:
        if c.guest_a in guest_idx and c.guest_b in guest_idx:
            u, v = guest_idx[c.guest_a], guest_idx[c.guest_b]
            add_weight(u, v, HARD_TOGETHER_PENALTY)
            tog_pairs.append((u, v, c.reason or f"Must sit together: {c.guest_a} & {c.guest_b}"))
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv

    # Initial assignment: pinned guests first, then together-clusters, then remaining
    guest_table = [-1] * n
    pinned = [False] * n
    table_members: list[set[int]] = [set() for _ in range(m)]

    for i, g in enumerate(req.guests):
        if g.fixed_table_id and g.fixed_table_id in table_idx:
            t = table_idx[g.fixed_table_id]
            if len(table_members[t]) < capacities[t]:
                guest_table[i] = t
                table_members[t].add(i)
                pinned[i] = True

    clusters: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        if guest_table[i] == -1:
            clusters[find(i)].append(i)

    ordered_clusters = sorted(clusters.values(), key=lambda c: (-len(c), c[0]))
    for cluster in ordered_clusters:
        best_t = -1
        best_gain = -1e18
        for t in range(m):
            if len(table_members[t]) + len(cluster) <= capacities[t]:
                gain = sum(
                    pair_weights[u].get(w, 0.0)
                    for u in cluster
                    for w in table_members[t]
                )
                if gain > best_gain:
                    best_gain = gain
                    best_t = t
        if best_t != -1:
            for u in cluster:
                guest_table[u] = best_t
                table_members[best_t].add(u)
        else:
            # Split cluster across available seats if no single table fits all
            for u in cluster:
                for t in range(m):
                    if len(table_members[t]) < capacities[t]:
                        guest_table[u] = t
                        table_members[t].add(u)
                        break

    # Simulated annealing with O(degree) delta updates (relocate + swap)
    movable = [i for i in range(n) if not pinned[i]]
    if len(movable) >= 2 and m >= 2:
        t_start, t_end = 50.0, 0.05
        iters = req.max_iterations
        for step in range(iters):
            temp = t_start * ((t_end / t_start) ** (step / iters))
            if rng.random() < 0.5:
                # Relocate move
                u = rng.choice(movable)
                t_old = guest_table[u]
                t_new = rng.randrange(m)
                if t_new == t_old or len(table_members[t_new]) >= capacities[t_new]:
                    continue
                pw = pair_weights[u]
                delta = sum(pw.get(w, 0.0) for w in table_members[t_new]) - sum(
                    pw.get(w, 0.0) for w in table_members[t_old] if w != u
                )
                if delta >= 0.0 or rng.random() < math.exp(delta / temp):
                    table_members[t_old].remove(u)
                    table_members[t_new].add(u)
                    guest_table[u] = t_new
            else:
                # Swap move
                u = rng.choice(movable)
                v = rng.choice(movable)
                t_u, t_v = guest_table[u], guest_table[v]
                if t_u == t_v:
                    continue
                pw_u, pw_v = pair_weights[u], pair_weights[v]
                delta_u = sum(pw_u.get(w, 0.0) for w in table_members[t_v] if w != v) - sum(
                    pw_u.get(w, 0.0) for w in table_members[t_u] if w != u
                )
                delta_v = sum(pw_v.get(w, 0.0) for w in table_members[t_u] if w != u) - sum(
                    pw_v.get(w, 0.0) for w in table_members[t_v] if w != v
                )
                delta = delta_u + delta_v
                if delta >= 0.0 or rng.random() < math.exp(delta / temp):
                    table_members[t_u].remove(u)
                    table_members[t_v].remove(v)
                    table_members[t_u].add(v)
                    table_members[t_v].add(u)
                    guest_table[u], guest_table[v] = t_v, t_u

    # Evaluate final assignments and violations
    table_violations: list[list[str]] = [[] for _ in range(m)]
    hard_violations = 0

    for u, v, reason in sep_pairs:
        if guest_table[u] == guest_table[v]:
            hard_violations += 1
            table_violations[guest_table[u]].append(reason)

    for u, v, reason in tog_pairs:
        if guest_table[u] != guest_table[v]:
            hard_violations += 1
            table_violations[guest_table[u]].append(reason)

    assignments: list[TableAssignment] = []
    total_score = 0.0
    for t_idx, table in enumerate(req.tables):
        members = sorted(table_members[t_idx])
        t_score = 0.0
        for a_pos in range(len(members)):
            for b_pos in range(a_pos + 1, len(members)):
                t_score += pair_weights[members[a_pos]].get(members[b_pos], 0.0)
        total_score += t_score
        assignments.append(
            TableAssignment(
                table_id=table.id,
                table_name=table.name,
                capacity=table.capacity,
                guests=[req.guests[i] for i in members],
                score=round(t_score, 2),
                violations=table_violations[t_idx],
            )
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    status = "optimal" if hard_violations == 0 else "feasible"
    return SolveResponse(
        status=status,
        total_score=round(total_score, 2),
        hard_violations=hard_violations,
        solve_time_ms=elapsed_ms,
        assignments=assignments,
    )
