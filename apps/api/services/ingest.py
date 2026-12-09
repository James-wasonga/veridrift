"""Schema-adaptive, as-of-safe ingestion of a frozen market dataset.

The organiser's dataset format is unknown in advance, so files are inspected and mapped
by column semantics (with an optional explicit override in data/instructions/schema_map.json):

  price table      : company id + date + close   (long format), or date + numeric columns (wide)
  company master   : company id + sector, no prices
  text table       : rows with a text/body column (news, filings, transcripts, social posts)
  text documents   : .txt / .md / .html / .pdf files (optional sidecar <name>.meta.json)

Guarantees:
  * Directories/files that look evaluator-only (sealed, outcomes, labels) are never read.
  * Every row after the cutoff T, every non-positive price, every duplicate and every
    unparseable timestamp is rejected and reported in the manifest.
  * Prices and shifted dates are stored exactly as given (no reconstruction).
  * Undated documents are kept but excluded from all as-of queries unless the organiser
    states snapshot availability (UNDATED_POLICY in instructions).
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Company, Dataset, Document, Passage, Price
from services.sanitize import sanitize, segment_passages

log = logging.getLogger("veridrift.ingest")

EXCLUDE_DIR_PATTERN = re.compile(r"sealed|evaluator|outcome|label|answer|holdout|future", re.I)
TABULAR = {".csv", ".tsv", ".json", ".jsonl", ".ndjson"}
TEXTUAL = {".txt", ".md", ".html", ".htm", ".pdf"}
MAX_FILE_BYTES = 200 * 1024 * 1024
INGEST_VERSION = "ingest-1.0"

SYN = {
    "code": ["company_code", "company", "code", "symbol", "ticker", "company_id", "entity", "entity_id", "issuer", "stock",
             "instrument", "security_id", "anon_id", "anonymized_id", "anonymised_id"],
    "date": ["date", "session", "trade_date", "trading_date", "session_date", "day", "timestamp", "datetime", "as_of", "time"],
    "close": ["close", "close_price", "adj_close", "adjusted_close", "closing_price", "price", "last", "close_scaled", "scaled_close"],
    "open": ["open", "open_price", "opening_price"],
    "high": ["high", "high_price"],
    "low": ["low", "low_price"],
    "volume": ["volume", "vol", "traded_volume", "qty", "quantity", "shares_traded"],
    "sector": ["sector", "industry", "gics_sector", "segment", "sector_name"],
    "text": ["text", "body", "content", "transcript", "message", "post", "description", "summary", "article", "full_text"],
    "published": ["published_at", "available_at", "publish_time", "published", "posted_at", "created_at", "release_time",
                  "release_date", "timestamp", "datetime", "date", "time"],
    "event_date": ["event_date", "period_end", "report_date"],
    "title": ["title", "headline", "subject"],
    "source_type": ["source_type", "doc_type", "document_type", "type", "category", "kind", "source"],
    "source_name": ["source_name", "publisher", "outlet", "feed", "channel"],
    "account": ["account_id", "user", "user_id", "author", "handle", "account", "username"],
    "account_age": ["account_age_days", "account_age"],
    "doc_id": ["doc_id", "document_id", "post_id", "item_id", "id", "news_id"],
    "is_index": ["is_index", "is_benchmark", "benchmark_flag"],
}


class IngestError(Exception):
    pass


@dataclass
class FileReport:
    rel: str
    sha256: str
    size: int
    role: str = "unrecognised"
    rows: int = 0
    accepted: int = 0
    mapping: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


@dataclass
class IngestResult:
    dataset_id: str
    created: bool
    manifest: dict


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _norm(c: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(c).strip().lower()).strip("_")


def map_columns(columns: list[str], override: dict | None = None) -> dict[str, str]:
    """Map semantic roles to actual column names. Each actual column is used at most once."""
    norm = {_norm(c): c for c in columns}
    used: set[str] = set()
    mapping: dict[str, str] = {}
    if override:
        for role, col in override.items():
            if col in columns:
                mapping[role] = col
                used.add(col)
    for role in ["code", "close", "open", "high", "low", "volume", "sector", "text", "title", "event_date", "date", "published",
                 "source_type", "source_name", "account", "account_age", "doc_id", "is_index"]:
        if role in mapping:
            continue
        for cand in SYN[role]:
            if cand in norm and norm[cand] not in used:
                mapping[role] = norm[cand]
                used.add(norm[cand])
                break
    # Text tables: when only a generic date column exists it is the publication time.
    if "text" in mapping and "published" not in mapping and "date" in mapping:
        mapping["published"] = mapping.pop("date")
    return mapping


def parse_dates(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, errors="coerce", utc=False, format="mixed")


def _iso_date(ts: pd.Timestamp) -> str:
    return ts.strftime("%Y-%m-%d")


def _iso_ts(ts: pd.Timestamp) -> str:
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return ts.strftime("%Y-%m-%dT%H:%M:%S")


def read_table(path: Path) -> pd.DataFrame:
    ext = path.suffix.lower()
    if ext == ".csv":
        return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding_errors="replace")
    if ext == ".tsv":
        return pd.read_csv(path, sep="\t", dtype=str, keep_default_na=False, na_values=[""], encoding_errors="replace")
    if ext in (".jsonl", ".ndjson"):
        rows = []
        with open(path, encoding="utf-8", errors="replace") as f:
            for i, line in enumerate(f):
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError as e:
                    raise IngestError(f"{path.name}: malformed JSON on line {i + 1}: {e.msg}") from e
                if isinstance(obj, dict):
                    rows.append(obj)
        return pd.DataFrame(rows)
    if ext == ".json":
        try:
            obj = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError as e:
            raise IngestError(f"{path.name}: malformed JSON: {e.msg}") from e
        if isinstance(obj, list):
            return pd.DataFrame([o for o in obj if isinstance(o, dict)])
        if isinstance(obj, dict):
            for v in obj.values():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    return pd.DataFrame(v)
        return pd.DataFrame()
    raise IngestError(f"unsupported tabular format {ext}")


def read_text_file(path: Path) -> str:
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        pages = []
        for i, pg in enumerate(reader.pages):
            pages.append(f"[page {i + 1}]\n" + (pg.extract_text() or ""))
        return "\n\n".join(pages)
    return path.read_text(encoding="utf-8", errors="replace")


def classify_table(df: pd.DataFrame, mapping: dict) -> str:
    has = lambda r: r in mapping  # noqa: E731
    if has("text"):
        return "social" if has("account") else "documents"
    if has("code") and has("date") and has("close"):
        return "prices_long"
    if has("code") and has("sector") and not has("close"):
        return "companies"
    if has("date") and not has("code"):
        numeric = [c for c in df.columns if c != mapping["date"] and pd.to_numeric(df[c], errors="coerce").notna().mean() > 0.9]
        if len(numeric) >= 3:
            return "prices_wide"
    return "unrecognised"


def load_instructions(instructions_dir: Path | None, data_dir: Path) -> dict:
    """Organiser instructions / manifest files declaring cutoff, benchmark, schema overrides."""
    out: dict = {}
    candidates = []
    if instructions_dir and instructions_dir.exists():
        candidates += sorted(instructions_dir.glob("*.json"))
    candidates += sorted(data_dir.glob("*manifest*.json"))
    for p in candidates:
        try:
            obj = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(obj, dict):
            out.setdefault("_sources", []).append(p.name)
            for k, v in obj.items():
                out.setdefault(k, v)
    return out


def _scan(data_dir: Path) -> tuple[list[Path], list[str]]:
    files, excluded = [], []
    for p in sorted(data_dir.rglob("*")):
        rel_parts = p.relative_to(data_dir).parts
        if any(EXCLUDE_DIR_PATTERN.search(part) for part in rel_parts[:-1]) or (p.is_file() and EXCLUDE_DIR_PATTERN.search(p.name)):
            if p.is_file():
                excluded.append(p.relative_to(data_dir).as_posix())
            continue
        if not p.is_file() or p.name.startswith("."):
            continue
        if p.name.endswith(".meta.json") or "manifest" in p.name.lower() or p.name.lower() in ("readme.md", "schema_map.json"):
            continue
        files.append(p)
    return files, excluded


def ingest_directory(db: Session, data_dir: Path, namespace: str, instructions_dir: Path | None = None,
                     name: str | None = None, force: bool = False) -> IngestResult:
    if namespace not in ("official", "synthetic"):
        raise IngestError("namespace must be official or synthetic")
    data_dir = data_dir.resolve()
    if not data_dir.exists():
        raise IngestError(f"data directory not found: {data_dir}")
    instr = load_instructions(instructions_dir, data_dir)
    if instr.get("namespace") and instr["namespace"] != namespace:
        raise IngestError(f"namespace mismatch: files declare '{instr['namespace']}', import requested '{namespace}' (mixed namespaces are rejected)")
    files, excluded = _scan(data_dir)
    if not files:
        raise IngestError(f"no ingestible files in {data_dir}")
    overrides = instr.get("schema_map", {}) if isinstance(instr.get("schema_map"), dict) else {}

    reports: list[FileReport] = []
    rejected: list[dict] = []
    tables: dict[str, list[tuple[FileReport, pd.DataFrame, dict]]] = {}
    text_files: list[tuple[FileReport, Path]] = []
    for p in files:
        rel = p.relative_to(data_dir).as_posix()
        size = p.stat().st_size
        rep = FileReport(rel=rel, sha256=sha256_file(p), size=size)
        reports.append(rep)
        if size > MAX_FILE_BYTES:
            rep.notes.append("skipped: exceeds size limit")
            continue
        ext = p.suffix.lower()
        try:
            if ext in TABULAR:
                df = read_table(p)
                mapping = map_columns(list(df.columns), overrides.get(p.name))
                role = classify_table(df, mapping)
                rep.role, rep.rows, rep.mapping = role, len(df), mapping
                if role != "unrecognised":
                    tables.setdefault(role, []).append((rep, df, mapping))
                else:
                    rep.notes.append(f"columns not recognised: {list(df.columns)[:12]}")
            elif ext in TEXTUAL:
                rep.role = "text_document"
                text_files.append((rep, p))
            else:
                rep.notes.append(f"unsupported extension {ext}")
        except IngestError as e:
            rep.notes.append(str(e))
            rejected.append({"file": rel, "reason": "unreadable", "detail": str(e)})
        except Exception as e:  # pragma: no cover - defensive
            rep.notes.append(f"read error: {type(e).__name__}: {e}")
            rejected.append({"file": rel, "reason": "unreadable", "detail": str(e)})

    if "prices_long" not in tables and "prices_wide" not in tables:
        raise IngestError("no price table recognised; provide a schema_map.json in data/instructions/ mapping code/date/close columns")

    # ---------------- prices ----------------
    frames = []
    for rep, df, m in tables.get("prices_long", []):
        f = pd.DataFrame({"code": df[m["code"]].astype(str).str.strip(), "date_raw": df[m["date"]]})
        for k in ("open", "high", "low", "close", "volume"):
            f[k] = pd.to_numeric(df[m[k]], errors="coerce") if k in m else None
        f["is_index"] = df[m["is_index"]].astype(str).str.lower().isin(["1", "true", "yes"]) if "is_index" in m else False
        f["file"], f["row"] = rep.rel, range(2, len(df) + 2)
        frames.append(f)
    for rep, df, m in tables.get("prices_wide", []):
        value_cols = [c for c in df.columns if c != m["date"]]
        long = df.melt(id_vars=[m["date"]], value_vars=value_cols, var_name="code", value_name="close")
        f = pd.DataFrame({"code": long["code"].astype(str).str.strip(), "date_raw": long[m["date"]], "close": pd.to_numeric(long["close"], errors="coerce")})
        for k in ("open", "high", "low", "volume"):
            f[k] = None
        f["is_index"], f["file"], f["row"] = False, rep.rel, range(2, len(f) + 2)
        frames.append(f)
        rep.notes.append("wide price table melted to long format")
    px = pd.concat(frames, ignore_index=True)
    px["date"] = parse_dates(px["date_raw"])

    def reject(mask: pd.Series, reason: str) -> None:
        nonlocal px
        bad = px[mask]
        for _, r in bad.head(200).iterrows():
            rejected.append({"file": r["file"], "row": int(r["row"]), "reason": reason, "code": r["code"], "date": str(r["date_raw"])})
        if len(bad) > 200:
            rejected.append({"reason": reason, "additional_rows_not_listed": int(len(bad) - 200)})
        counts[reason] = counts.get(reason, 0) + int(len(bad))
        px = px[~mask]

    counts: dict[str, int] = {}
    reject(px["date"].isna(), "unparseable_date")
    reject(px["close"].isna(), "missing_close")
    reject(px["close"] <= 0, "non_positive_price")
    reject(px.duplicated(subset=["code", "date"], keep="first"), "duplicate_company_session")

    declared_cutoff = instr.get("cutoff") or instr.get("cutoff_date") or instr.get("as_of")
    if declared_cutoff:
        cutoff_ts = pd.Timestamp(declared_cutoff)
    else:
        cutoff_ts = px["date"].max()
    reject(px["date"] > cutoff_ts + pd.Timedelta(hours=23, minutes=59, seconds=59), "after_cutoff")
    cutoff = _iso_date(cutoff_ts)

    # ---------------- benchmark ----------------
    bench_decl = instr.get("benchmark") or instr.get("index")
    bench_code = None
    if isinstance(bench_decl, dict):
        bench_code = bench_decl.get("code")
    elif isinstance(bench_decl, str):
        bench_code = bench_decl
    index_codes = set(px.loc[px["is_index"].astype(bool), "code"].unique())
    if bench_code and bench_code not in set(px["code"]):
        raise IngestError(f"declared benchmark '{bench_code}' has no price rows")
    if not bench_code and len(index_codes) == 1:
        bench_code = next(iter(index_codes))
    benchmark = {
        "code": bench_code or "PROXY-EQW",
        "official": bool(bench_code) and namespace == "official",
        "declared_by": (instr.get("_sources") or ["is_index column"]) if bench_code else None,
        "label": (bench_decl.get("label") if isinstance(bench_decl, dict) else None)
        or ("Organiser-declared benchmark" if bench_code else "Internal equal-weight proxy of all companies (NOT an official index)"),
        "is_proxy": not bool(bench_code),
    }
    index_codes |= {bench_code} if bench_code else set()

    # ---------------- sectors ----------------
    sectors: dict[str, str | None] = {}
    for _rep, df, m in tables.get("companies", []):
        for code, sec in zip(df[m["code"]].astype(str).str.strip(), df[m["sector"]], strict=False):
            sectors[code] = (str(sec).strip() if isinstance(sec, str) and sec.strip() else None)
    equity_codes = sorted(set(px["code"]) - index_codes)
    missing_sector = [c for c in equity_codes if not sectors.get(c)]

    # ---------------- dataset identity ----------------
    hash_basis = "\n".join(f"{r.rel}:{r.sha256}" for r in sorted(reports, key=lambda r: r.rel))
    if declared_cutoff:
        hash_basis += f"\ncutoff:{cutoff}"
    ds_hash = sha256_text(hash_basis)
    ds_id = f"{namespace[:3]}-{ds_hash[:12]}"
    existing = db.get(Dataset, ds_id)
    if existing and not force:
        return IngestResult(ds_id, False, existing.manifest)
    if existing and force:
        db.delete(existing)
        db.flush()

    ds = Dataset(id=ds_id, name=name or instr.get("name") or data_dir.name, namespace=namespace, hash=ds_hash, cutoff=cutoff,
                 manifest={}, status="importing")
    db.add(ds)
    db.flush()

    # ---------------- companies & prices ----------------
    sessions = sorted(px.loc[px["code"].isin(equity_codes), "date"].unique())
    session_index = {pd.Timestamp(d): i for i, d in enumerate(sessions)}
    code_to_id: dict[str, int] = {}
    for code in equity_codes + sorted(index_codes):
        c = Company(dataset_id=ds_id, code=code, kind="index" if code in index_codes else "equity", sector=sectors.get(code), meta={})
        db.add(c)
        db.flush()
        code_to_id[code] = c.id
    px = px.sort_values(["code", "date"])
    coverage: dict[str, dict] = {}
    price_rows = []
    off_calendar = 0
    for r in px.itertuples(index=False):
        ts = pd.Timestamp(r.date)
        if ts not in session_index:
            off_calendar += 1
            continue
        d = _iso_date(ts)
        price_rows.append({
            "company_id": code_to_id[r.code], "session": d, "session_index": session_index[ts], "available_at": f"{d}T23:59:59",
            "open": None if pd.isna(r.open) else float(r.open), "high": None if pd.isna(r.high) else float(r.high),
            "low": None if pd.isna(r.low) else float(r.low), "close": float(r.close),
            "volume": None if pd.isna(r.volume) else float(r.volume), "source_row": int(r.row),
        })
        cov = coverage.setdefault(r.code, {"first": d, "last": d, "sessions": 0})
        cov["last"], cov["sessions"] = d, cov["sessions"] + 1
    if off_calendar:
        counts["index_session_not_in_equity_calendar"] = off_calendar
    db.bulk_insert_mappings(Price, price_rows)

    # ---------------- documents ----------------
    known_codes = set(equity_codes)
    code_re = re.compile(r"(?<![A-Za-z0-9-])(" + "|".join(re.escape(c) for c in sorted(known_codes, key=len, reverse=True)) + r")(?![A-Za-z0-9-])") if known_codes else None
    cutoff_end = f"{cutoff}T23:59:59"
    undated_policy = str(instr.get("undated_policy", "exclude")).lower()
    doc_stats = {"accepted": 0, "after_cutoff": 0, "undated": 0, "empty": 0, "unknown_company": 0, "by_source_type": {}}
    seen_doc_ids: set[str] = set()

    def add_document(orig_id: str, code: str | None, source_type: str, source_name: str, title: str, text: str,
                     published: str | None, event_date: str | None, origin: str, extra: dict) -> None:
        if not text or not str(text).strip():
            doc_stats["empty"] += 1
            rejected.append({"file": origin, "id": orig_id, "reason": "empty_text"})
            return
        if published and published > cutoff_end:
            doc_stats["after_cutoff"] += 1
            rejected.append({"file": origin, "id": orig_id, "reason": "available_after_cutoff", "available_at": published})
            return
        if code and code not in known_codes:
            doc_stats["unknown_company"] += 1
            extra = {**extra, "unknown_company_code": code}
            code = None
        doc_id = re.sub(r"[^A-Za-z0-9_.:-]", "_", f"{ds_id}:{orig_id}")[:78]
        if doc_id in seen_doc_ids:
            doc_id = f"{doc_id[:70]}:{len(seen_doc_ids)}"
        seen_doc_ids.add(doc_id)
        st = sanitize(str(text))
        meta = {**extra, "hidden_segments": st.hidden_segments, "had_html": st.had_html, "zero_width_count": st.zero_width_count,
                "control_char_count": st.control_char_count, "normalization_changed": st.normalization_changed, "undated": published is None}
        if published is None:
            doc_stats["undated"] += 1
            meta["undated_policy"] = undated_policy
        doc = Document(id=doc_id, dataset_id=ds_id, company_id=code_to_id.get(code) if code else None, source_type=source_type,
                       source_name=source_name, title=title[:390], event_date=event_date, available_at=published, hash=sha256_text(str(text)),
                       raw_text=str(text), clean_text=st.clean, meta=meta, origin_file=origin, firewall_status="pending")
        db.add(doc)
        for i, (a, b) in enumerate(segment_passages(st.clean)):
            ptxt = st.clean[a:b]
            db.add(Passage(id=f"{doc_id}#p{i + 1:03d}", document_id=doc_id, ordinal=i + 1, locator=f"paragraph {i + 1}",
                           char_start=a, char_end=b, text=ptxt, hash=sha256_text(ptxt)))
        doc_stats["accepted"] += 1
        doc_stats["by_source_type"][source_type] = doc_stats["by_source_type"].get(source_type, 0) + 1

    def ts_or_none(v) -> str | None:
        if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == "":
            return None
        t = pd.to_datetime(str(v), errors="coerce")
        return None if pd.isna(t) else _iso_ts(t)

    for kind in ("documents", "social"):
        for rep, df, m in tables.get(kind, []):
            accepted_before = doc_stats["accepted"]
            for i, row in enumerate(df.to_dict("records")):
                text = row.get(m["text"])
                if text is None or (isinstance(text, float) and pd.isna(text)):
                    text = ""
                code = str(row.get(m["code"])).strip() if "code" in m and row.get(m["code"]) not in (None, "") and not (isinstance(row.get(m["code"]), float) and pd.isna(row.get(m["code"]))) else None
                if code is None and code_re is not None:
                    found = set(code_re.findall(str(text)))
                    code = next(iter(found)) if len(found) == 1 else None
                published = ts_or_none(row.get(m["published"])) if "published" in m else None
                event_date = ts_or_none(row.get(m["event_date"])) if "event_date" in m else None
                st_raw = str(row.get(m["source_type"])) if "source_type" in m and row.get(m["source_type"]) else ("social" if kind == "social" else "document")
                orig = str(row.get(m["doc_id"])) if "doc_id" in m and row.get(m["doc_id"]) not in (None, "") else f"{Path(rep.rel).stem}-{i + 1}"
                extra = {"source_row": i + 1}
                for k in ("account", "account_age"):
                    if k in m:
                        extra[k] = row.get(m[k])
                for k, v in row.items():
                    if k not in m.values() and isinstance(v, (str, int, float, bool)) and not (isinstance(v, float) and pd.isna(v)):
                        extra.setdefault("fields", {})[str(k)[:40]] = v if not isinstance(v, str) else v[:200]
                add_document(orig, code, "social" if kind == "social" else _norm(st_raw)[:38] or "document",
                             str(row.get(m["source_name"])) if "source_name" in m and row.get(m["source_name"]) else f"dataset file {rep.rel}",
                             str(row.get(m["title"])) if "title" in m and row.get(m["title"]) else "", text, published,
                             event_date[:10] if event_date else None, rep.rel, extra)
            rep.accepted = doc_stats["accepted"] - accepted_before

    for rep, p in text_files:
        sidecar = p.with_name(p.name + ".meta.json")
        meta = {}
        if sidecar.exists():
            try:
                meta = json.loads(sidecar.read_text(encoding="utf-8"))
            except Exception:
                rep.notes.append("sidecar metadata unreadable")
        try:
            text = read_text_file(p)
        except Exception as e:
            rejected.append({"file": rep.rel, "reason": "unreadable", "detail": str(e)})
            continue
        code = meta.get("company_code")
        if not code and code_re is not None:
            found = set(code_re.findall(p.name)) or set(code_re.findall(text[:4000]))
            code = next(iter(found)) if len(found) == 1 else None
        published = ts_or_none(meta.get("published_at") or meta.get("available_at"))
        before = doc_stats["accepted"]
        add_document(p.stem, code, _norm(meta.get("source_type", p.parent.name if p.parent != data_dir else "document"))[:38],
                     meta.get("source_name", f"dataset file {rep.rel}"), meta.get("title", p.stem), text, published,
                     meta.get("event_date"), rep.rel, {"pdf": p.suffix.lower() == ".pdf"})
        rep.accepted = doc_stats["accepted"] - before
        rep.rows = 1

    for rep, _df, _m in tables.get("prices_long", []) + tables.get("prices_wide", []):
        rep.accepted = int((px["file"] == rep.rel).sum())
    for rep, df, _m in tables.get("companies", []):
        rep.accepted = len(df)

    manifest = {
        "dataset_id": ds_id,
        "namespace": namespace,
        "name": ds.name,
        "ingest_version": INGEST_VERSION,
        "dataset_hash": ds_hash,
        "cutoff": cutoff,
        "cutoff_source": "declared" if declared_cutoff else "max price session",
        "instruction_sources": instr.get("_sources", []),
        "price_definition": instr.get("price_definition", "close price as provided (price return unless organiser states total return)"),
        "benchmark": benchmark,
        "files": [r.__dict__ for r in reports],
        "excluded_evaluator_only_files": excluded,
        "companies": {"equities": len(equity_codes), "indices": sorted(index_codes), "missing_sector": missing_sector},
        "sessions": {"count": len(sessions), "first": _iso_date(pd.Timestamp(sessions[0])) if sessions else None,
                     "last": _iso_date(pd.Timestamp(sessions[-1])) if sessions else None},
        "coverage": coverage,
        "price_rows_accepted": len(price_rows),
        "rejected_counts": counts,
        "documents": doc_stats,
        "undated_policy": undated_policy,
        "rejected_records_sample": rejected[:400],
        "warnings": ([f"{len(missing_sector)} companies have no sector metadata; assigned to UNKNOWN bucket for risk limits"] if missing_sector else [])
        + (["No organiser benchmark found; using internal equal-weight proxy (labelled, not official)"] if benchmark["is_proxy"] else [])
        + (["SYNTHETIC FIXTURE — not official market data"] if namespace == "synthetic" else []),
    }
    ds.manifest = manifest
    ds.status = "ready"
    db.flush()
    return IngestResult(ds_id, True, manifest)


def delete_dataset(db: Session, ds_id: str) -> None:
    db.execute(delete(Dataset).where(Dataset.id == ds_id))


def get_dataset(db: Session, ds_id: str) -> Dataset | None:
    return db.scalars(select(Dataset).where(Dataset.id == ds_id)).first()
