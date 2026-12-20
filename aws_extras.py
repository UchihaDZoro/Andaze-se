"""The AWS services that turn a decoded recipe into something a family can share:

* Amazon Translate   - the whole recipe card in Hindi (so Dadi can check it herself)
* Amazon Polly       - every step read aloud in a Hindi/Indian-English neural voice
* Amazon Rekognition - a second pair of eyes on each step photo (utensils, ingredients)
* Amazon S3          - a private, expiring share link for the recipe PDF

Everything is cached in work/<video-id>/ so each call is paid for once.
"""
from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import boto3
from botocore.config import Config

import pipeline

_cfg = Config(region_name=pipeline.REGION, retries={"max_attempts": 5, "mode": "adaptive"})
translate = boto3.client("translate", config=_cfg)
polly = boto3.client("polly", config=_cfg)
rekognition = boto3.client("rekognition", config=_cfg)
s3 = pipeline.s3

SHARE_DAYS = 7


class AwsPermissionError(RuntimeError):
    pass


def _guard(service: str, fn):
    try:
        return fn()
    except Exception as e:  # noqa: BLE001
        if "AccessDenied" in type(e).__name__ or "AccessDenied" in str(e) or "not authorized" in str(e):
            raise AwsPermissionError(f"{service} isn't enabled for this AWS user yet.") from e
        raise


# ------------------------------------------------------------------ Amazon Translate
def _tr(text: str, target: str) -> str:
    if not text or not text.strip():
        return text
    return translate.translate_text(Text=text, SourceLanguageCode="auto", TargetLanguageCode=target)["TranslatedText"]


def translated(out: Path, r: dict, lang: str = "hi") -> dict:
    """Return the recipe with every human-readable field translated (cached)."""
    cache = out / f"recipe_{lang}.json"
    src = out / "recipe.json"
    if cache.exists() and cache.stat().st_mtime >= src.stat().st_mtime:
        return json.loads(cache.read_text(encoding="utf-8"))

    jobs: list[tuple[dict | list, object, str]] = []   # (container, key, text)
    t = json.loads(json.dumps(r))
    for k in ("title", "summary"):
        jobs.append((t, k, t.get(k) or ""))
    for i in t["ingredients"]:
        jobs.append((i, "display", i.get("display") or ""))
        if not i.get("name_hi"):
            jobs.append((i, "name", i["name"]))
        else:
            i["name"] = i["name_hi"]
    for s in t["steps"]:
        for k in ("instruction", "done_when", "heat"):
            jobs.append((s, k, s.get(k) or ""))
    for v in t.get("vague_moments", []):
        for k in ("meaning", "evidence"):
            jobs.append((v, k, v.get(k) or ""))
    for lst in ("tips", "equipment"):
        for n, x in enumerate(t.get(lst, [])):
            jobs.append((t[lst], n, x))

    def run(job):
        box, key, text = job
        box[key] = _tr(text, lang)

    _guard("Amazon Translate", lambda: _tr("ok", lang))
    with ThreadPoolExecutor(8) as ex:
        list(ex.map(run, jobs))
    if r.get("title_hi"):
        t["title"] = r["title_hi"]
    t["lang"] = lang
    cache.write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    return t


# ------------------------------------------------------------------ Amazon Polly
def speak(out: Path, text: str, lang: str = "hi") -> Path:
    """Neural voice (Kajal speaks both Hindi and Indian English). Cached as mp3."""
    code = "hi-IN" if lang == "hi" else "en-IN"
    key = hashlib.sha1(f"{code}|{text}".encode()).hexdigest()[:16]
    f = out / "voice" / f"{key}.mp3"
    if f.exists():
        return f
    f.parent.mkdir(exist_ok=True)

    def call():
        return polly.synthesize_speech(Text=text[:2900], VoiceId="Kajal", Engine="neural",
                                       LanguageCode=code, OutputFormat="mp3")["AudioStream"].read()
    f.write_bytes(_guard("Amazon Polly", call))
    return f


# ------------------------------------------------------------------ Amazon Rekognition
def step_labels(out: Path, r: dict) -> dict:
    """What Rekognition sees in each step's photo: {t_start: [labels]}."""
    cache = out / "labels.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    skip = {"Person", "Human", "Adult", "Female", "Woman", "Male", "Man", "Face", "Head", "Clothing", "Senior Citizen",
            "Indoors", "Interior Design", "Room", "Couch", "Furniture", "Home Decor", "Living Room", "Sitting", "Photography",
            "Portrait", "Accessories", "Jewelry", "Bracelet", "Wall", "Body Part", "Hand", "Finger", "Neck"}

    def one(s):
        fr = pipeline.frame_at(out, s["t_start"])
        if not fr:
            return s["t_start"], []
        res = rekognition.detect_labels(Image={"Bytes": Path(fr).read_bytes()}, MaxLabels=25, MinConfidence=62)
        names = [l["Name"] for l in res["Labels"] if l["Name"] not in skip]
        return s["t_start"], names[:6]

    _guard("Amazon Rekognition", lambda: one(r["steps"][0]) if r.get("steps") else None)
    with ThreadPoolExecutor(4) as ex:
        labels = {f"{t:g}": v for t, v in ex.map(one, r.get("steps", []))}
    cache.write_text(json.dumps(labels, indent=1), encoding="utf-8")
    return labels


# ------------------------------------------------------------------ Amazon S3 share link
def share_link(vid: str, pdf: Path, filename: str) -> str:
    """Upload the PDF to the private bucket and return a pre-signed link that expires."""
    bucket = pipeline.bucket_name()
    key = f"shares/{vid}/{pdf.name}"
    s3.upload_file(str(pdf), bucket, key, ExtraArgs={"ContentType": "application/pdf"})
    return s3.generate_presigned_url(
        "get_object", ExpiresIn=SHARE_DAYS * 86400,
        Params={"Bucket": bucket, "Key": key, "ResponseContentDisposition": f'inline; filename="{filename}"'})
