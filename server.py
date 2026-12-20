"""Andaaz Se web server: the website + a small JSON API around the pipeline.

Run:  python server.py          (then open http://localhost:8000)
"""
from __future__ import annotations

import hashlib
import hmac
import os
import json
import re
import threading
import time
import traceback
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

import agent
import aws_extras
import pipeline
import recipe_pdf

ROOT = Path(__file__).parent
UPLOADS = ROOT / "uploads"
WEB = ROOT / "web"
UPLOADS.mkdir(exist_ok=True)
pipeline.WORK.mkdir(exist_ok=True)

app = FastAPI(title="Andaaz Se")

# Uploads cost money (Transcribe + model calls), so a public deployment can require a passcode.
UPLOAD_PASSCODE = os.getenv("UPLOAD_PASSCODE", "")
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "300"))


def _check_passcode(request: Request) -> None:
    if UPLOAD_PASSCODE and not hmac.compare_digest(request.headers.get("x-passcode", ""), UPLOAD_PASSCODE):
        raise HTTPException(401, "Decoding a new video needs the demo passcode.")

# --------------------------------------------------------------------------- job tracking
JOBS: dict[str, dict] = {}
STAGES = [("🎙", 1), ("☁", 1), ("📝", 1), ("🎞", 2), ("👀", 2), ("🧠", 3), ("🔍", 4), ("🌐", 4), ("📄", 4)]
LOCK = threading.Lock()


