from __future__ import annotations

import shutil
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import API_ROOT, REPO_ROOT, get_settings
from app.db import get_db
from app.models import AuditEvent, Dataset
from app.security import AdminDep
from app.serializers import dataset_summary
from services.ingest import TABULAR, TEXTUAL, IngestError, ingest_directory

router = APIRouter(prefix="/datasets", tags=["datasets"])


class ImportRequest(BaseModel):
    source: str = Field(pattern="^(official|fixture)$", description="official = OFFICIAL_DATA_DIR, fixture = synthetic test fixture")
    force: bool = False


def _post_import(db: Session, ds_id: str) -> None:
    """Hook for later phases (evidence + firewall processing)."""
    try:
        from services.pipeline import process_dataset
    except ImportError:
        return
    process_dataset(db, ds_id)


def run_import(db: Session, source: str, force: bool = False, actor: str = "local") -> dict:
    s = get_settings()
    if source == "official":
        data_dir, ns = Path(s.official_data_dir), "official"
        if not data_dir.is_absolute():
            data_dir = REPO_ROOT / data_dir
    else:
        data_dir, ns = Path(s.fixture_dir), "synthetic"
    instructions = REPO_ROOT / "data" / "instructions"
    try:
        res = ingest_directory(db, data_dir, ns, instructions_dir=instructions if ns == "official" else None, force=force)
        if res.created:
            _post_import(db, res.dataset_id)
        db.add(AuditEvent(actor=actor, action="dataset_import", target=res.dataset_id, details={"source": source, "created": res.created}))
        db.commit()
    except IngestError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail={"code": "ingest_error", "message": str(e)}) from e
    ds = db.get(Dataset, res.dataset_id)
    return {"dataset": dataset_summary(db, ds), "created": res.created}


@router.post("/import")
def import_dataset(req: ImportRequest, db: Session = Depends(get_db), actor: str = AdminDep) -> dict:
    return run_import(db, req.source, req.force, actor)


ALLOWED_UPLOAD = TABULAR | TEXTUAL | {".json"}


def safe_extract(zf: zipfile.ZipFile, dest: Path, max_total: int) -> int:
    total = 0
    for info in zf.infolist():
        name = info.filename
        p = PurePosixPath(name)
        if info.is_dir():
            continue
        if p.is_absolute() or ".." in p.parts or name.startswith(("/", "\\")) or ":" in name:
            raise HTTPException(status_code=400, detail={"code": "unsafe_path", "message": f"Rejected unsafe path in archive: {name!r}"})
        if p.suffix.lower() not in ALLOWED_UPLOAD:
            raise HTTPException(status_code=400, detail={"code": "unsupported_file", "message": f"Unsupported file type in archive: {name!r}"})
        total += info.file_size
        if total > max_total:
            raise HTTPException(status_code=413, detail={"code": "too_large", "message": "Archive exceeds the size limit when extracted."})
        target = (dest / Path(*p.parts)).resolve()
        if dest.resolve() not in target.parents:
            raise HTTPException(status_code=400, detail={"code": "unsafe_path", "message": f"Rejected path outside upload folder: {name!r}"})
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)
    return total


@router.post("/upload")
async def upload_dataset(file: UploadFile = File(...), namespace: str = Form("official"), db: Session = Depends(get_db), actor: str = AdminDep) -> dict:
    s = get_settings()
    if namespace not in ("official", "synthetic"):
        raise HTTPException(status_code=422, detail={"code": "bad_namespace", "message": "namespace must be official or synthetic"})
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=415, detail={"code": "unsupported_media", "message": "Upload a .zip archive of the dataset."})
    data = await file.read(s.max_upload_bytes + 1)
    if len(data) > s.max_upload_bytes:
        raise HTTPException(status_code=413, detail={"code": "too_large", "message": "Upload exceeds the size limit."})
    if not data.startswith(b"PK"):
        raise HTTPException(status_code=415, detail={"code": "unsupported_media", "message": "File is not a valid zip archive."})
    dest = API_ROOT / "var" / "uploads" / uuid.uuid4().hex
    dest.mkdir(parents=True)
    import io

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            safe_extract(zf, dest, s.max_upload_bytes * 4)
        res = ingest_directory(db, dest, namespace, force=False)
        if res.created:
            _post_import(db, res.dataset_id)
        db.add(AuditEvent(actor=actor, action="dataset_upload", target=res.dataset_id, details={"namespace": namespace}))
        db.commit()
    except zipfile.BadZipFile as e:
        raise HTTPException(status_code=415, detail={"code": "bad_zip", "message": "Corrupt zip archive."}) from e
    except IngestError as e:
        db.rollback()
        raise HTTPException(status_code=422, detail={"code": "ingest_error", "message": str(e)}) from e
    return {"dataset": dataset_summary(db, db.get(Dataset, res.dataset_id)), "created": res.created}


@router.get("")
def list_datasets(db: Session = Depends(get_db)) -> dict:
    items = db.scalars(select(Dataset).order_by(Dataset.created_at.desc())).all()
    return {"items": [dataset_summary(db, d) for d in items]}


@router.get("/{dataset_id}/manifest")
def manifest(dataset_id: str, db: Session = Depends(get_db)) -> dict:
    d = db.get(Dataset, dataset_id)
    if not d:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})
    return {"dataset": dataset_summary(db, d), "manifest": d.manifest}
