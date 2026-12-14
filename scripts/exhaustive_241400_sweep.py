import csv
import json
import os
import statistics
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from shadhi_solver.models import ConstraintRule, Guest, SolveRequest, Table
from shadhi_solver.presets import build_default_tables
from shadhi_solver.solver import solve_seating

CHECKPOINT_PATH = REPO_ROOT / "scripts" / "sweep_checkpoint.json"
FAILURES_PATH = REPO_ROOT / "scripts" / "sweep_failures.json"
SUMMARY_PATH = REPO_ROOT / "scripts" / "sweep_summary.json"

ZONES = (
    "mandap_front",
    "bride_pavilion",
    "groom_pavilion",
    "central_courtyard",
    "garden_lounge",
)

# Worker globals
_W_GUESTS: list[Guest] = []
_W_TABLES: list[Table] = []
_W_TABLE_ZONE: dict[str, str] = {}
_W_PINNED_COUNT: dict[str, int] = {}
_W_TABLE_CAP: dict[str, int] = {}


def _load_guests() -> list[Guest]:
    csv_path = REPO_ROOT / "data" / "shaadi_400_guests.csv"
    guests: list[Guest] = []
    with csv_path.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            guests.append(
                Guest(
                    id=row["id"].strip(),
                    name=row["name"].strip(),
                    side=row["side"].strip().lower(),  # type: ignore[arg-type]
                    group=row.get("group", "").strip() or None,
                    vip=row.get("vip", "false").strip().lower() == "true",
                    dietary=row.get("dietary", "").strip() or None,
                    fixed_table_id=row.get("fixed_table_id", "").strip() or None,
                )
            )
    return guests[:400]


def _init_worker() -> None:
    global _W_GUESTS, _W_TABLES, _W_TABLE_ZONE, _W_PINNED_COUNT, _W_TABLE_CAP
    _W_GUESTS = _load_guests()
    _W_TABLES = build_default_tables()
    _W_TABLE_ZONE = {t.id: t.zone for t in _W_TABLES}
    _W_TABLE_CAP = {t.id: t.capacity for t in _W_TABLES}
    _W_PINNED_COUNT = {}
    for g in _W_GUESTS:
        if g.fixed_table_id:
            _W_PINNED_COUNT[g.fixed_table_id] = _W_PINNED_COUNT.get(g.fixed_table_id, 0) + 1


def _is_pair_impossible(rule_type: str, i: int, j: int) -> bool:
    ga, gb = _W_GUESTS[i], _W_GUESTS[j]
    pa, pb = ga.fixed_table_id, gb.fixed_table_id
    if rule_type == "must_separate":
        return bool(pa and pb and pa == pb)
    if rule_type in ("must_sit_together", "prefer_together"):
        if pa and pb and pa != pb:
            return True
        if pa and not pb and _W_PINNED_COUNT.get(pa, 0) >= _W_TABLE_CAP.get(pa, 10):
            return True
        if pb and not pa and _W_PINNED_COUNT.get(pb, 0) >= _W_TABLE_CAP.get(pb, 10):
            return True
    return False


def _eval_single_pair(task: tuple[str, int, int]) -> tuple[bool, bool, float, dict | None]:
    """Returns (is_impossible, passed, solve_time_ms, failure_dict_or_none)."""
    rule_type, i, j = task
    ga, gb = _W_GUESTS[i], _W_GUESTS[j]
    impossible = _is_pair_impossible(rule_type, i, j)
    weight = 100.0 if rule_type == "prefer_together" else 10.0
    rule = ConstraintRule(
        id=f"{rule_type}_{ga.id}_{gb.id}",
        type=rule_type,  # type: ignore[arg-type]
        guest_a=ga.id,
        guest_b=gb.id,
        weight=weight,
    )
    req = SolveRequest(
        guests=_W_GUESTS,
        tables=_W_TABLES,
        constraints=[rule],
        auto_converge=True,
        max_time_ms=8000,
    )
    res = solve_seating(req)

    # Check placement for prefer_together
    same_table = False
    if rule_type == "prefer_together":
        ta = tb = None
        for a in res.assignments:
            for g in a.guests:
                if g.id == ga.id:
                    ta = a.table_id
                elif g.id == gb.id:
                    tb = a.table_id
        same_table = ta is not None and ta == tb

    if impossible:
        if rule_type == "prefer_together":
            passed = res.status == "optimal" and res.hard_violations == 0
        else:
            passed = res.hard_violations >= 1 and len(res.conflict_explanations) >= 1
    else:
        if rule_type == "prefer_together":
            passed = res.status == "optimal" and res.hard_violations == 0 and same_table
        else:
            passed = res.status == "optimal" and res.hard_violations == 0

    failure = None
    if not passed:
        failure = {
            "sweep": rule_type,
            "impossible": impossible,
            "guest_a": ga.id,
            "guest_b": gb.id,
            "pinned_a": ga.fixed_table_id,
            "pinned_b": gb.fixed_table_id,
            "status": res.status,
            "hard_violations": res.hard_violations,
            "soft_violations": res.soft_violations,
            "same_table": same_table,
            "conflict_explanations": res.conflict_explanations,
            "rule": rule.model_dump(mode="json"),
        }
    return impossible, passed, res.solve_time_ms, failure


