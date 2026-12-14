import csv
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from shadhi_solver.handler import lambda_handler
from shadhi_solver.models import ConstraintRule, Guest, SolveRequest
from shadhi_solver.presets import build_default_tables
from shadhi_solver.solver import solve_seating


def load_400_guests() -> list[Guest]:
    csv_path = REPO_ROOT / "data" / "shaadi_400_guests.csv"
    if csv_path.exists():
        guests: list[Guest] = []
        with csv_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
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

    # Fallback deterministic 400 guests with 40 pinned VIPs across T01-T04
    guests = []
    for i in range(400):
        fixed_tid = f"T{(i // 10) + 1:02d}" if i < 40 else None
        guests.append(
            Guest(
                id=f"G{i + 1:03d}",
                name=f"Guest {i + 1}",
                side="bride" if i < 190 else "groom" if i < 380 else "both",
                group=f"Family_{i // 10}",
                vip=(i < 40),
                fixed_table_id=fixed_tid,
            )
        )
    return guests


def _run_case(name: str, req: SolveRequest, use_handler: bool = False) -> dict:
    if use_handler:
        event = {
            "requestContext": {"http": {"method": "POST"}},
            "rawPath": "/solve",
            "body": req.model_dump_json(),
        }
        http_res = lambda_handler(event)
        assert http_res["statusCode"] == 200, f"Handler failed: {http_res}"
        data = json.loads(http_res["body"])
        status = data["status"]
        hard_v = data["hard_violations"]
        soft_v = data["soft_violations"]
        affinity = data["affinity_score"]
        ms = data["solve_time_ms"]
        seated = sum(len(a["guests"]) for a in data["assignments"])
        violations = [v["message"] for v in data.get("violations", [])]
        explanations = data.get("conflict_explanations", [])
    else:
        res = solve_seating(req)
        status = res.status
        hard_v = res.hard_violations
        soft_v = res.soft_violations
        affinity = res.affinity_score
        ms = res.solve_time_ms
        seated = sum(len(a.guests) for a in res.assignments)
        violations = [v.message for v in res.violations]
        explanations = getattr(res, "conflict_explanations", [])

    return {
        "case": name,
        "status": status,
        "seated": seated,
        "hard_violations": hard_v,
        "soft_violations": soft_v,
        "affinity_score": affinity,
        "solve_time_ms": ms,
        "violations": violations[:8],
        "conflict_explanations": explanations,
    }


