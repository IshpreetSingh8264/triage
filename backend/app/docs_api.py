import asyncio
import json
import os
import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlmodel import Session, select

from .config import UPLOAD_DIR
from .db import get_session
from .models import Doc, new_id

router = APIRouter()

EDGE_RE = re.compile(
    r"([a-zA-Z][\w-]*)\s*(?:->|=>|→|-->|[-–—]>|depends on)\s*([a-zA-Z][\w-]*)"
)


def extract_text(filename: str, content: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        import fitz

        try:
            document = fitz.open(stream=content, filetype="pdf")
        except Exception as exc:
            raise HTTPException(400, f"could not read PDF: {exc}") from exc
        try:
            if document.needs_pass:
                raise HTTPException(400, "PDF is encrypted; remove the password and retry")
            return "\n".join(page.get_text() for page in document)
        finally:
            document.close()
    if lower.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff")):
        try:
            import io

            import pytesseract
            from PIL import Image

            image = Image.open(io.BytesIO(content)).convert("RGB")
            # upscale small images: OCR needs height to read the labels
            if image.height < 1400:
                scale = 1400 / image.height
                image = image.resize((int(image.width * scale), 1400))
            return pytesseract.image_to_string(image)
        except Exception:
            return ""
    return content.decode("utf-8", "replace")


def extract_topology(text: str) -> dict:
    edges = []
    nodes = set()
    for line in (text or "").splitlines():
        for match in EDGE_RE.finditer(line):
            source, target = match.group(1).lower(), match.group(2).lower()
            if source == target:
                continue
            edges.append([source, target])
            nodes.update([source, target])
    return {"nodes": sorted(nodes), "edges": edges}


@router.post("/api/docs")
async def upload_doc(
    file: UploadFile = File(...),
    kind: str = Form("runbook"),
    db: Session = Depends(get_session),
):
    content = await file.read()
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    safe_name = os.path.basename(file.filename or "upload.bin")
    path = os.path.join(UPLOAD_DIR, f"{new_id('file')}_{safe_name}")
    await asyncio.to_thread(_write_file, path, content)

    text = await asyncio.to_thread(extract_text, safe_name, content)
    topology = extract_topology(text)

    doc = Doc(
        id=new_id("doc"),
        name=safe_name,
        kind=kind,
        path=path,
        text=text,
        topology_json=json.dumps(topology),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    return {
        **doc.model_dump(mode="json"),
        "text_chars": len(text),
        "topology": topology,
        "note": (
            "no text could be extracted from this image. Install OCR (tesseract) or paste the diagram text instead."
            if not text and safe_name.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"))
            else None
        ),
    }


def _write_file(path: str, content: bytes) -> None:
    with open(path, "wb") as fh:
        fh.write(content)


@router.post("/api/docs/text")
async def create_text_doc(payload: dict, db: Session = Depends(get_session)):
    name = (payload.get("name") or "pasted-notes.txt").strip()
    text = payload.get("text") or ""
    kind = payload.get("kind") or "runbook"
    if not text.strip():
        raise HTTPException(400, "text is required")
    doc = Doc(
        id=new_id("doc"),
        name=name,
        kind=kind,
        path="",
        text=text,
        topology_json=json.dumps(extract_topology(text)),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {**doc.model_dump(mode="json"), "topology": extract_topology(text)}


@router.get("/api/docs")
async def list_docs(db: Session = Depends(get_session)):
    rows = db.exec(select(Doc).order_by(Doc.created_at.desc())).all()
    return [row.model_dump(mode="json") for row in rows]


@router.get("/api/docs/{doc_id}")
async def get_doc(doc_id: str, db: Session = Depends(get_session)):
    doc = db.get(Doc, doc_id)
    if not doc:
        raise HTTPException(404, "doc not found")
    return doc.model_dump(mode="json")


@router.post("/api/docs/{doc_id}/topology")
async def confirm_topology(
    doc_id: str, payload: dict, db: Session = Depends(get_session)
):
    doc = db.get(Doc, doc_id)
    if not doc:
        raise HTTPException(404, "doc not found")
    doc.topology_json = json.dumps(payload)
    db.add(doc)
    db.commit()
    return {"id": doc.id, "topology": payload}


@router.delete("/api/docs/{doc_id}")
async def delete_doc(doc_id: str, db: Session = Depends(get_session)):
    doc = db.get(Doc, doc_id)
    if not doc:
        raise HTTPException(404, "doc not found")
    try:
        if doc.path:
            os.remove(doc.path)
    except OSError:
        pass
    db.delete(doc)
    db.commit()
    return {"deleted": doc_id}


@router.post("/api/demo/seed")
async def seed_demo_docs(db: Session = Depends(get_session)):
    from .demo_docs import build_demo_docs

    existing = {row.name for row in db.exec(select(Doc)).all()}
    created = []
    items = await asyncio.to_thread(build_demo_docs)
    for item in items:
        if item["name"] in existing:
            continue
        doc = Doc(
            id=new_id("doc"),
            name=item["name"],
            kind=item["kind"],
            path=item["path"],
            text=item["text"],
            topology_json=json.dumps(extract_topology(item["text"])),
        )
        db.add(doc)
        created.append({"id": doc.id, "name": doc.name, "kind": doc.kind})
    db.commit()
    return {"created": created, "skipped": sorted(existing)}
