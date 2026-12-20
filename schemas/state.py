"""Pydantic models for KonkyoGogi decision pipeline."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator

EVIDENCE_ID = re.compile(r"^E[0-9]{2,}$")
Stance = Literal["go", "conditional_go", "hold", "no_go"]
Verdict = Literal["go", "conditional_go", "small_test_first", "no_go"]
Role = Literal["proponent", "customer", "risk_auditor"]
Confidence = Literal["verified", "estimated", "unverified"]


class Theme(BaseModel):
    question: str = Field(description="決裁したい問い（1文）")
    constraints: list[str] = Field(default_factory=list)
    decision_deadline: str = ""
    outline: str = Field(default="", description="企画骨子（自宅入力用）")


class Evidence(BaseModel):
    id: str
    source: str
    fact: str
    confidence: Confidence

    @field_validator("id")
    @classmethod
    def valid_id(cls, v: str) -> str:
        if not EVIDENCE_ID.match(v):
            raise ValueError("evidence id must match E01, E02, ...")
        return v


class IndependentDraft(BaseModel):
    role: Role
    stance: Stance
    confidence_score: int = Field(ge=1, le=10)
    claim: str = Field(max_length=400)
    cited_evidence_ids: list[str]
    missing_info: list[str] = Field(default_factory=list)

    @field_validator("cited_evidence_ids")
    @classmethod
    def non_empty_citations(cls, v: list[str]) -> list[str]:
        if not v:
            raise ValueError("cited_evidence_ids must not be empty")
        for eid in v:
            if not EVIDENCE_ID.match(eid):
                raise ValueError(f"invalid evidence id: {eid}")
        return v


class Critique(BaseModel):
    from_role: Role
    target_role: Role
    argument_text: str
    acknowledged_point: str
    challenge_point: str


class DebateRound(BaseModel):
    round_num: int = Field(ge=1, le=2)
    critiques: list[Critique]


class OptionCompared(BaseModel):
    option: str
    pros: str
    cons: str
    evidence_ids: list[str]
    score: int = Field(ge=0, le=100)


class NextAction(BaseModel):
    action: str
    owner: str
    deadline: str
    success_metric: str


class Decision(BaseModel):
    verdict: Verdict
    summary: str
    overall_confidence: int = Field(default=5, ge=1, le=10)
    options_compared: list[OptionCompared]
    unresolved_risks: list[str]
    kill_criteria: list[str]
    next_actions: list[NextAction]

    @field_validator("kill_criteria")
    @classmethod
    def at_least_two_kill(cls, v: list[str]) -> list[str]:
        if len(v) < 2:
            raise ValueError("kill_criteria must have at least 2 items")
        return v


class SlideItem(BaseModel):
    slide_num: int = Field(ge=1, le=6)
    title: str
    bullets: list[str] = Field(max_length=4)

    @field_validator("bullets")
    @classmethod
    def bullet_length(cls, v: list[str]) -> list[str]:
        for b in v:
            if len(b) > 40:
                raise ValueError(f"bullet exceeds 40 chars: {b[:20]}...")
        return v


class SlideDeck(BaseModel):
    slides: list[SlideItem]

    @model_validator(mode="after")
    def six_slides(self) -> SlideDeck:
        if len(self.slides) != 6:
            raise ValueError("slide deck must have exactly 6 slides")
        return self


Severity = Literal["ok", "warn", "error"]


class SlideReview(BaseModel):
    slide_num: int = Field(ge=1, le=6)
    severity: Severity
    comment: str


class PptReviewReport(BaseModel):
    reviews: list[SlideReview]


ReconcileKind = Literal["contradiction", "missing_evidence", "wording"]


class ReconcileIssue(BaseModel):
    kind: ReconcileKind
    slide_num: int = Field(ge=0, le=6)
    detail: str


class ReconcileReport(BaseModel):
    issues: list[ReconcileIssue]


class Meta(BaseModel):
    models: dict[str, str] = Field(default_factory=dict)
    llm_calls: int = 0
    estimated_cost_usd: float = 0.0
    temperature: float = 0.0
    provider: str = "mock"


class DecisionState(BaseModel):
    run_id: str = Field(default_factory=lambda: datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S"))
    theme: Theme
    evidences: list[Evidence] = Field(default_factory=list)
    independent_drafts: list[IndependentDraft] = Field(default_factory=list)
    debate_rounds: list[DebateRound] = Field(default_factory=list)
    decision: Decision | None = None
    slide_deck: SlideDeck | None = None
    ppt_review: PptReviewReport | None = None
    reconcile_report: ReconcileReport | None = None
    meta: Meta = Field(default_factory=Meta)
    packet_version: str = "1.2"
    workflow_phase: str = Field(
        default="new",
        description="new → frozen → debated → slides_done → audited",
    )

    @model_validator(mode="after")
    def debate_max_two(self) -> DecisionState:
        if len(self.debate_rounds) > 2:
            raise ValueError("debate_rounds max 2")
        return self

    def evidence_ids(self) -> set[str]:
        return {e.id for e in self.evidences}

    def validate_citations(self, ids: list[str]) -> None:
        known = self.evidence_ids()
        for eid in ids:
            if eid not in known:
                raise ValueError(f"unknown evidence id: {eid}")


def new_run_id() -> str:
    return f"run_{uuid4().hex[:8]}"