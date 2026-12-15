from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

SideType = Literal["bride", "groom", "both"]
ZoneType = Literal[
    "mandap_front",
    "bride_pavilion",
    "groom_pavilion",
    "buffet_zone",
    "garden_lounge",
]
ConstraintType = Literal[
    "must_separate",
    "must_sit_together",
    "prefer_together",
    "zone_preference",
]

VALID_ZONES: tuple[ZoneType, ...] = (
    "mandap_front",
    "bride_pavilion",
    "groom_pavilion",
    "buffet_zone",
    "garden_lounge",
)

LEGACY_ZONE_MAP: dict[str, ZoneType] = {
    "family_wing": "bride_pavilion",
    "friends_lounge": "garden_lounge",
    "general": "buffet_zone",
    "central_courtyard": "buffet_zone",
    "buffet_proximity": "buffet_zone",
    "mandap front": "mandap_front",
    "bride pavilion": "bride_pavilion",
    "groom pavilion": "groom_pavilion",
    "central courtyard": "buffet_zone",
    "buffet proximity": "buffet_zone",
    "buffet zone": "buffet_zone",
    "near buffet": "buffet_zone",
    "buffet": "buffet_zone",
    "garden lounge": "garden_lounge",
}


def _normalize_zone(value: Any) -> Any:
    if isinstance(value, str):
        cleaned = value.strip()
        lowered = cleaned.lower().replace("_", " ")
        if cleaned in LEGACY_ZONE_MAP:
            return LEGACY_ZONE_MAP[cleaned]
        if lowered in LEGACY_ZONE_MAP:
            return LEGACY_ZONE_MAP[lowered]
        return cleaned
    return value


MAX_GUESTS = 500
MAX_TABLES = 60
MAX_ITERATIONS = 500_000


class Guest(BaseModel):
    """Wedding guest with side, family/group, VIP status, and seating metadata."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    side: SideType = "both"
    group: str | None = Field(default=None, max_length=80)
    relation: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=80)
    vip: bool = False
    dietary: str | None = Field(default=None, max_length=120)
    special_note: str = Field(default="", max_length=250)
    notes: str = Field(default="", max_length=250)
    fixed_table_id: str | None = Field(default=None, max_length=64)

    @model_validator(mode="before")
    @classmethod
    def _normalize_family_alias(cls, data: Any) -> Any:
        if isinstance(data, dict):
            copied = dict(data)
            if "family" in copied:
                family_val = copied.pop("family")
                if copied.get("group") is None:
                    copied["group"] = family_val
            if copied.get("relation") is None:
                copied["relation"] = ""
            if copied.get("role") is None:
                copied["role"] = ""
            if copied.get("special_note") is None:
                copied["special_note"] = ""
            if copied.get("notes") is None:
                copied["notes"] = ""
            if not copied.get("relation") and copied.get("role"):
                copied["relation"] = copied["role"]
            if not copied.get("notes") and copied.get("special_note"):
                copied["notes"] = copied["special_note"]
            return copied
        return data


class Table(BaseModel):
    """Banquet table with seating capacity and hall zone."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=120)
    capacity: int = Field(default=10, ge=1, le=50)
    zone: ZoneType = "buffet_zone"

    @model_validator(mode="before")
    @classmethod
    def _normalize_legacy_zone(cls, data: Any) -> Any:
        if isinstance(data, dict) and "zone" in data:
            copied = dict(data)
            copied["zone"] = _normalize_zone(copied["zone"])
            return copied
        return data


