"""Andaaz Se pipeline: cooking video -> transcript + frame descriptions.

Every stage caches its output under work/<video-id>/ so re-runs (and prompt
tweaks in the agent) never pay for Transcribe or vision calls twice.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

REGION = os.getenv("AWS_REGION", "us-east-1")
# Model provider: Amazon Bedrock by default; Gemini only if a key is configured
# (fallback for accounts where Bedrock invocation is blocked).
PROVIDER = os.getenv("MODEL_PROVIDER") or ("gemini" if os.getenv("GEMINI_API_KEY") else "bedrock")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_FALLBACKS = [GEMINI_MODEL] + [m for m in ("gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite")
                                     if m != GEMINI_MODEL]
# Frames use the lite model first: it has a much higher free-tier rate limit.
GEMINI_FRAME_MODELS = ["gemini-3.5-flash-lite", "gemini-flash-lite-latest", "gemini-3.1-flash-lite"]
FRAME_MODEL = os.getenv("FRAME_MODEL", "us.amazon.nova-pro-v1:0")
FRAME_EVERY_SEC = float(os.getenv("FRAME_EVERY_SEC", "2"))
FRAMES_PER_CALL = 12
WORK = Path(__file__).parent / "work"

_cfg = Config(region_name=REGION, retries={"max_attempts": 6, "mode": "adaptive"})
s3 = boto3.client("s3", config=_cfg)
transcribe = boto3.client("transcribe", config=_cfg)
bedrock = boto3.client("bedrock-runtime", config=_cfg)


_gemini = None


def vision(parts: list, max_tokens: int, models: list[str] | None = None) -> str:
    """Ask the vision model. parts = list of str (text) or Path (jpeg frame)."""
    if PROVIDER == "gemini":
        global _gemini
        from google import genai
        from google.genai import types
        _gemini = _gemini or genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                                          http_options=types.HttpOptions(timeout=90_000))
        contents = [types.Part.from_bytes(data=p.read_bytes(), mime_type="image/jpeg")
                    if isinstance(p, Path) else p for p in parts]
        last = None
        models = models or GEMINI_FALLBACKS
        for attempt in range(8):  # retry + rotate models on 429/503 overloads
            model = models[attempt % len(models)]
            try:
                r = _gemini.models.generate_content(
                    model=model, contents=contents,
                    config=types.GenerateContentConfig(max_output_tokens=max_tokens, temperature=0.2))
                return r.text or ""
            except Exception as e:  # noqa: BLE001
                last = e
                print(f"  gemini {model}: {str(e)[:120]}", flush=True)
                if not any(c in str(e) for c in ("503", "429", "404", "UNAVAILABLE", "RESOURCE_EXHAUSTED",
                                                 "500", "imed out", "imeout", "Connect")):
                    raise
                time.sleep(2 + attempt * 2)
        raise last
    content = [{"image": {"format": "jpeg", "source": {"bytes": p.read_bytes()}}}
               if isinstance(p, Path) else {"text": p} for p in parts]
    r = bedrock.converse(modelId=FRAME_MODEL, messages=[{"role": "user", "content": content}],
                         inferenceConfig={"maxTokens": max_tokens, "temperature": 0.2})
    return r["output"]["message"]["content"][0]["text"]


def log(msg: str, cb=None):
    print(msg, flush=True)
    if cb:
        cb(msg)


# ---------------------------------------------------------------- helpers
def video_id(path: Path) -> str:
    h = hashlib.sha1()
    h.update(str(path.stat().st_size).encode())
    with open(path, "rb") as f:
        h.update(f.read(8 * 1024 * 1024))
    return h.hexdigest()[:12]


def ffmpeg(*args: str):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def duration_sec(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


def bucket_name() -> str:
    acct = boto3.client("sts", config=_cfg).get_caller_identity()["Account"]
    name = f"andaaz-se-{acct}-{REGION}"
    try:
        s3.head_bucket(Bucket=name)
    except ClientError:
        if REGION == "us-east-1":
            s3.create_bucket(Bucket=name)
        else:
            s3.create_bucket(Bucket=name, CreateBucketConfiguration={"LocationConstraint": REGION})
        s3.put_public_access_block(
            Bucket=name,
            PublicAccessBlockConfiguration={k: True for k in (
                "BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")},
        )
    return name


def parse_json(text: str):
    """Pull the first JSON object/array out of a model reply."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=0)
    return json.loads(text[start:])


