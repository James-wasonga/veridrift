"""As-of guard: the single place that decides what information was available at time t.

Rules
  * prices: session date <= as_of (a close is available at the end of its session)
  * documents / claims / feed items: available_at <= end of as_of day; undated items are excluded
    unless the organiser declared snapshot availability AND as_of == cutoff
  * as_of may never exceed the dataset cutoff T (sealed period)
  * scenario-scoped records are visible only inside their own scenario
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.models import Claim, Company, Dataset, Document, Price


class LeakageError(ValueError):
    """Raised when a computation would use information from after its as-of time."""


def end_of_day(as_of: str) -> str:
    return f"{as_of[:10]}T23:59:59"


def validate_as_of(ds: Dataset, as_of: str | None) -> str:
    as_of = (as_of or ds.cutoff)[:10]
    try:
        pd.Timestamp(as_of)
    except Exception as e:
        raise LeakageError(f"invalid as_of '{as_of}'") from e
    if as_of > ds.cutoff:
        raise LeakageError(f"as_of {as_of} is after the dataset cutoff {ds.cutoff}; the post-cutoff period is sealed")
    return as_of


def undated_allowed(ds: Dataset, as_of: str) -> bool:
    return str(ds.manifest.get("undated_policy", "exclude")) == "available_at_cutoff" and as_of[:10] == ds.cutoff


def document_filter(ds: Dataset, as_of: str, scenario_id: str | None = None):
    eod = end_of_day(as_of)
    time_ok = Document.available_at <= eod
    if undated_allowed(ds, as_of):
        time_ok = or_(time_ok, Document.available_at.is_(None))
    scen = Document.scenario_id.is_(None) if scenario_id is None else or_(Document.scenario_id.is_(None), Document.scenario_id == scenario_id)
    return and_(Document.dataset_id == ds.id, time_ok, scen)


def claim_filter(ds: Dataset, as_of: str, scenario_id: str | None = None):
    eod = end_of_day(as_of)
    time_ok = Claim.available_at <= eod
    if undated_allowed(ds, as_of):
        time_ok = or_(time_ok, Claim.available_at.is_(None))
    scen = Claim.scenario_id.is_(None) if scenario_id is None else or_(Claim.scenario_id.is_(None), Claim.scenario_id == scenario_id)
    return and_(Claim.dataset_id == ds.id, time_ok, scen)


def price_panel(db: Session, ds: Dataset, as_of: str, field: str = "close", include_index: bool = True) -> pd.DataFrame:
    """Wide panel (rows = session dates, columns = company codes) of prices available at as_of."""
    as_of = validate_as_of(ds, as_of)
    q = (
        select(Price.session, Company.code, getattr(Price, field))
        .join(Company, Company.id == Price.company_id)
        .where(Company.dataset_id == ds.id, Price.session <= as_of)
    )
    if not include_index:
        q = q.where(Company.kind == "equity")
    rows = db.execute(q).all()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=["session", "code", field]).pivot(index="session", columns="code", values=field).sort_index()
    assert_no_future_index(df, as_of)
    return df


def assert_no_future_index(df: pd.DataFrame, as_of: str) -> None:
    if len(df.index) and str(df.index.max())[:10] > as_of[:10]:
        raise LeakageError(f"panel contains sessions after as_of {as_of}")


def assert_available(items: list[str | None], as_of: str, what: str = "record") -> None:
    eod = end_of_day(as_of)
    for t in items:
        if t is not None and t > eod:
            raise LeakageError(f"{what} available at {t} is after as_of {as_of}")
