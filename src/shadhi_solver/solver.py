import math
import random
import time
from collections import defaultdict

from .models import (
    ConstraintViolation,
    SolveRequest,
    SolveResponse,
    TableAssignment,
    TableMetrics,
)

HARD_SEPARATE_PENALTY = 10_000.0
HARD_TOGETHER_PENALTY = 5_000.0


def solve_seating(req: SolveRequest) -> SolveResponse:
    """Solve wedding seating using Adaptive O(1) delta Simulated Annealing."""
    t0 = time.perf_counter()
    deadline = t0 + (req.max_time_ms / 1000.0) * 0.92

    n = len(req.guests)
    m = len(req.tables)
    total_capacity = sum(t.capacity for t in req.tables)
    max_table_cap = max((t.capacity for t in req.tables), default=0)

    if n > total_capacity:
        unassigned = [g.id for g in req.guests[total_capacity:]]
        cap_violation = ConstraintViolation(
            type="capacity",
            severity="hard",
            guest_ids=unassigned,
            message=f"Guest count ({n}) exceeds total table capacity ({total_capacity})",
        )
        return SolveResponse(
            status="infeasible",
            affinity_score=0.0,
            objective_score=0.0,
            hard_violations=n - total_capacity,
            soft_violations=0,
            violations=[cap_violation],
            conflict_explanations=[cap_violation.message],
            solve_time_ms=round((time.perf_counter() - t0) * 1000, 2),
            iterations_run=0,
            iterations_executed=0,
            converged_reason="Infeasible: guest count exceeds total table capacity",
            assignments=[],
            unassigned_guests=unassigned,
        )

    guest_idx = {g.id: i for i, g in enumerate(req.guests)}
    table_idx = {t.id: j for j, t in enumerate(req.tables)}
    capacities = [t.capacity for t in req.tables]

    pair_weights: list[dict[int, float]] = [defaultdict(float) for _ in range(n)]
    soft_pair_weights: list[dict[int, float]] = [defaultdict(float) for _ in range(n)]
    zone_bonus: list[list[float]] = [[0.0] * n for _ in range(m)]

    sep_rules: list[tuple[str, int, int, str]] = []
    tog_rules: list[tuple[str, int, int, str]] = []
    zone_rules: list[tuple[str, int, str, float, str]] = []
    soft_pairs: list[tuple[int, int]] = []
    zone_targets: list[tuple[int, list[int]]] = []

    def add_pair_weight(u: int, v: int, w: float, is_soft: bool) -> None:
        if u == v or w == 0.0:
            return
        pair_weights[u][v] += w
        pair_weights[v][u] += w
        if is_soft:
            soft_pair_weights[u][v] += w
            soft_pair_weights[v][u] += w

    # Group/family affinity bonus
    groups: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(req.guests):
        if g.group:
            groups[g.group].append(i)
    if req.same_group_bonus != 0.0:
        for members in groups.values():
            count = len(members)
            for a_pos in range(count):
                u = members[a_pos]
                for b_pos in range(a_pos + 1, count):
                    add_pair_weight(u, members[b_pos], req.same_group_bonus, is_soft=True)

    # VIP mandap_front soft bonus
    if req.vip_mandap_bonus != 0.0:
        mandap_tables = [t_i for t_i, t in enumerate(req.tables) if t.zone == "mandap_front"]
        if mandap_tables:
            for i, g in enumerate(req.guests):
                if g.vip:
                    for t_i in mandap_tables:
                        zone_bonus[t_i][i] += req.vip_mandap_bonus

    # Union-Find to cluster must_sit_together guests
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for rule in req.constraints:
        u = guest_idx[rule.guest_a]
        if rule.type == "zone_preference":
            target_zone = rule.target_zone
            assert target_zone is not None
            matching_tables = [
                t_i for t_i, table in enumerate(req.tables) if table.zone == target_zone
            ]
            for t_i in matching_tables:
                zone_bonus[t_i][u] += rule.weight
            if matching_tables:
                zone_targets.append((u, matching_tables))
            reason = rule.reason or f"Zone preference ({target_zone}): {rule.guest_a}"
            zone_rules.append((rule.id, u, target_zone, rule.weight, reason))
            continue

        assert rule.guest_b is not None
        v = guest_idx[rule.guest_b]
        if rule.type == "prefer_together":
            add_pair_weight(u, v, rule.weight, is_soft=True)
            soft_pairs.append((u, v))
        elif rule.type == "must_separate":
            add_pair_weight(u, v, -HARD_SEPARATE_PENALTY, is_soft=False)
            reason = rule.reason or f"Conflict: {rule.guest_a} & {rule.guest_b}"
            sep_rules.append((rule.id, u, v, reason))
        elif rule.type == "must_sit_together":
            add_pair_weight(u, v, HARD_TOGETHER_PENALTY, is_soft=False)
            reason = rule.reason or f"Must sit together: {rule.guest_a} & {rule.guest_b}"
            tog_rules.append((rule.id, u, v, reason))
            ru, rv = find(u), find(v)
            if ru != rv:
                parent[ru] = rv

    # Pre-solve conflict diagnostics
    conflict_explanations: list[str] = []
    seen_explanations: set[str] = set()

    def add_explanation(msg: str) -> None:
        if msg not in seen_explanations:
            seen_explanations.add(msg)
            conflict_explanations.append(msg)

    comp_members: dict[int, list[int]] = defaultdict(list)
    for i in range(n):
        comp_members[find(i)].append(i)

    for members in comp_members.values():
        if len(members) > max_table_cap:
            sample_ids = ", ".join(req.guests[i].id for i in members[:4])
            add_explanation(
                f"Capacity Overflow Chain: 'must_sit_together' group of {len(members)} guests "
                f"({sample_ids}...) exceeds max table capacity ({max_table_cap})."
            )

    for _rule_id, u, v, _reason in sep_rules:
        gu, gv = req.guests[u], req.guests[v]
        if gu.fixed_table_id and gu.fixed_table_id == gv.fixed_table_id:
            add_explanation(
                f"Pinned Table Conflict: {gu.id} and {gv.id} are both locked to "
                f"{gu.fixed_table_id}, so 'must_separate' cannot be satisfied."
            )
        if find(u) == find(v):
            add_explanation(
                f"Circular Contradiction: {gu.id} and {gv.id} are linked by a "
                f"'must_sit_together' chain yet marked 'must_separate'."
            )

    for _rule_id, u, v, _reason in tog_rules:
        gu, gv = req.guests[u], req.guests[v]
        if (
            gu.fixed_table_id
            and gv.fixed_table_id
            and gu.fixed_table_id != gv.fixed_table_id
        ):
            add_explanation(
                f"Pinned Table Conflict: {gu.id} ({gu.fixed_table_id}) and {gv.id} "
                f"({gv.fixed_table_id}) are locked to different tables, so "
                f"'must_sit_together' cannot be satisfied."
            )

    # Detect when a pinned table is already 100% full of pinned guests and an unpinned partner tries to join
    pinned_per_table: dict[str, int] = defaultdict(int)
    for g in req.guests:
        if g.fixed_table_id is not None:
            pinned_per_table[g.fixed_table_id] += 1

    for members in comp_members.values():
        if len(members) <= 1:
            continue
        pinned_tables_in_comp = {
            req.guests[u].fixed_table_id
            for u in members
            if req.guests[u].fixed_table_id is not None
        }
        if len(pinned_tables_in_comp) == 1:
            p_tid = next(iter(pinned_tables_in_comp))
            p_cap = capacities[table_idx[p_tid]]
            needed = sum(1 for u in members if req.guests[u].fixed_table_id is None)
            if pinned_per_table[p_tid] + needed > p_cap:
                unpinned_sample = ", ".join(
                    req.guests[u].id for u in members if req.guests[u].fixed_table_id is None
                )
                add_explanation(
                    f"Pinned Table Full: {p_tid} already has {pinned_per_table[p_tid]}/{p_cap} "
                    f"pinned guests, so {unpinned_sample} cannot join."
                )

    pair_items: list[list[tuple[int, float]]] = [list(pw.items()) for pw in pair_weights]

    def build_initial_assignment(
        rng: random.Random,
    ) -> tuple[list[int], list[bool], list[ConstraintViolation]]:
        guest_table = [-1] * n
        pinned = [False] * n
        table_size = [0] * m
        fixed_violations: list[ConstraintViolation] = []

        for i, g in enumerate(req.guests):
            if g.fixed_table_id is not None:
                t = table_idx[g.fixed_table_id]
                if table_size[t] < capacities[t]:
                    guest_table[i] = t
                    table_size[t] += 1
                    pinned[i] = True
                else:
                    fixed_violations.append(
                        ConstraintViolation(
                            type="fixed_table",
                            severity="hard",
                            guest_ids=[g.id],
                            table_id=g.fixed_table_id,
                            message=f"Fixed table '{g.fixed_table_id}' is full for guest '{g.id}'",
                        )
                    )

        # Anchor unpinned partners of pinned guests onto the same table when seats exist
        for members in comp_members.values():
            if len(members) <= 1:
                continue
            anchored_tables = [guest_table[u] for u in members if guest_table[u] != -1]
            if anchored_tables:
                target_t = anchored_tables[0]
                for u in members:
                    if guest_table[u] == -1 and table_size[target_t] < capacities[target_t]:
                        guest_table[u] = target_t
                        table_size[target_t] += 1

        unplaced_clusters: dict[int, list[int]] = defaultdict(list)
        for i in range(n):
            if guest_table[i] == -1:
                unplaced_clusters[find(i)].append(i)

        init_members: list[list[int]] = [[] for _ in range(m)]
        for i in range(n):
            if guest_table[i] != -1:
                init_members[guest_table[i]].append(i)

        ordered_clusters = sorted(unplaced_clusters.values(), key=lambda c: (-len(c), c[0]))
        for cluster in ordered_clusters:
            c_len = len(cluster)
            best_t = -1
            best_gain = -1e18
            for t in range(m):
                if table_size[t] + c_len <= capacities[t]:
                    zb_t = zone_bonus[t]
                    members_t = init_members[t]
                    gain = sum(zb_t[u] for u in cluster) + rng.random() * 1e-4
                    for u in cluster:
                        pw_u = pair_weights[u]
                        for w in members_t:
                            gain += pw_u.get(w, 0.0)
                    if gain > best_gain:
                        best_gain = gain
                        best_t = t
            if best_t != -1:
                for u in cluster:
                    guest_table[u] = best_t
                    init_members[best_t].append(u)
                table_size[best_t] += c_len
            else:
                for u in cluster:
                    for t in range(m):
                        if table_size[t] < capacities[t]:
                            guest_table[u] = t
                            init_members[t].append(u)
                            table_size[t] += 1
                            break

        return guest_table, pinned, fixed_violations

    blocks: list[list[int]] = [
        members
        for members in comp_members.values()
        if 2 <= len(members) <= max_table_cap
        and all(req.guests[u].fixed_table_id is None for u in members)
    ]
    in_block = [False] * n
    for blk in blocks:
        for u in blk:
            in_block[u] = True

    def count_hard_violations(gt: list[int], fixed_count: int) -> int:
        hv = fixed_count
        for _rid, u, v, _r in sep_rules:
            if gt[u] == gt[v]:
                hv += 1
        for _rid, u, v, _r in tog_rules:
            if gt[u] != gt[v]:
                hv += 1
        return hv

    theoretical_min_hv = len(conflict_explanations)
    stagnation_limit = max(4_000, n * 15)

    def run_sa_pass(
        guest_table: list[int],
        pinned: list[bool],
        fixed_count: int,
        iters: int,
        t_start: float,
        rng: random.Random,
        enable_early_stop: bool,
    ) -> tuple[list[int], int]:
        table_size = [0] * m
        table_guest_affinity: list[list[float]] = [[0.0] * n for _ in range(m)]
        for u in range(n):
            t = guest_table[u]
            table_size[t] += 1
            tga_t = table_guest_affinity[t]
            for w, weight in pair_items[u]:
                tga_t[w] += weight

        movable = [i for i in range(n) if not pinned[i]]
        num_movable = len(movable)
        if num_movable < 1 or m < 2 or iters <= 0:
            return guest_table, 0

        t_end = 0.05
        cooling_ratio = t_end / t_start
        inv_iters = 1.0 / iters

        tga = table_guest_affinity
        zb = zone_bonus
        gt = guest_table
        ts = table_size
        cap = capacities
        pw = pair_weights
        pi = pair_items
        rand = rng.random
        rr = rng.randrange
        exp = math.exp
        num_blocks = len(blocks)
        num_soft = len(soft_pairs)
        num_zone_targets = len(zone_targets)

        stagnation_steps = 0
        steps_executed = 0

        for step in range(iters):
            steps_executed = step + 1
            if (step & 511) == 511:
                if time.perf_counter() >= deadline:
                    break
                if enable_early_stop and stagnation_steps >= stagnation_limit:
                    if count_hard_violations(gt, fixed_count) <= theoretical_min_hv:
                        break

            temp = t_start * (cooling_ratio ** (step * inv_iters))
            roll = rand()
            improved = False

            if (num_soft > 0 or num_zone_targets > 0) and roll < 0.20:
                # Targeted O(1)-delta swap for prefer_together / zone_preference at 100% capacity
                u = -1
                target_t = -1
                if num_soft > 0 and (num_zone_targets == 0 or rand() < 0.5):
                    a, b = soft_pairs[rr(num_soft)]
                    if gt[a] != gt[b]:
                        if not pinned[a]:
                            u, target_t = a, gt[b]
                        elif not pinned[b]:
                            u, target_t = b, gt[a]
                else:
                    zu, z_tables = zone_targets[rr(num_zone_targets)]
                    if not pinned[zu]:
                        t_curr = gt[zu]
                        if t_curr not in z_tables:
                            u = zu
                            target_t = z_tables[rr(len(z_tables))]

                if u != -1 and target_t != -1 and gt[u] != target_t:
                    if ts[target_t] < cap[target_t]:
                        t_old = gt[u]
                        delta = (tga[target_t][u] - tga[t_old][u]) + (zb[target_t][u] - zb[t_old][u])
                        if delta >= 0.0 or (delta > -50.0 * temp and rand() < exp(delta / temp)):
                            gt[u] = target_t
                            ts[t_old] -= 1
                            ts[target_t] += 1
                            tga_old = tga[t_old]
                            tga_new = tga[target_t]
                            for w, weight in pi[u]:
                                tga_old[w] -= weight
                                tga_new[w] += weight
                            if delta > 1e-9:
                                improved = True
                    else:
                        cands = [v for v in range(n) if gt[v] == target_t and not pinned[v]]
                        if cands:
                            v = cands[rr(len(cands))]
                            t_u = gt[u]
                            t_v = target_t
                            w_uv = pw[u].get(v, 0.0)
                            delta = (
                                (tga[t_v][u] - tga[t_u][u])
                                + (tga[t_u][v] - tga[t_v][v])
                                - 2.0 * w_uv
                                + (zb[t_v][u] - zb[t_u][u])
                                + (zb[t_u][v] - zb[t_v][v])
                            )
                            if delta >= 0.0 or (delta > -50.0 * temp and rand() < exp(delta / temp)):
                                gt[u] = t_v
                                gt[v] = t_u
                                tga_u = tga[t_u]
                                tga_v = tga[t_v]
                                for w, weight in pi[u]:
                                    tga_u[w] -= weight
                                    tga_v[w] += weight
                                for w, weight in pi[v]:
                                    tga_v[w] -= weight
                                    tga_u[w] += weight
                                if delta > 1e-9:
                                    improved = True
            elif num_blocks > 0 and roll < 0.32:
                blk = blocks[rr(num_blocks)]
                t_a = gt[blk[0]]
                if any(gt[u] != t_a for u in blk):
                    stagnation_steps += 1
                    continue
                t_b = rr(m)
                if t_b == t_a:
                    stagnation_steps += 1
                    continue
                b_len = len(blk)
                free_b = cap[t_b] - ts[t_b]
                if free_b >= b_len:
                    delta = 0.0
                    for u in blk:
                        delta += (tga[t_b][u] - tga[t_a][u]) + (zb[t_b][u] - zb[t_a][u])
                    if delta >= 0.0 or (delta > -50.0 * temp and rand() < exp(delta / temp)):
                        tga_a = tga[t_a]
                        tga_b = tga[t_b]
                        for u in blk:
                            gt[u] = t_b
                            ts[t_a] -= 1
                            ts[t_b] += 1
                            for w, weight in pi[u]:
                                tga_a[w] -= weight
                                tga_b[w] += weight
                        if delta > 1e-9:
                            improved = True
                else:
                    need = b_len - free_b
                    candidates = [
                        v for v in range(n) if gt[v] == t_b and not pinned[v] and not in_block[v]
                    ]
                    if len(candidates) >= need and need > 0:
                        swap_out = candidates[:need]
                        delta = 0.0
                        for u in blk:
                            delta += (tga[t_b][u] - tga[t_a][u]) + (zb[t_b][u] - zb[t_a][u])
                        for v in swap_out:
                            delta += (tga[t_a][v] - tga[t_b][v]) + (zb[t_a][v] - zb[t_b][v])
                        for u in blk:
                            pw_u = pw[u]
                            for v in swap_out:
                                delta -= 2.0 * pw_u.get(v, 0.0)
                        if delta >= 0.0 or (delta > -50.0 * temp and rand() < exp(delta / temp)):
                            tga_a = tga[t_a]
                            tga_b = tga[t_b]
                            for u in blk:
                                gt[u] = t_b
                                for w, weight in pi[u]:
                                    tga_a[w] -= weight
                                    tga_b[w] += weight
                            for v in swap_out:
                                gt[v] = t_a
                                for w, weight in pi[v]:
                                    tga_b[w] -= weight
                                    tga_a[w] += weight
                            ts[t_a] += need - b_len
                            ts[t_b] += b_len - need
                            if delta > 1e-9:
                                improved = True
            elif num_movable == 1 or roll < 0.55:
                u = movable[rr(num_movable)]
                t_old = gt[u]
                t_new = rr(m)
                if t_new == t_old or ts[t_new] >= cap[t_new]:
                    stagnation_steps += 1
                    continue
                delta = (tga[t_new][u] - tga[t_old][u]) + (zb[t_new][u] - zb[t_old][u])
                if delta >= 0.0 or (delta > -50.0 * temp and rand() < exp(delta / temp)):
                    gt[u] = t_new
                    ts[t_old] -= 1
                    ts[t_new] += 1
                    tga_old = tga[t_old]
                    tga_new = tga[t_new]
                    for w, weight in pi[u]:
                        tga_old[w] -= weight
                        tga_new[w] += weight
                    if delta > 1e-9:
                        improved = True
            else:
                u = movable[rr(num_movable)]
                v = movable[rr(num_movable)]
                t_u = gt[u]
                t_v = gt[v]
                if t_u == t_v:
                    stagnation_steps += 1
                    continue
                w_uv = pw[u].get(v, 0.0)
                delta = (
                    (tga[t_v][u] - tga[t_u][u])
                    + (tga[t_u][v] - tga[t_v][v])
                    - 2.0 * w_uv
                    + (zb[t_v][u] - zb[t_u][u])
                    + (zb[t_u][v] - zb[t_v][v])
                )
                if delta >= 0.0 or (delta > -50.0 * temp and rand() < exp(delta / temp)):
                    gt[u] = t_v
                    gt[v] = t_u
                    tga_u = tga[t_u]
                    tga_v = tga[t_v]
                    for w, weight in pi[u]:
                        tga_u[w] -= weight
                        tga_v[w] += weight
                    for w, weight in pi[v]:
                        tga_v[w] -= weight
                        tga_u[w] += weight
                    if delta > 1e-9:
                        improved = True

            if improved:
                stagnation_steps = 0
            else:
                stagnation_steps += 1

        return gt, steps_executed

    # Compute adaptive iteration budget (explicit iterations/max_iterations overrides auto)
    use_auto = req.auto_converge and req.iterations is None
    if use_auto:
        base_iters = min(300_000, max(15_000, n * 60 + len(req.constraints) * 400))
    else:
        assert req.iterations is not None
        base_iters = req.iterations

    rng = random.Random(req.seed)
    best_gt, pinned, fixed_violations = build_initial_assignment(rng)
    fixed_count = len(fixed_violations)

    best_gt, primary_steps = run_sa_pass(
        best_gt,
        pinned,
        fixed_count,
        base_iters,
        50.0,
        rng,
        enable_early_stop=use_auto,
    )
    iterations_executed = primary_steps
    best_hv = count_hard_violations(best_gt, fixed_count)

    # Automatic escalating reheating loop (up to 6 restarts within max_time_ms)
    reheats = 0
    if best_hv > theoretical_min_hv and m >= 2:
        reheat_temps = (80.0, 120.0, 180.0, 250.0, 350.0, 500.0)
        reheat_iters = max(4_000, min(40_000, base_iters // 2))
        for idx, t_reheat in enumerate(reheat_temps):
            if best_hv <= theoretical_min_hv or time.perf_counter() >= deadline:
                break
            reheats += 1
            alt_rng = random.Random(req.seed + 101 * (idx + 1))
            if idx % 2 == 0:
                cand_gt, steps = run_sa_pass(
                    list(best_gt),
                    pinned,
                    fixed_count,
                    reheat_iters,
                    t_reheat,
                    alt_rng,
                    enable_early_stop=True,
                )
            else:
                cand_gt, _, _ = build_initial_assignment(alt_rng)
                cand_gt, steps = run_sa_pass(
                    cand_gt,
                    pinned,
                    fixed_count,
                    reheat_iters,
                    t_reheat,
                    alt_rng,
                    enable_early_stop=True,
                )
            iterations_executed += steps
            cand_hv = count_hard_violations(cand_gt, fixed_count)
            if cand_hv < best_hv:
                best_hv = cand_hv
                best_gt = cand_gt

    if best_hv == 0 and reheats == 0:
        converged_reason = f"Converged to OPTIMAL at {iterations_executed:,} steps"
    elif best_hv == 0:
        converged_reason = (
            f"Resolved all constraints after {reheats} "
            f"reheat{'s' if reheats != 1 else ''} ({iterations_executed:,} steps)"
        )
    elif best_hv <= theoretical_min_hv:
        converged_reason = (
            f"Reached theoretical minimum ({best_hv} impossible conflicts) "
            f"at {iterations_executed:,} steps"
        )
    else:
        converged_reason = (
            f"Completed {iterations_executed:,} steps "
            f"({reheats} reheats, {best_hv} hard violations)"
        )

    guest_table = best_gt

    # Collect final members per table
    final_members: list[list[int]] = [[] for _ in range(m)]
    for i, t in enumerate(guest_table):
        final_members[t].append(i)

    # Evaluate hard and soft violations
    table_violations: list[list[ConstraintViolation]] = [[] for _ in range(m)]
    all_violations: list[ConstraintViolation] = list(fixed_violations)
    hard_violations = fixed_count
    soft_violations = 0

    for fv in fixed_violations:
        if fv.table_id and fv.table_id in table_idx:
            table_violations[table_idx[fv.table_id]].append(fv)

    for rule_id, u, v, reason in sep_rules:
        if guest_table[u] == guest_table[v]:
            t_i = guest_table[u]
            hard_violations += 1
            viol = ConstraintViolation(
                rule_id=rule_id,
                type="must_separate",
                severity="hard",
                guest_ids=[req.guests[u].id, req.guests[v].id],
                table_id=req.tables[t_i].id,
                message=reason,
            )
            table_violations[t_i].append(viol)
            all_violations.append(viol)

    for rule_id, u, v, reason in tog_rules:
        if guest_table[u] != guest_table[v]:
            t_i = guest_table[u]
            hard_violations += 1
            viol = ConstraintViolation(
                rule_id=rule_id,
                type="must_sit_together",
                severity="hard",
                guest_ids=[req.guests[u].id, req.guests[v].id],
                table_id=req.tables[t_i].id,
                message=reason,
            )
            table_violations[t_i].append(viol)
            all_violations.append(viol)

    for rule_id, u, target_zone, _weight, reason in zone_rules:
        t_i = guest_table[u]
        if req.tables[t_i].zone != target_zone:
            soft_violations += 1
            viol = ConstraintViolation(
                rule_id=rule_id,
                type="zone_preference",
                severity="soft",
                guest_ids=[req.guests[u].id],
                table_id=req.tables[t_i].id,
                message=reason,
            )
            table_violations[t_i].append(viol)
            all_violations.append(viol)

    # Compute pure affinity_score (without penalty weights) and objective_score
    assignments: list[TableAssignment] = []
    total_affinity = 0.0
    total_objective = 0.0

    for t_i, table in enumerate(req.tables):
        members = final_members[t_i]
        t_affinity = 0.0
        t_objective = 0.0
        zb_t = zone_bonus[t_i]

        vip_count = 0
        sides = {"bride": 0, "groom": 0, "both": 0}

        for a_pos, u in enumerate(members):
            g = req.guests[u]
            if g.vip:
                vip_count += 1
            sides[g.side] += 1

            z_val = zb_t[u]
            t_affinity += z_val
            t_objective += z_val

            spw_u = soft_pair_weights[u]
            pw_u = pair_weights[u]
            for b_pos in range(a_pos + 1, len(members)):
                w = members[b_pos]
                t_affinity += spw_u.get(w, 0.0)
                t_objective += pw_u.get(w, 0.0)

        total_affinity += t_affinity
        total_objective += t_objective
        t_hard = sum(1 for v in table_violations[t_i] if v.severity == "hard")
        occupancy = len(members)
        utilization_pct = round((occupancy / table.capacity) * 100.0, 1) if table.capacity else 0.0

        metrics = TableMetrics(
            occupancy=occupancy,
            capacity=table.capacity,
            utilization_pct=utilization_pct,
            vip_count=vip_count,
            sides=sides,
            affinity_score=round(t_affinity, 2),
            hard_violations=t_hard,
        )
        assignments.append(
            TableAssignment(
                table_id=table.id,
                table_name=table.name,
                zone=table.zone,
                capacity=table.capacity,
                guests=[req.guests[i] for i in members],
                affinity_score=round(t_affinity, 2),
                metrics=metrics,
                violations=table_violations[t_i],
            )
        )

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    status = "optimal" if hard_violations == 0 else "feasible"
    return SolveResponse(
        status=status,
        affinity_score=round(total_affinity, 2),
        objective_score=round(total_objective, 2),
        hard_violations=hard_violations,
        soft_violations=soft_violations,
        violations=all_violations,
        conflict_explanations=conflict_explanations,
        solve_time_ms=elapsed_ms,
        iterations_run=iterations_executed,
        iterations_executed=iterations_executed,
        converged_reason=converged_reason,
        assignments=assignments,
    )