def fmt(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


# ---------------------------------------------------------------- stage 1: audio -> Transcribe
def transcribe_video(video: Path, out: Path, cb=None) -> list[dict]:
    cache = out / "transcript.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    audio = out / "audio.mp3"
    log("🎙️ Extracting audio…", cb)
    ffmpeg("-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k", str(audio))

    bucket = bucket_name()
    key = f"uploads/{out.name}/audio.mp3"
    log("☁️ Uploading audio to S3…", cb)
    s3.upload_file(str(audio), bucket, key)

    job = f"andaaz-{out.name}-{int(time.time())}"
    log("📝 Amazon Transcribe is listening (Hindi + English)…", cb)
    transcribe.start_transcription_job(
        TranscriptionJobName=job,
        Media={"MediaFileUri": f"s3://{bucket}/{key}"},
        MediaFormat="mp3",
        IdentifyMultipleLanguages=True,
        LanguageOptions=["hi-IN", "en-IN"],
        OutputBucketName=bucket,
        OutputKey=f"transcripts/{out.name}.json",
    )
    while True:
        j = transcribe.get_transcription_job(TranscriptionJobName=job)["TranscriptionJob"]
        status = j["TranscriptionJobStatus"]
        if status == "COMPLETED":
            break
        if status == "FAILED":
            raise RuntimeError(j.get("FailureReason", "Transcribe failed"))
        time.sleep(4)

    obj = s3.get_object(Bucket=bucket, Key=f"transcripts/{out.name}.json")
    raw = json.loads(obj["Body"].read())
    segments = segments_from_transcribe(raw)
    cache.write_text(json.dumps(segments, ensure_ascii=False, indent=1), encoding="utf-8")
    return segments


def segments_from_transcribe(raw: dict) -> list[dict]:
    res = raw["results"]
    segs = []
    for s in res.get("audio_segments", []):
        segs.append({"start": float(s["start_time"]), "end": float(s["end_time"]),
                     "text": s["transcript"].strip()})
    if segs:
        return segs
    # Fallback: group word items into sentences.
    cur, start = [], None
    for it in res.get("items", []):
        alt = it["alternatives"][0]["content"]
        if it["type"] == "pronunciation":
            start = start if start is not None else float(it["start_time"])
            end = float(it["end_time"])
            cur.append(alt)
        else:
            cur[-1:] = [cur[-1] + alt] if cur else []
        if (it["type"] == "punctuation" and alt in ".?!।") or len(cur) > 25:
            if cur:
                segs.append({"start": start, "end": end, "text": " ".join(cur)})
            cur, start = [], None
    if cur:
        segs.append({"start": start, "end": end, "text": " ".join(cur)})
    return segs


# ---------------------------------------------------------------- stage 2: frames -> Bedrock vision
FRAME_PROMPT = """You are watching frames from a home recipe video (Indian household). The person
may be cooking, OR sitting and explaining a recipe while holding up ingredients/utensils and
showing amounts with their hands (e.g. fingers apart = 'itna sa', a cupped palm, holding a katori).
Each image is labelled with its timestamp. For EACH frame return what is shown, focusing on
anything that tells a beginner HOW MUCH or HOW: ingredient held up or added, the container/spoon
and how full it is, hand gestures that indicate size/amount (estimate them: e.g. thumb-finger gap
~2 cm, cupped palm ~2 tbsp, fistful ~30-40 g), flame level, colour/texture of food if visible.

Return ONLY a JSON array, one object per frame, in order:
[{"t": <seconds>, "action": "...", "ingredient": "... or null",
  "visual_amount": "e.g. 'about half a steel katori (~75 ml)' or 'fingers ~2 cm apart = 1-inch piece' or null",
  "gesture": "what the hands are showing, or null",
  "utensil": "...", "heat": "low/medium/high/off/unknown",
  "food_state": "colour/texture of what's in the pan"}]"""


def extract_frames(video: Path, out: Path) -> list[tuple[float, Path]]:
    fdir = out / "frames"
    if not fdir.exists() or not any(fdir.iterdir()):
        fdir.mkdir(parents=True, exist_ok=True)
        ffmpeg("-i", str(video), "-vf", f"fps=1/{FRAME_EVERY_SEC},scale='min(640,iw)':-2",
               "-q:v", "4", str(fdir / "f_%05d.jpg"))
    frames = sorted(fdir.glob("f_*.jpg"))
    return [((i) * FRAME_EVERY_SEC, p) for i, p in enumerate(frames)]


def describe_batch(batch: list[tuple[float, Path]]) -> list[dict]:
    parts: list = []
    for t, p in batch:
        parts += [f"Frame at t={t:.0f}s ({fmt(t)}):", p]
    parts.append(FRAME_PROMPT)
    for attempt in range(2):
        text = vision(parts, 3500, GEMINI_FRAME_MODELS)
        try:
            data = parse_json(text)
            for d, (t, _) in zip(data, batch):
                d["t"] = t
            return data
        except Exception:
            if attempt:
                return [{"t": t, "action": text[:200]} for t, _ in batch]


def describe_frames(video: Path, out: Path, cb=None) -> list[dict]:
    cache = out / "frames.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    log("🎞️ Extracting frames…", cb)
    frames = extract_frames(video, out)
    batches = [frames[i:i + FRAMES_PER_CALL] for i in range(0, len(frames), FRAMES_PER_CALL)]
    who = "Gemini" if PROVIDER == "gemini" else "Amazon Bedrock"
    log(f"👀 {who} is watching {len(frames)} frames…", cb)
    with ThreadPoolExecutor(max_workers=2) as ex:
        results = list(ex.map(describe_batch, batches))
    descs = [d for batch in results for d in batch]
    cache.write_text(json.dumps(descs, ensure_ascii=False, indent=1), encoding="utf-8")
    return descs


def frame_at(out: Path, t: float) -> Path | None:
    frames = sorted((out / "frames").glob("f_*.jpg"))
    if not frames:
        return None
    idx = min(int(round(t / FRAME_EVERY_SEC)), len(frames) - 1)
    return frames[max(idx, 0)]


# ---------------------------------------------------------------- entry
def prepare(video: Path, cb=None) -> tuple[Path, list[dict], list[dict]]:
    out = WORK / video_id(video)
    out.mkdir(parents=True, exist_ok=True)
    (out / "source.txt").write_text(str(video.resolve()), encoding="utf-8")
    with ThreadPoolExecutor(max_workers=2) as ex:
        ft = ex.submit(transcribe_video, video, out, cb)
        ff = ex.submit(describe_frames, video, out, cb)
        transcript, frames = ft.result(), ff.result()
    return out, transcript, frames


if __name__ == "__main__":
    import sys
    o, tr, fr = prepare(Path(sys.argv[1]))
    print(f"{len(tr)} transcript segments, {len(fr)} frame notes -> {o}")