def run_audit() -> list[dict]:
    base_guests = load_400_guests()
    tables = build_default_tables()

    # Ensure unpinned pool starts after any pinned guests in CSV
    unpinned_ids = [g.id for g in base_guests if g.fixed_table_id is None]
    pinned_guests = [g for g in base_guests if g.fixed_table_id is not None]

    results: list[dict] = []

    # Case A: 400-Guest Baseline (0 rules + 40 pinned VIPs across T01-T04)
    case_a_guests = [
        g.model_copy(
            update={
                "fixed_table_id": f"T{(idx // 10) + 1:02d}" if idx < 40 else None
            }
        )
        for idx, g in enumerate(base_guests)
    ]
    results.append(
        _run_case(
            "Case A: 400-Guest Baseline (0 rules, 40 pinned)",
            SolveRequest(guests=case_a_guests, tables=tables, max_iterations=25_000),
            use_handler=True,
        )
    )

    # Case B: 40 cross-family must_separate grudges at 100% (400/400) capacity
    case_b_rules = [
        ConstraintRule(
            id=f"B_SEP_{i}",
            type="must_separate",
            guest_a=unpinned_ids[i * 2],
            guest_b=unpinned_ids[i * 2 + 1],
            reason=f"Cross-family grudge {i + 1}",
        )
        for i in range(40)
    ]
    results.append(
        _run_case(
            "Case B: 40 must_separate grudges (400/400)",
            SolveRequest(
                guests=base_guests,
                tables=tables,
                constraints=case_b_rules,
                max_iterations=25_000,
            ),
        )
    )

    # Case C: 25 couples (pairs), 5 trios, 3 family clusters (6-8 guests), 1 pinned-anchor couple
    case_c_rules: list[ConstraintRule] = []
    pos = 0
    # 25 couples
    for i in range(25):
        case_c_rules.append(
            ConstraintRule(
                id=f"C_COUPLE_{i}",
                type="must_sit_together",
                guest_a=unpinned_ids[pos],
                guest_b=unpinned_ids[pos + 1],
                reason=f"Couple {i + 1}",
            )
        )
        pos += 2
    # 5 trios
    for i in range(5):
        a, b, c = unpinned_ids[pos], unpinned_ids[pos + 1], unpinned_ids[pos + 2]
        case_c_rules.append(
            ConstraintRule(id=f"C_TRIO_{i}_1", type="must_sit_together", guest_a=a, guest_b=b)
        )
        case_c_rules.append(
            ConstraintRule(id=f"C_TRIO_{i}_2", type="must_sit_together", guest_a=b, guest_b=c)
        )
        pos += 3
    # 3 family clusters of 6, 7, 8 guests
    for c_idx, c_size in enumerate((6, 7, 8)):
        cluster = unpinned_ids[pos : pos + c_size]
        for k in range(len(cluster) - 1):
            case_c_rules.append(
                ConstraintRule(
                    id=f"C_FAM_{c_idx}_{k}",
                    type="must_sit_together",
                    guest_a=cluster[k],
                    guest_b=cluster[k + 1],
                )
            )
        pos += c_size

    # 1 pinned-anchor couple (1 guest pinned to T01 with 9 seats, partner unpinned)
    case_c_guests = [g.model_copy() for g in base_guests]
    # Clear existing T01 pins to leave room on T01 for anchor + partner
    for g in case_c_guests:
        if g.fixed_table_id == "T01":
            g.fixed_table_id = None
    case_c_guests[0].fixed_table_id = "T01"
    case_c_rules.append(
        ConstraintRule(
            id="C_ANCHOR_COUPLE",
            type="must_sit_together",
            guest_a=case_c_guests[0].id,
            guest_b=unpinned_ids[pos],
            reason="Pinned anchor couple",
        )
    )
    results.append(
        _run_case(
            "Case C: Couples + Trios + Family Chains + Pinned Anchor",
            SolveRequest(
                guests=case_c_guests,
                tables=tables,
                constraints=case_c_rules,
                max_iterations=25_000,
            ),
        )
    )

    # Case D: 50 competing prefer_together pairs (weights 10 to 100)
    case_d_rules = [
        ConstraintRule(
            id=f"D_PREF_{i}",
            type="prefer_together",
            guest_a=unpinned_ids[i * 2],
            guest_b=unpinned_ids[i * 2 + 1],
            weight=10.0 + (i % 10) * 10.0,
            reason="Soft affinity",
        )
        for i in range(50)
    ]
    results.append(
        _run_case(
            "Case D: 50 prefer_together (weights 10-100)",
            SolveRequest(
                guests=base_guests,
                tables=tables,
                constraints=case_d_rules,
                max_iterations=25_000,
            ),
        )
    )

    # Case E: 40 zone_preference rules across all 5 zones
    zone_names = [
        "mandap_front",
        "bride_pavilion",
        "groom_pavilion",
        "central_courtyard",
        "garden_lounge",
    ]
    case_e_rules = [
        ConstraintRule(
            id=f"E_ZONE_{i}",
            type="zone_preference",
            guest_a=unpinned_ids[i],
            target_zone=zone_names[i % len(zone_names)],  # type: ignore[arg-type]
            weight=30.0,
            reason="Zone preference",
        )
        for i in range(40)
    ]
    results.append(
        _run_case(
            "Case E: 40 zone_preference (5 zones)",
            SolveRequest(
                guests=base_guests,
                tables=tables,
                constraints=case_e_rules,
                max_iterations=25_000,
            ),
        )
    )

    # Case F: Combined All-4-Conditions Stress Test (25 sep, 20 tog, 40 pref, 30 zone)
    case_f_rules: list[ConstraintRule] = []
    p = 0
    for i in range(25):
        case_f_rules.append(
            ConstraintRule(
                id=f"F_SEP_{i}",
                type="must_separate",
                guest_a=unpinned_ids[p],
                guest_b=unpinned_ids[p + 1],
            )
        )
        p += 2
    for i in range(20):
        case_f_rules.append(
            ConstraintRule(
                id=f"F_TOG_{i}",
                type="must_sit_together",
                guest_a=unpinned_ids[p],
                guest_b=unpinned_ids[p + 1],
            )
        )
        p += 2
    for i in range(40):
        case_f_rules.append(
            ConstraintRule(
                id=f"F_PREF_{i}",
                type="prefer_together",
                guest_a=unpinned_ids[p],
                guest_b=unpinned_ids[p + 1],
                weight=25.0,
            )
        )
        p += 2
    for i in range(30):
        case_f_rules.append(
            ConstraintRule(
                id=f"F_ZONE_{i}",
                type="zone_preference",
                guest_a=unpinned_ids[p + i],
                target_zone=zone_names[i % len(zone_names)],  # type: ignore[arg-type]
                weight=30.0,
            )
        )
    results.append(
        _run_case(
            "Case F: Combined Stress (25 sep, 20 tog, 40 pref, 30 zone)",
            SolveRequest(
                guests=base_guests,
                tables=tables,
                constraints=case_f_rules,
                max_iterations=25_000,
            ),
            use_handler=True,
        )
    )

    # Case G: Contradictory / Impossible Rule Edge Cases
    case_g_guests = [g.model_copy(update={"fixed_table_id": None}) for g in base_guests]
    # 1. Two guests pinned to same T01 with must_separate
    case_g_guests[0].fixed_table_id = "T01"
    case_g_guests[1].fixed_table_id = "T01"
    # 2. Two guests pinned to different tables (T01 vs T02) with must_sit_together
    case_g_guests[2].fixed_table_id = "T01"
    case_g_guests[3].fixed_table_id = "T02"

    case_g_rules: list[ConstraintRule] = [
        ConstraintRule(
            id="G_PIN_SEP",
            type="must_separate",
            guest_a=case_g_guests[0].id,
            guest_b=case_g_guests[1].id,
            reason="Pinned same-table grudge",
        ),
        ConstraintRule(
            id="G_PIN_TOG",
            type="must_sit_together",
            guest_a=case_g_guests[2].id,
            guest_b=case_g_guests[3].id,
            reason="Pinned different-table couple",
        ),
    ]
    # 3. must_sit_together chain of 12 guests (> 10 table capacity)
    for k in range(11):
        case_g_rules.append(
            ConstraintRule(
                id=f"G_OVERFLOW_CHAIN_{k}",
                type="must_sit_together",
                guest_a=case_g_guests[10 + k].id,
                guest_b=case_g_guests[11 + k].id,
            )
        )
    # 4. Circular contradiction: A+B together, B+C together, A!=C separate
    g_a, g_b, g_c = case_g_guests[30].id, case_g_guests[31].id, case_g_guests[32].id
    case_g_rules.extend(
        [
            ConstraintRule(id="G_CIRC_1", type="must_sit_together", guest_a=g_a, guest_b=g_b),
            ConstraintRule(id="G_CIRC_2", type="must_sit_together", guest_a=g_b, guest_b=g_c),
            ConstraintRule(id="G_CIRC_3", type="must_separate", guest_a=g_a, guest_b=g_c),
        ]
    )

    results.append(
        _run_case(
            "Case G: Contradictory / Impossible Rules",
            SolveRequest(
                guests=case_g_guests,
                tables=tables,
                constraints=case_g_rules,
                max_iterations=25_000,
            ),
        )
    )

    return results


if __name__ == "__main__":
    audit_results = run_audit()
    for r in audit_results:
        print(
            f"[{r['status'].upper():8s}] {r['case']} | "
            f"seated={r['seated']}/400 | hard={r['hard_violations']} | soft={r['soft_violations']} | "
            f"affinity={r['affinity_score']} | time={r['solve_time_ms']} ms"
        )
        if r["violations"]:
            for v in r["violations"]:
                print(f"    - Violation: {v}")
        if r["conflict_explanations"]:
            for exp in r["conflict_explanations"]:
                print(f"    - Diagnostic: {exp}")
