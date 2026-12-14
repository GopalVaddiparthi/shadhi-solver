import pytest
from pydantic import ValidationError

from shadhi_solver import (
    MAX_GUESTS,
    MAX_ITERATIONS,
    MAX_TABLES,
    ConstraintRule,
    Guest,
    SolveRequest,
    Table,
    solve_seating,
)


def test_400_guests_grudges_couples_and_performance():
    guests = [
        Guest(
            id=f"G{i:03d}",
            name=f"Guest {i}",
            side="bride" if i < 200 else "groom",
            group=f"Family_{i // 10}",
            vip=(i < 20),
        )
        for i in range(400)
    ]
    zones = ["mandap_front", "family_wing", "friends_lounge", "general"]
    tables = [
        Table(
            id=f"T{j:02d}",
            name=f"Table {j + 1}",
            capacity=10,
            zone=zones[j % len(zones)],
        )
        for j in range(40)
    ]

    constraints: list[ConstraintRule] = []
    # 30 hard grudge pairs (must_separate)
    for idx, i in enumerate(range(0, 60, 2)):
        constraints.append(
            ConstraintRule(
                id=f"SEP_{idx}",
                type="must_separate",
                guest_a=f"G{i:03d}",
                guest_b=f"G{i + 1:03d}",
                reason="Family feud",
            )
        )
    # 40 couples (must_sit_together)
    for idx, i in enumerate(range(100, 180, 2)):
        constraints.append(
            ConstraintRule(
                id=f"TOG_{idx}",
                type="must_sit_together",
                guest_a=f"G{i:03d}",
                guest_b=f"G{i + 1:03d}",
                reason="Couple",
            )
        )

    res = solve_seating(
        SolveRequest(
            guests=guests,
            tables=tables,
            constraints=constraints,
            max_iterations=10_000,
        )
    )

    assert res.status == "optimal"
    assert res.hard_violations == 0
    assert res.violations == []
    assert sum(len(a.guests) for a in res.assignments) == 400
    assert all(len(a.guests) <= a.capacity for a in res.assignments)
    assert all(a.metrics.occupancy == len(a.guests) for a in res.assignments)
    assert res.solve_time_ms < 500.0


def test_zone_preferences_vip_and_affinity_score_separation():
    guests = [
        Guest(id="G1", name="Dadi", side="bride", family="Sharma", vip=True, dietary="veg"),
        Guest(id="G2", name="Nani", side="bride", family="Sharma", vip=True),
        Guest(id="G3", name="Rohan", side="groom", group="College", notes="Friend"),
        Guest(id="G4", name="Kabir", side="groom", group="College"),
    ]
    tables = [
        Table(id="T1", name="Mandap 1", capacity=2, zone="mandap_front"),
        Table(id="T2", name="Friends 1", capacity=2, zone="friends_lounge"),
    ]
    constraints = [
        ConstraintRule(
            id="Z1",
            type="zone_preference",
            guest_a="G1",
            target_zone="mandap_front",
            weight=25.0,
            reason="Elder VIP near mandap",
        ),
        ConstraintRule(
            id="Z2",
            type="zone_preference",
            guest_a="G3",
            guest_b="friends_lounge",
            weight=20.0,
        ),
        ConstraintRule(
            id="T1_RULE",
            type="must_sit_together",
            guest_a="G1",
            guest_b="G2",
        ),
    ]

    res = solve_seating(
        SolveRequest(
            guests=guests,
            tables=tables,
            constraints=constraints,
            same_group_bonus=2.0,
            vip_mandap_bonus=5.0,
            max_iterations=1000,
        )
    )

    assert res.status == "optimal"
    assert res.hard_violations == 0
    assert res.soft_violations == 0
    # affinity_score must NOT include internal HARD_TOGETHER_PENALTY (5000.0)
    assert res.affinity_score < 100.0
    assert res.objective_score > res.affinity_score

    by_table = {a.table_id: a for a in res.assignments}
    assert {g.id for g in by_table["T1"].guests} == {"G1", "G2"}
    assert by_table["T1"].metrics.vip_count == 2
    assert by_table["T1"].metrics.sides["bride"] == 2
    assert by_table["T1"].metrics.utilization_pct == 100.0


def test_infeasible_capacity():
    guests = [Guest(id=f"G{i}", name=f"Guest {i}") for i in range(5)]
    tables = [Table(id="T1", name="Small Table", capacity=3)]

    res = solve_seating(SolveRequest(guests=guests, tables=tables))
    assert res.status == "infeasible"
    assert res.hard_violations == 2
    assert len(res.unassigned_guests) == 2
    assert res.violations[0].type == "capacity"


def test_validation_safety_bounds_and_strict_schema():
    # Exceeding max guests (500)
    with pytest.raises(ValidationError):
        SolveRequest(
            guests=[Guest(id=f"G{i}", name=f"Guest {i}") for i in range(MAX_GUESTS + 1)],
            tables=[Table(id="T1", name="T1", capacity=50)],
        )

    # Exceeding max tables (60)
    with pytest.raises(ValidationError):
        SolveRequest(
            guests=[Guest(id="G1", name="Guest 1")],
            tables=[Table(id=f"T{i}", name=f"Table {i}") for i in range(MAX_TABLES + 1)],
        )

    # Exceeding max iterations (25,000)
    with pytest.raises(ValidationError):
        SolveRequest(
            guests=[Guest(id="G1", name="Guest 1")],
            tables=[Table(id="T1", name="Table 1")],
            max_iterations=MAX_ITERATIONS + 1,
        )

    # Invalid side literal
    with pytest.raises(ValidationError):
        Guest(id="G1", name="Guest 1", side="general")  # type: ignore[arg-type]

    # Invalid zone literal
    with pytest.raises(ValidationError):
        Table(id="T1", name="Table 1", zone="patio")  # type: ignore[arg-type]

    # Unknown guest reference in constraint
    with pytest.raises(ValidationError):
        SolveRequest(
            guests=[Guest(id="G1", name="Guest 1")],
            tables=[Table(id="T1", name="Table 1")],
            constraints=[
                ConstraintRule(
                    id="R1",
                    type="must_separate",
                    guest_a="G1",
                    guest_b="G999",
                )
            ],
        )
