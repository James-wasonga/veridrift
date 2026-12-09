"""Relational schema (spec §6). Immutable source records + structured JSON where appropriate."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Dataset(Base):
    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    namespace: Mapped[str] = mapped_column(String(20))  # official | synthetic
    hash: Mapped[str] = mapped_column(String(64), index=True)
    cutoff: Mapped[str] = mapped_column(String(32))  # last available session (T), as given/shifted
    manifest: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="ready")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (CheckConstraint("namespace in ('official','synthetic')", name="ck_dataset_namespace"),)


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16), default="equity")  # equity | index
    sector: Mapped[str | None] = mapped_column(String(120), nullable=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("dataset_id", "code", name="uq_company_code"),)


class Price(Base):
    __tablename__ = "prices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    session: Mapped[str] = mapped_column(String(32))  # shifted session date as provided
    session_index: Mapped[int] = mapped_column(Integer)
    available_at: Mapped[str] = mapped_column(String(32))
    open: Mapped[float | None] = mapped_column(Float, nullable=True)
    high: Mapped[float | None] = mapped_column(Float, nullable=True)
    low: Mapped[float | None] = mapped_column(Float, nullable=True)
    close: Mapped[float] = mapped_column(Float)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    source_row: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (
        UniqueConstraint("company_id", "session", name="uq_price_company_session"),
        CheckConstraint("close > 0", name="ck_price_positive"),
        Index("ix_price_company_idx", "company_id", "session_index"),
    )


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True, index=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    source_type: Mapped[str] = mapped_column(String(40))
    source_name: Mapped[str] = mapped_column(String(200))  # server-assigned provenance
    title: Mapped[str] = mapped_column(String(400), default="")
    event_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    available_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hash: Mapped[str] = mapped_column(String(64))
    raw_text: Mapped[str] = mapped_column(Text)
    clean_text: Mapped[str] = mapped_column(Text)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)
    origin_file: Mapped[str | None] = mapped_column(String(400), nullable=True)
    firewall_status: Mapped[str] = mapped_column(String(20), default="pending")
    passages: Mapped[list[Passage]] = relationship(back_populates="document", order_by="Passage.ordinal")


class Passage(Base):
    __tablename__ = "passages"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    ordinal: Mapped[int] = mapped_column(Integer)
    locator: Mapped[str] = mapped_column(String(120))
    char_start: Mapped[int] = mapped_column(Integer)
    char_end: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    hash: Mapped[str] = mapped_column(String(64))
    quarantined: Mapped[bool] = mapped_column(Boolean, default=False)
    quarantine_reason: Mapped[str | None] = mapped_column(String(400), nullable=True)
    document: Mapped[Document] = relationship(back_populates="passages")


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), nullable=True, index=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    scope: Mapped[str] = mapped_column(String(20), default="company")  # company | macro | sector | market
    metric: Mapped[str] = mapped_column(String(80), index=True)
    period: Mapped[str | None] = mapped_column(String(40), nullable=True)
    value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(40), nullable=True)
    polarity: Mapped[str] = mapped_column(String(12), default="neutral")  # positive | negative | neutral
    claim_type: Mapped[str] = mapped_column(String(12), default="fact")  # fact | inference | scenario
    statement: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="uncertain")  # verified|contradicted|uncertain|rejected
    entailment: Mapped[str] = mapped_column(String(16), default="uncertain")
    formula: Mapped[str | None] = mapped_column(String(400), nullable=True)
    input_claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    available_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    extractor: Mapped[str] = mapped_column(String(40), default="rule")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    citations: Mapped[list[ClaimCitation]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class ClaimCitation(Base):
    __tablename__ = "claim_citations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"), index=True)
    passage_id: Mapped[str] = mapped_column(ForeignKey("passages.id"), index=True)
    quote: Mapped[str] = mapped_column(Text)
    char_start: Mapped[int] = mapped_column(Integer)  # offsets relative to passage text
    char_end: Mapped[int] = mapped_column(Integer)
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    check_details: Mapped[dict] = mapped_column(JSON, default=dict)
    claim: Mapped[Claim] = relationship(back_populates="citations")


class Contradiction(Base):
    __tablename__ = "contradictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    claim_a: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"))
    claim_b: Mapped[str] = mapped_column(ForeignKey("claims.id", ondelete="CASCADE"))
    metric: Mapped[str] = mapped_column(String(80))
    period: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resolution: Mapped[str] = mapped_column(String(400), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class FeedItem(Base):
    __tablename__ = "feed_items"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text)  # raw, untrusted; rendered escaped only
    source_type: Mapped[str] = mapped_column(String(40))
    provenance: Mapped[dict] = mapped_column(JSON, default=dict)  # server-assigned
    submitted_by: Mapped[str] = mapped_column(String(40), default="judge")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    document_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FirewallDecision(Base):
    __tablename__ = "firewall_decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    item_type: Mapped[str] = mapped_column(String(20))  # document | feed_item | passage
    item_id: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(20))  # verified|unverified|contradicted|suspicious|quarantined
    score: Mapped[float] = mapped_column(Float)
    reason_codes: Mapped[list] = mapped_column(JSON, default=list)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    cluster_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    version: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (CheckConstraint("score >= 0 and score <= 1", name="ck_fw_score"),)


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    as_of: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(20), default="baseline")  # baseline | scenario | hypothetical
    scenario_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    parent_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    companies: Mapped[list] = mapped_column(JSON, default=list)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    config_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    stage: Mapped[str] = mapped_column(String(80), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    agents_mode: Mapped[str | None] = mapped_column(String(40), nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (CheckConstraint("progress >= 0 and progress <= 1", name="ck_run_progress"),)


class AgentOutput(Base):
    __tablename__ = "agent_outputs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    round: Mapped[int] = mapped_column(Integer, default=1)
    mode: Mapped[str] = mapped_column(String(40))  # llm | deterministic_baseline | failed
    valid: Mapped[bool] = mapped_column(Boolean, default=False)
    structured_output: Mapped[dict] = mapped_column(JSON, default=dict)
    validation_errors: Mapped[list] = mapped_column(JSON, default=list)
    provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class LLMCache(Base):
    __tablename__ = "llm_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    model: Mapped[str] = mapped_column(String(80))
    response: Mapped[dict] = mapped_column(JSON)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Forecast(Base):
    __tablename__ = "forecasts"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    as_of: Mapped[str] = mapped_column(String(32))
    target: Mapped[str] = mapped_column(String(200))
    horizon: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16), default="committed")  # committed | excluded
    probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    probability_model_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    uncertainty_method: Mapped[str | None] = mapped_column(String(60), nullable=True)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)
    benchmark_code: Mapped[str] = mapped_column(String(64))
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    features: Mapped[dict] = mapped_column(JSON, default=dict)
    model_version: Mapped[str] = mapped_column(String(80))
    exclusion_reason: Mapped[str | None] = mapped_column(String(400), nullable=True)
    scenario_note: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (
        CheckConstraint("probability is null or (probability >= 0 and probability <= 1)", name="ck_fc_prob"),
        UniqueConstraint("run_id", "company_id", name="uq_fc_run_company"),
    )


class Portfolio(Base):
    __tablename__ = "portfolios"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    as_of: Mapped[str] = mapped_column(String(32))
    cash: Mapped[float] = mapped_column(Float)
    constraints: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    checks: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation: Mapped[dict] = mapped_column(JSON, default=dict)
    method: Mapped[str] = mapped_column(String(40))
    holdings: Mapped[list[Holding]] = relationship(back_populates="portfolio", cascade="all, delete-orphan")
    __table_args__ = (CheckConstraint("cash >= 0 and cash <= 1", name="ck_pf_cash"),)


class Holding(Base):
    __tablename__ = "holdings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    portfolio_id: Mapped[str] = mapped_column(ForeignKey("portfolios.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    weight: Mapped[float] = mapped_column(Float)
    sector: Mapped[str] = mapped_column(String(120))
    expected_excess: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_contribution: Mapped[float | None] = mapped_column(Float, nullable=True)
    portfolio: Mapped[Portfolio] = relationship(back_populates="holdings")
    __table_args__ = (CheckConstraint("weight >= 0 and weight <= 1", name="ck_holding_weight"),)


class Shock(Base):
    __tablename__ = "shocks"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    baseline_run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    scenario_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    feed_item_id: Mapped[str] = mapped_column(ForeignKey("feed_items.id"))
    mode: Mapped[str] = mapped_column(String(20), default="official")  # official | hypothetical
    status: Mapped[str] = mapped_column(String(24), default="screening")
    decision: Mapped[dict] = mapped_column(JSON, default=dict)
    comparison: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Commitment(Base):
    __tablename__ = "commitments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    record_type: Mapped[str] = mapped_column(String(30))  # forecast_set | portfolio | scenario | evaluation
    ref_id: Mapped[str] = mapped_column(String(80), index=True)
    previous_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)
    payload: Mapped[str] = mapped_column(Text)  # canonical JSON
    created_at: Mapped[str] = mapped_column(String(40))  # UTC ISO-8601, part of the hashed envelope


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # walk_forward | firewall_labels | backtest | outcome_scoring
    model_version: Mapped[str] = mapped_column(String(80))
    split_manifest: Mapped[dict] = mapped_column(JSON, default=dict)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str | None] = mapped_column(String(120), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