def _eval_zone_rule(task: tuple[int, str]) -> tuple[bool, bool, float, dict | None]:
    i, target_zone = task
    ga = _W_GUESTS[i]
    pa = ga.fixed_table_id
    impossible = bool(pa and _W_TABLE_ZONE.get(pa) != target_zone)
    rule = ConstraintRule(
        id=f"zone_{ga.id}_{target_zone}",
        type="zone_preference",
        guest_a=ga.id,
        target_zone=target_zone,  # type: ignore[arg-type]
        weight=100.0,
    )
    req = SolveRequest(
        guests=_W_GUESTS,
        tables=_W_TABLES,
        constraints=[rule],
        auto_converge=True,
        max_time_ms=8000,
    )
    res = solve_seating(req)

    if impossible:
        passed = res.status == "optimal" and res.hard_violations == 0
    else:
        passed = res.status == "optimal" and res.hard_violations == 0 and res.soft_violations == 0

    failure = None
    if not passed:
        failure = {
            "sweep": "zone_preference",
            "impossible": impossible,
            "guest_a": ga.id,
            "target_zone": target_zone,
            "pinned_a": pa,
            "status": res.status,
            "hard_violations": res.hard_violations,
            "soft_violations": res.soft_violations,
            "conflict_explanations": res.conflict_explanations,
            "rule": rule.model_dump(mode="json"),
        }
    return impossible, passed, res.solve_time_ms, failure


