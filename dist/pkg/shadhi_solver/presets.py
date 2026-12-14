from .models import Table, ZoneType

DEFAULT_ZONE_PLAN: tuple[tuple[ZoneType, int, str], ...] = (
    ("mandap_front", 8, "Mandap Front"),
    ("bride_pavilion", 8, "Bride Pavilion"),
    ("groom_pavilion", 8, "Groom Pavilion"),
    ("central_courtyard", 8, "Central Courtyard"),
    ("garden_lounge", 8, "Garden Lounge"),
)


def build_default_tables() -> list[Table]:
    """Build 40 banquet tables (T01-T40, 10 seats each = 400 seats) across 5 hall zones."""
    tables: list[Table] = []
    t_num = 1
    for zone, count, prefix in DEFAULT_ZONE_PLAN:
        for idx in range(1, count + 1):
            tables.append(
                Table(
                    id=f"T{t_num:02d}",
                    name=f"{prefix} {idx}",
                    capacity=10,
                    zone=zone,
                )
            )
            t_num += 1
    return tables
