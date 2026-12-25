"""Pydantic validation models and issue tracking (no full record/PII printing)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


@dataclass
class IssueLog:
    """Collects validation and cleaning flags without printing personal data."""

    issues: list[dict] = field(default_factory=list)

    def add(
        self,
        severity: str,
        rule: str,
        message: str,
        source_file: Optional[str] = None,
        source_sheet: Optional[str] = None,
        source_row: Optional[int] = None,
        entity_id: Optional[str] = None,
    ) -> None:
        self.issues.append(
            {
                "severity": severity,
                "rule": rule,
                "source_file": source_file,
                "source_sheet": source_sheet,
                "source_row": int(source_row) if source_row is not None else None,
                "entity_id": str(entity_id) if entity_id is not None else None,
                "message": message,
            }
        )


class WorkItemModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: int
    title: Optional[str] = None
    sp: Optional[float] = None
    status: Optional[str] = None
    status_group: Optional[str] = None


class PullRequestModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    pr_number: int = Field(ge=1)
    repo: str
    state: str
    is_merged: int = Field(ge=0, le=1)
    additions: int = Field(ge=0)
    deletions: int = Field(ge=0)


class CopilotCostModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    breakdown: str
    gross_usd: Optional[float] = None
    net_usd: Optional[float] = None
    discount_usd: Optional[float] = None
    quantity: Optional[float] = None


class CopilotModelDayModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    day_date: str
    model: str
    code_generations: int = Field(ge=0)
    interactions: int = Field(ge=0)