def _eval_multi_case(case_idx: int) -> tuple[bool, bool, float, dict | None]:
    """2,500 structured multi-condition interaction combinations."""
    unpinned = [g for g in _W_GUESTS if g.fixed_table_id is None]
    offset = (case_idx * 17) % (len(unpinned) - 40)
    pool = unpinned[offset : offset + 40]

    mode = case_idx % 5
    rules: list[ConstraintRule] = []
    impossible = False

    if mode == 0:
        # Overlapping must_sit_together chains (trio + quad + octet) + must_separate between groups
        for k in range(2):
            rules.append(ConstraintRule(id=f"M_TRIO_{k}", type="must_sit_together", guest_a=pool[k].id, guest_b=pool[k + 1].id))
        for k in range(3):
            rules.append(ConstraintRule(id=f"M_QUAD_{k}", type="must_sit_together", guest_a=pool[4 + k].id, guest_b=pool[5 + k].id))
        for k in range(7):
            rules.append(ConstraintRule(id=f"M_OCT_{k}", type="must_sit_together", guest_a=pool[10 + k].id, guest_b=pool[11 + k].id))
        rules.append(ConstraintRule(id="M_SEP_1", type="must_separate", guest_a=pool[0].id, guest_b=pool[4].id))
        rules.append(ConstraintRule(id="M_SEP_2", type="must_separate", guest_a=pool[4].id, guest_b=pool[10].id))
    elif mode == 1:
        # Full 10-seat table must_sit_together + 5 must_separate grudges
        for k in range(9):
            rules.append(ConstraintRule(id=f"M_TEN_{k}", type="must_sit_together", guest_a=pool[k].id, guest_b=pool[k + 1].id))
        for k in range(5):
            rules.append(ConstraintRule(id=f"M_TSEP_{k}", type="must_separate", guest_a=pool[0].id, guest_b=pool[12 + k].id))
    elif mode == 2:
        # Unpinned couple + zone_preference + prefer_together + must_separate
        rules.append(ConstraintRule(id="M_COUP", type="must_sit_together", guest_a=pool[0].id, guest_b=pool[1].id))
        rules.append(ConstraintRule(id="M_ZONE", type="zone_preference", guest_a=pool[0].id, target_zone=ZONES[case_idx % 5], weight=100.0))  # type: ignore[arg-type]
        rules.append(ConstraintRule(id="M_PREF", type="prefer_together", guest_a=pool[2].id, guest_b=pool[3].id, weight=90.0))
        rules.append(ConstraintRule(id="M_SEP", type="must_separate", guest_a=pool[0].id, guest_b=pool[2].id))
    elif mode == 3:
        # Competing soft weights + 6 hard grudges + 4 hard couples
        for k in range(4):
            rules.append(ConstraintRule(id=f"M_C_{k}", type="must_sit_together", guest_a=pool[k * 2].id, guest_b=pool[k * 2 + 1].id))
        for k in range(6):
            rules.append(ConstraintRule(id=f"M_S_{k}", type="must_separate", guest_a=pool[10 + k * 2].id, guest_b=pool[11 + k * 2].id))
        for k in range(6):
            rules.append(ConstraintRule(id=f"M_P_{k}", type="prefer_together", guest_a=pool[24 + k * 2].id, guest_b=pool[25 + k * 2].id, weight=20.0 + k * 15.0))
    else:
        # Impossible contradiction patterns (cycled)
        impossible = True
        sub = (case_idx // 5) % 4
        if sub == 0:
            # Same-table pinned grudge (G001 & G002 both on T01)
            rules.append(ConstraintRule(id="IMP_SAME", type="must_separate", guest_a="G001", guest_b="G002"))
        elif sub == 1:
            # Cross-table pinned couple (G001 on T01, G011 on T02)
            rules.append(ConstraintRule(id="IMP_CROSS", type="must_sit_together", guest_a="G001", guest_b="G011"))
        elif sub == 2:
            # 11-guest chain (> 10 capacity)
            for k in range(10):
                rules.append(ConstraintRule(id=f"IMP_11_{k}", type="must_sit_together", guest_a=pool[k].id, guest_b=pool[k + 1].id))
        else:
            # Triangle contradiction A=B, B=C, A!=C
            rules.append(ConstraintRule(id="IMP_TRI_1", type="must_sit_together", guest_a=pool[0].id, guest_b=pool[1].id))
            rules.append(ConstraintRule(id="IMP_TRI_2", type="must_sit_together", guest_a=pool[1].id, guest_b=pool[2].id))
            rules.append(ConstraintRule(id="IMP_TRI_3", type="must_separate", guest_a=pool[0].id, guest_b=pool[2].id))

    req = SolveRequest(
        guests=_W_GUESTS,
        tables=_W_TABLES,
        constraints=rules,
        auto_converge=True,
        max_time_ms=8000,
    )
    res = solve_seating(req)

    if impossible:
        passed = res.hard_violations >= 1 and len(res.conflict_explanations) >= 1
    else:
        passed = res.status == "optimal" and res.hard_violations == 0

    failure = None
    if not passed:
        failure = {
            "sweep": f"multi_mode_{mode}",
            "case_idx": case_idx,
            "impossible": impossible,
            "status": res.status,
            "hard_violations": res.hard_violations,
            "soft_violations": res.soft_violations,
            "conflict_explanations": res.conflict_explanations,
            "rules": [r.model_dump(mode="json") for r in rules],
        }
    return impossible, passed, res.solve_time_ms, failure


def _save_checkpoint(state: dict) -> None:
    CHECKPOINT_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _run_batch_sweep(
    executor: ProcessPoolExecutor,
    sweep_name: str,
    fn,
    tasks: list,
    checkpoint: dict,
    failures: list[dict],
) -> dict:
    done_count = checkpoint.get(sweep_name, {}).get("done", 0)
    stats = checkpoint.get(sweep_name, {
        "done": 0,
        "total": len(tasks),
        "solvable": 0,
        "solvable_passed": 0,
        "impossible": 0,
        "impossible_passed": 0,
        "failures": 0,
        "times_ms": [],
    })
    if done_count >= len(tasks):
        print(f"[{sweep_name}] Already completed ({done_count}/{len(tasks)}) from checkpoint.")
        return stats

    t_start = time.perf_counter()
    batch_size = 5000
    for start in range(done_count, len(tasks), batch_size):
        batch = tasks[start : start + batch_size]
        for impossible, passed, ms, failure in executor.map(fn, batch, chunksize=200):
            stats["done"] += 1
            if impossible:
                stats["impossible"] += 1
                if passed:
                    stats["impossible_passed"] += 1
            else:
                stats["solvable"] += 1
                if passed:
                    stats["solvable_passed"] += 1
            if not passed and failure is not None:
                stats["failures"] += 1
                failures.append(failure)
            # Keep compact latency sample (every 10th or all for small sweeps) to keep JSON small
            if len(tasks) <= 5000 or (stats["done"] % 10 == 0):
                stats["times_ms"].append(ms)

        elapsed = time.perf_counter() - t_start
        rate = (stats["done"] - done_count) / max(0.001, elapsed)
        print(
            f"[{time.strftime('%H:%M:%S')}] {sweep_name}: {stats['done']}/{len(tasks)} "
            f"({rate:.1f} solves/s) | solvable_pass={stats['solvable_passed']}/{stats['solvable']} "
            f"| impossible_pass={stats['impossible_passed']}/{stats['impossible']} "
            f"| failures={stats['failures']}",
            flush=True,
        )
        checkpoint[sweep_name] = stats
        _save_checkpoint(checkpoint)
        FAILURES_PATH.write_text(json.dumps(failures, indent=2), encoding="utf-8")

    return stats


def main() -> None:
    checkpoint: dict = {}
    if CHECKPOINT_PATH.exists():
        checkpoint = json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))

    failures: list[dict] = []
    if FAILURES_PATH.exists() and checkpoint:
        failures = json.loads(FAILURES_PATH.read_text(encoding="utf-8"))

    workers = os.cpu_count() or 4
    print(f"Starting Exhaustive 241,400 + 2,500 Sweep on {workers} CPU workers...", flush=True)

    pairs_sep = [("must_separate", i, j) for i in range(400) for j in range(i + 1, 400)]
    pairs_tog = [("must_sit_together", i, j) for i in range(400) for j in range(i + 1, 400)]
    pairs_pref = [("prefer_together", i, j) for i in range(400) for j in range(i + 1, 400)]
    zone_tasks = [(i, z) for i in range(400) for z in ZONES]
    multi_tasks = list(range(2500))

    summary: dict[str, dict] = {}
    with ProcessPoolExecutor(max_workers=workers, initializer=_init_worker) as executor:
        for name, fn, tasks in [
            ("must_separate", _eval_single_pair, pairs_sep),
            ("must_sit_together", _eval_single_pair, pairs_tog),
            ("prefer_together", _eval_single_pair, pairs_pref),
            ("zone_preference", _eval_zone_rule, zone_tasks),
            ("multi_condition", _eval_multi_case, multi_tasks),
        ]:
            st = _run_batch_sweep(executor, name, fn, tasks, checkpoint, failures)
            times = sorted(st["times_ms"])
            summary[name] = {
                "total": st["total"],
                "solvable": st["solvable"],
                "solvable_passed": st["solvable_passed"],
                "impossible": st["impossible"],
                "impossible_passed": st["impossible_passed"],
                "failures": st["failures"],
                "min_ms": round(times[0], 2) if times else 0.0,
                "median_ms": round(statistics.median(times), 2) if times else 0.0,
                "mean_ms": round(statistics.mean(times), 2) if times else 0.0,
                "p99_ms": round(times[int(0.99 * len(times))], 2) if times else 0.0,
                "max_ms": round(times[-1], 2) if times else 0.0,
            }

    SUMMARY_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    FAILURES_PATH.write_text(json.dumps(failures, indent=2), encoding="utf-8")
    print("EXHAUSTIVE SWEEP COMPLETE. Summary:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
