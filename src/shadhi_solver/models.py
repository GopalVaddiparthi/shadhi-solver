from typing import Literal
from pydantic import BaseModel, Field


class Guest(BaseModel):
    id: str
    name: str
    side: str = "general"
    group: str | None = None
    fixed_table_id: str | None = None


class Table(BaseModel):
    id: str
    name: str
    capacity: int = Field(default=10, ge=1)
    zone: str = "main"


class ConstraintPair(BaseModel):
    guest_a: str
    guest_b: str
    weight: float = 10.0
    reason: str | None = None


class SolveRequest(BaseModel):
    guests: list[Guest]
    tables: list[Table]
    must_separate: list[ConstraintPair] = Field(default_factory=list)
    must_sit_together: list[ConstraintPair] = Field(default_factory=list)
    prefer_together: list[ConstraintPair] = Field(default_factory=list)
    same_group_bonus: float = 2.0
    seed: int = 42
    max_iterations: int = 10000


class TableAssignment(BaseModel):
    table_id: str
    table_name: str
    capacity: int
    guests: list[Guest]
    score: float
    violations: list[str] = Field(default_factory=list)


class SolveResponse(BaseModel):
    status: Literal["optimal", "feasible", "infeasible"]
    total_score: float
    hard_violations: int
    solve_time_ms: float
    assignments: list[TableAssignment]
    unassigned_guests: list[str] = Field(default_factory=list)
