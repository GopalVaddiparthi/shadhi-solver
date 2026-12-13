from shadhi_solver import ConstraintPair, Guest, SolveRequest, Table, solve_seating


def test_400_guests_grudges_and_couples():
    guests = [
        Guest(id=f"G{i:03d}", name=f"Guest {i}", group=f"Family_{i // 10}")
        for i in range(400)
    ]
    tables = [Table(id=f"T{j:02d}", name=f"Table {j + 1}", capacity=10) for j in range(40)]

    # 30 hard grudge pairs (must separate) and 40 couples (must sit together)
    must_separate = [
        ConstraintPair(guest_a=f"G{i:03d}", guest_b=f"G{i + 1:03d}", reason="Family feud")
        for i in range(0, 60, 2)
    ]
    must_sit_together = [
        ConstraintPair(guest_a=f"G{i:03d}", guest_b=f"G{i + 1:03d}", reason="Couple")
        for i in range(100, 180, 2)
    ]

    res = solve_seating(
        SolveRequest(
            guests=guests,
            tables=tables,
            must_separate=must_separate,
            must_sit_together=must_sit_together,
        )
    )

    assert res.status == "optimal"
    assert res.hard_violations == 0
    assert sum(len(a.guests) for a in res.assignments) == 400
    assert all(len(a.guests) <= a.capacity for a in res.assignments)
    assert res.solve_time_ms < 2000.0