class ConstraintRule(BaseModel):
    """Pairwise or zone seating constraint rule."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=1, max_length=64)
    type: ConstraintType
    guest_a: str = Field(min_length=1, max_length=64)
    guest_b: str | None = Field(default=None, min_length=1, max_length=64)
    target_zone: ZoneType | None = None
    weight: float = Field(default=10.0, ge=0.0, le=1000.0)
    reason: str | None = Field(default=None, max_length=250)

    @model_validator(mode="before")
    @classmethod
    def _normalize_rule_zone(cls, data: Any) -> Any:
        if isinstance(data, dict):
            copied = dict(data)
            if "target_zone" in copied and copied["target_zone"] is not None:
                copied["target_zone"] = _normalize_zone(copied["target_zone"])
            if copied.get("type") == "zone_preference" and isinstance(copied.get("guest_b"), str):
                copied["guest_b"] = _normalize_zone(copied["guest_b"])
            return copied
        return data

    @model_validator(mode="after")
    def _validate_rule_targets(self) -> "ConstraintRule":
        if self.type == "zone_preference":
            if self.target_zone is None:
                if self.guest_b in VALID_ZONES:
                    self.target_zone = self.guest_b  # type: ignore[assignment]
                else:
                    raise ValueError(
                        "zone_preference requires target_zone (or guest_b set to a valid zone)"
                    )
        else:
            if not self.guest_b:
                raise ValueError(f"{self.type} requires guest_b")
            if self.guest_a == self.guest_b:
                raise ValueError("guest_a and guest_b must be distinct")
        return self


class SolveRequest(BaseModel):
    """Validated seating optimization request with Lambda safety bounds."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    guests: list[Guest] = Field(min_length=1, max_length=MAX_GUESTS)
    tables: list[Table] = Field(min_length=1, max_length=MAX_TABLES)
    constraints: list[ConstraintRule] = Field(default_factory=list, max_length=5000)
    same_group_bonus: float = Field(default=2.0, ge=0.0, le=100.0)
    vip_mandap_bonus: float = Field(default=5.0, ge=0.0, le=100.0)
    seed: int = Field(default=42, ge=0)
    auto_converge: bool = True
    max_time_ms: int = Field(default=8_000, ge=250, le=25_000)
    iterations: int | None = Field(default=None, ge=100, le=MAX_ITERATIONS)
    max_iterations: int | None = Field(default=None, ge=100, le=MAX_ITERATIONS)

    @model_validator(mode="after")
    def _validate_references(self) -> "SolveRequest":
        if self.iterations is None and self.max_iterations is not None:
            self.iterations = self.max_iterations
        guest_ids = {g.id for g in self.guests}
        if len(guest_ids) != len(self.guests):
            raise ValueError("Duplicate guest IDs are not allowed")

        table_ids = {t.id for t in self.tables}
        if len(table_ids) != len(self.tables):
            raise ValueError("Duplicate table IDs are not allowed")

        for guest in self.guests:
            if guest.fixed_table_id is not None and guest.fixed_table_id not in table_ids:
                raise ValueError(
                    f"Guest '{guest.id}' references unknown fixed_table_id '{guest.fixed_table_id}'"
                )

        for rule in self.constraints:
            if rule.guest_a not in guest_ids:
                raise ValueError(
                    f"Constraint '{rule.id}' references unknown guest_a '{rule.guest_a}'"
                )
            if rule.type != "zone_preference" and rule.guest_b not in guest_ids:
                raise ValueError(
                    f"Constraint '{rule.id}' references unknown guest_b '{rule.guest_b}'"
                )

        return self


class ConstraintViolation(BaseModel):
    """Structured constraint or capacity violation in the final seating plan."""

    rule_id: str | None = None
    type: Literal[
        "must_separate",
        "must_sit_together",
        "zone_preference",
        "fixed_table",
        "capacity",
    ]
    severity: Literal["hard", "soft"]
    guest_ids: list[str]
    table_id: str | None = None
    message: str


class TableMetrics(BaseModel):
    """Per-table occupancy, side balance, VIP count, and score breakdown."""

    occupancy: int
    capacity: int
    utilization_pct: float
    vip_count: int
    sides: dict[str, int]
    affinity_score: float
    hard_violations: int


class TableAssignment(BaseModel):
    """Final guest assignment and metrics for a single table."""

    table_id: str
    table_name: str
    zone: ZoneType
    capacity: int
    guests: list[Guest]
    affinity_score: float
    metrics: TableMetrics
    violations: list[ConstraintViolation] = Field(default_factory=list)


class SolveResponse(BaseModel):
    """Seating optimization result separating pure affinity from penalty weights."""

    status: Literal["optimal", "feasible", "infeasible"]
    affinity_score: float
    objective_score: float
    hard_violations: int
    soft_violations: int
    violations: list[ConstraintViolation] = Field(default_factory=list)
    conflict_explanations: list[str] = Field(default_factory=list)
    solve_time_ms: float
    iterations_run: int
    iterations_executed: int = 0
    converged_reason: str = ""
    assignments: list[TableAssignment]
    unassigned_guests: list[str] = Field(default_factory=list)