def _safe_id(vid: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{12}", vid):
        raise HTTPException(404, "Unknown recipe")
    return vid


def _source(vid: str) -> Path:
    src = pipeline.WORK / _safe_id(vid) / "source.txt"
    if not src.exists():
        raise HTTPException(404, "Unknown video")
    p = _resolve_source(src.read_text(encoding="utf-8"))
    if not p.exists():
        raise HTTPException(404, "Video file missing")
    return p


def _resolve_source(text: str) -> Path:
    """source.txt holds the absolute path where the video was saved. If the project moved
    (e.g. from a Windows laptop to a Linux server), fall back to the same file name in uploads/."""
    from pathlib import PureWindowsPath
    p = Path(text.strip())
    if p.exists():
        return p
    return UPLOADS / PureWindowsPath(text.strip()).name


def _run_job(vid: str, video: Path):
    job = JOBS[vid]

    def cb(msg: str):
        with LOCK:
            clean = re.sub(r"^[^\w(]+", "", msg.strip())  # drop the emoji markers used for stage mapping
            job["log"].append({"t": round(time.time() - job["started"], 1), "msg": clean})
            for prefix, stage in STAGES:
                if msg.startswith(prefix):
                    job["stage"] = max(job["stage"], stage)

    try:
        out, recipe = agent.run(video, cb=cb)
        for msg, fn in (("🔍 Amazon Rekognition is double-checking each step photo…", lambda: aws_extras.step_labels(out, recipe)),
                        ("🌐 Amazon Translate is writing the Hindi recipe card…", lambda: aws_extras.translated(out, recipe, "hi"))):
            cb(msg)
            try:
                fn()
            except aws_extras.AwsPermissionError as e:
                cb(f"   skipped: {e}")
        cb("📄 Designing your recipe card PDF…")
        recipe_pdf.build_pdf(out, recipe)
        job.update(stage=5, done=True)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        job.update(error=str(e)[:400], done=True)


# --------------------------------------------------------------------------- API
_AWS_STATUS: dict = {}


def _probe() -> dict:
    """Which AWS services this deployment can actually call right now (cached 60 s)."""
    if _AWS_STATUS.get("at", 0) > time.time() - 60:
        return _AWS_STATUS["v"]
    checks = {
        "s3": lambda: pipeline.s3.list_objects_v2(Bucket=pipeline.bucket_name(), MaxKeys=1),
        "transcribe": lambda: pipeline.transcribe.list_transcription_jobs(MaxResults=1),
        "translate": lambda: aws_extras.translate.list_languages(MaxResults=1),
        "polly": lambda: aws_extras.polly.describe_voices(LanguageCode="hi-IN"),
        "rekognition": lambda: aws_extras.rekognition.list_collections(MaxResults=1),
        "bedrock": lambda: pipeline.bedrock.converse(modelId="us.amazon.nova-micro-v1:0",
                                                      messages=[{"role": "user", "content": [{"text": "ok"}]}],
                                                      inferenceConfig={"maxTokens": 1}),
    }
    v = {}
    for k, fn in checks.items():
        try:
            fn(); v[k] = True
        except Exception:  # noqa: BLE001
            v[k] = False
    _AWS_STATUS.update(at=time.time(), v=v)
    return v


@app.get("/api/meta")
def meta():
    return {"provider": pipeline.PROVIDER, "aws": _probe(), "upload_locked": bool(UPLOAD_PASSCODE),
            "services": ["Amazon S3", "Amazon Transcribe", "Strands Agents", "Amazon Translate", "Amazon Polly",
                         "Amazon Rekognition", "Amazon Bedrock" if pipeline.PROVIDER == "bedrock" else "Gemini (via Strands)"]}


def _aws(fn):
    try:
        return fn()
    except aws_extras.AwsPermissionError as e:
        raise HTTPException(503, str(e)) from e


def _load(vid: str, lang: str = "en") -> tuple[Path, dict]:
    out = pipeline.WORK / _safe_id(vid)
    rp = out / "recipe.json"
    if not rp.exists():
        raise HTTPException(404, "Not ready")
    r = json.loads(rp.read_text(encoding="utf-8"))
    if lang == "hi":
        r = _aws(lambda: aws_extras.translated(out, r, "hi"))
    return out, r


@app.get("/api/recipes")
def recipes():
    items = []
    for rp in pipeline.WORK.glob("*/recipe.json"):
        d = rp.parent
        try:
            r = json.loads(rp.read_text(encoding="utf-8"))
            src = _resolve_source((d / "source.txt").read_text(encoding="utf-8"))
            if not src.exists():
                continue
            thumb_t = r["steps"][min(1, len(r["steps"]) - 1)]["t_start"] if r.get("steps") else 0
            items.append({
                "id": d.name, "title": r["title"], "title_hi": r.get("title_hi"),
                "category": r.get("category"), "difficulty": r.get("difficulty"),
                "minutes": r.get("total_minutes"), "serves": r.get("serves"),
                "ingredients": len(r["ingredients"]), "steps": len(r["steps"]),
                "decoded": len(r.get("vague_moments", [])),
                "thumb": f"/api/frame/{d.name}/{thumb_t:g}", "mtime": rp.stat().st_mtime,
            })
        except Exception:  # noqa: BLE001  (skip half-written folders)
            continue
    return sorted(items, key=lambda x: -x["mtime"])


@app.post("/api/upload")
async def upload(request: Request, file: UploadFile = File(...)):
    _check_passcode(request)
    name = Path(file.filename or "video.mp4").name
    if not re.search(r"\.(mp4|mov|m4v|webm|mkv)$", name, re.I):
        raise HTTPException(400, "Please upload a video file (mp4, mov, webm, mkv)")
    tmp = UPLOADS / f".incoming_{int(time.time() * 1000)}"
    h = hashlib.sha1()
    with open(tmp, "wb") as f:
        while chunk := await file.read(1 << 20):
            f.write(chunk)
            if f.tell() > MAX_UPLOAD_MB << 20:
                f.close(); tmp.unlink(missing_ok=True)
                raise HTTPException(413, f"Please keep videos under {MAX_UPLOAD_MB} MB")
            if f.tell() <= 8 << 20:
                h.update(chunk)
    dest = UPLOADS / f"{h.hexdigest()[:8]}_{name}"
    if dest.exists():
        tmp.unlink()
    else:
        tmp.rename(dest)
    vid = pipeline.video_id(dest)
    out = pipeline.WORK / vid
    out.mkdir(parents=True, exist_ok=True)
    (out / "source.txt").write_text(str(dest.resolve()), encoding="utf-8")
    return {"id": vid, "ready": (out / "recipe.json").exists(),
            "duration": round(pipeline.duration_sec(dest), 1)}


@app.post("/api/process/{vid}")
def process(vid: str, request: Request):
    video = _source(vid)
    if (pipeline.WORK / vid / "recipe.json").exists():
        return {"id": vid, "done": True, "stage": 5}
    _check_passcode(request)
    with LOCK:
        job = JOBS.get(vid)
        if not job or (job["done"] and job.get("error")):
            JOBS[vid] = job = {"stage": 1, "log": [], "done": False, "error": None, "started": time.time()}
            threading.Thread(target=_run_job, args=(vid, video), daemon=True).start()
    return {"id": vid, "stage": job["stage"]}


@app.get("/api/status/{vid}")
def status(vid: str):
    _safe_id(vid)
    if (pipeline.WORK / vid / "recipe.json").exists() and vid not in JOBS:
        return {"stage": 5, "done": True, "error": None, "log": []}
    job = JOBS.get(vid)
    if not job:
        raise HTTPException(404, "No job")
    return {k: job[k] for k in ("stage", "done", "error", "log")}


@app.get("/api/recipe/{vid}")
def recipe(vid: str, lang: str = "en"):
    _, r = _load(vid, lang)
    r["id"] = vid
    r["video"] = f"/api/video/{vid}"
    r["duration"] = round(pipeline.duration_sec(_source(vid)), 1)
    return JSONResponse(r)


@app.get("/api/video/{vid}")
def video(vid: str):
    return FileResponse(_source(vid), media_type="video/mp4")


@app.get("/api/frame/{vid}/{t}")
def frame(vid: str, t: float):
    f = pipeline.frame_at(pipeline.WORK / _safe_id(vid), t)
    if not f:
        raise HTTPException(404)
    return FileResponse(f, media_type="image/jpeg", headers={"Cache-Control": "max-age=86400"})


def _pdf_path(vid: str, serves: int | None, lang: str) -> tuple[Path, str]:
    out, r = _load(vid, lang)
    rp = out / "recipe.json"
    serves = max(1, min(int(serves or r.get("serves") or 2), 50))
    tag = "_hi" if lang == "hi" else ""
    p = out / f"recipe{tag}_{serves}.pdf"
    if not p.exists() or p.stat().st_mtime < rp.stat().st_mtime:
        p = recipe_pdf.build_pdf(out, r, serves)
    en_title = json.loads(rp.read_text(encoding="utf-8"))["title"]
    fname = re.sub(r"[^\w\- ]", "", en_title).strip().replace(" ", "_") + f"{tag}_serves{serves}.pdf"
    return p, fname


@app.get("/api/pdf/{vid}")
def pdf(vid: str, serves: int | None = None, download: bool = False, lang: str = "en"):
    p, fname = _pdf_path(vid, serves, lang)
    disp = "attachment" if download else "inline"
    return FileResponse(p, media_type="application/pdf", headers={"Content-Disposition": f'{disp}; filename="{fname}"'})


@app.post("/api/share/{vid}")
def share(vid: str, serves: int | None = None, lang: str = "en"):
    p, fname = _pdf_path(vid, serves, lang)
    url = aws_extras.share_link(vid, p, fname)
    return {"url": url, "expires_days": aws_extras.SHARE_DAYS}


@app.get("/api/speak/{vid}/{n}")
def speak(vid: str, n: int, lang: str = "hi"):
    out, r = _load(vid, lang)
    step = next((s for s in r["steps"] if s["n"] == n), None)
    if not step:
        raise HTTPException(404, "No such step")
    text = (f"चरण {n}. " if lang == "hi" else f"Step {n}. ") + step["instruction"]
    if step.get("done_when"):
        text += (" तब तक, जब तक " if lang == "hi" else " Done when: ") + step["done_when"]
    f = _aws(lambda: aws_extras.speak(out, text, lang))
    return FileResponse(f, media_type="audio/mpeg", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/evidence/{vid}")
def evidence(vid: str):
    """The raw signals behind a recipe: what was said (Transcribe) and what was seen (frame notes)."""
    out, r = _load(vid)
    rd = lambda n: json.loads((out / n).read_text(encoding="utf-8")) if (out / n).exists() else []
    lab = out / "labels.json"
    return {"transcript": rd("transcript.json"), "frames": rd("frames.json"), "vague": r.get("vague_moments", []),
            "labels": json.loads(lab.read_text(encoding="utf-8")) if lab.exists() else {}}


@app.get("/api/labels/{vid}")
def labels(vid: str):
    out, r = _load(vid)
    return _aws(lambda: aws_extras.step_labels(out, r))


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.middleware("http")
async def _no_stale_assets(request, call_next):
    resp = await call_next(request)
    if not request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"  # always revalidate the site's own html/js/css
    return resp


app.mount("/", StaticFiles(directory=WEB, html=True), name="web")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")), log_level="warning")
