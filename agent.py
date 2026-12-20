"""Strands agent that lines up what the cook SAYS with what the cook SHOWS and writes a
recipe a first-timer can follow. It can zoom into any frame with a vision model
when the words alone ("thoda sa", "andaaz se") don't give an amount."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field
from strands import Agent, tool
from strands.models import BedrockModel

import pipeline
from pipeline import fmt

AGENT_MODEL = os.getenv("AGENT_MODEL", "us.anthropic.claude-sonnet-5-5")

Confidence = Literal["high", "medium", "low"]


class Ingredient(BaseModel):
    name: str
    name_hi: Optional[str] = Field(None, description="Name as the cook said it, Devanagari or Hinglish")
    qty: Optional[float] = Field(None, description="Numeric amount for the default servings")
    unit: Optional[str] = Field(None, description="g, ml, tsp, tbsp, cup, pieces…")
    display: str = Field(description="Short amount only, max 20 characters, e.g. '~2 tbsp' or '1 glass (200 ml)'. Put explanations in evidence, never here.")
    original_phrase: Optional[str] = Field(None, description="What the cook actually said, e.g. 'thoda sa ghee'")
    confidence: Confidence
    t: Optional[float] = Field(None, description="Seconds into the video where it is added")
    evidence: str = Field(description="Why this estimate: what was seen/heard")


class Step(BaseModel):
    n: int
    instruction: str = Field(description="Clear imperative instruction for a beginner")
    original_quote: Optional[str] = None
    t_start: float
    t_end: float
    heat: Optional[str] = None
    done_when: Optional[str] = Field(None, description="Sensory cue to know the step is done")
    approx_minutes: Optional[float] = None


class VagueMoment(BaseModel):
    t: float
    phrase: str = Field(description="The vague words, e.g. 'bas thoda sa', 'andaaz se', 'jab tak rang badal jaye'")
    meaning: str = Field(description="What it means in measurable terms")
    confidence: Confidence
    evidence: str


class Recipe(BaseModel):
    title: str
    title_hi: Optional[str] = None
    serves: int
    total_minutes: Optional[int] = None
    summary: str = Field(description="One warm line about the dish. Do not name or guess who the cook is (no Nani/grandmother) unless they say it.")
    ingredients: list[Ingredient]
    steps: list[Step]
    category: Optional[str] = Field(None, description="e.g. Sweet, Drink, Snack, Main, Pickle/Preserve")
    difficulty: Optional[Literal["Easy", "Medium", "Hard"]] = None
    equipment: list[str] = Field(default_factory=list, description="Utensils needed, e.g. 'Heavy kadhai', 'Grater'")
    vague_moments: list[VagueMoment] = Field(description="Every 'thoda sa'/'andaaz se' style moment, decoded")
    tips: list[str] = Field(default_factory=list,
                            description="2-4 short practical tips/secrets the cook mentioned or that the video shows")


SYSTEM = """You are Andaaz Se, a careful recipe transcriber for Indian home cooking.
Someone filmed a home cook either cooking or sitting and explaining a recipe (often while
holding up ingredients and showing amounts with their hands). They speak Hindi, Hinglish or
English and measure "andaaz se" (by feel). Your job: turn the video into a recipe a
first-time cook can follow WITHOUT losing the cook's voice.

You get a timestamped transcript (speech) and timestamped frame notes (what was seen).
Method:
1. Line up speech with frames by timestamp. Words say WHAT, frames (utensils held up, hand
   gestures like "itna sa") say HOW MUCH. When the cook says "itna"/"this much", the frame
   at that moment holds the answer: use look_closer on it.
2. For every vague amount or cue ("thoda sa", "ek chammach", "jitna lagta hai",
   "jab tak rang badal jaye", "halka sa"), estimate a measurable value. If frame notes are
   not specific enough, call look_closer on the exact moment and ask about the amount.
   Use utensil sizes: steel katori ≈ 150 ml, kitchen chammach ≈ 1 tbsp, chutki ≈ 1/8 tsp,
   mutthi (fistful) ≈ 30-40 g.
3. Refer to the person only as "the cook". Never invent ingredients that were neither said nor seen. If unsure, say so with
   confidence "low" and explain why in evidence.
4. Steps: short, imperative, with a done_when sensory cue and heat level.
5. Every ingredient/step/vague moment MUST carry the timestamp (seconds) where it happens.
Call look_closer at most 3 times; pick the most ambiguous amounts."""


def build_agent(out: Path, gemini_model: str | None = None) -> Agent:
    @tool
    def look_closer(t_seconds: float, question: str) -> str:
        """Look at the video frame nearest to t_seconds with a vision model and answer a
        specific question, e.g. 'How much ghee is in the spoon, in tbsp?'."""
        frame = pipeline.frame_at(out, t_seconds)
        if not frame:
            return "No frame available."
        return pipeline.vision([
            frame,
            f"Indian home kitchen, frame at {fmt(t_seconds)}. {question} "
            "Answer in 2 sentences with your best numeric estimate and what you based it on.",
        ], 400, pipeline.GEMINI_FRAME_MODELS)

    if pipeline.PROVIDER == "gemini":
        from strands.models.gemini import GeminiModel
        model = GeminiModel(client_args={"api_key": os.environ["GEMINI_API_KEY"]},
                            model_id=gemini_model or pipeline.GEMINI_MODEL,
                            params={"temperature": 0.3, "max_output_tokens": 8000})
    else:
        model = BedrockModel(model_id=AGENT_MODEL, region_name=pipeline.REGION,
                             max_tokens=8000, temperature=0.3)
    return Agent(model=model, system_prompt=SYSTEM, tools=[look_closer],
                 callback_handler=None)


def make_recipe(out: Path, transcript: list[dict], frames: list[dict], cb=None) -> dict:
    cache = out / "recipe.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    speech = "\n".join(f"[{s['start']:.0f}s] {s['text']}" for s in transcript)
    seen = "\n".join(
        f"[{f['t']:.0f}s] " + "; ".join(f"{k}: {v}" for k, v in f.items() if k != "t" and v)
        for f in frames)
    prompt = (f"TRANSCRIPT (what the cook said):\n{speech}\n\n"
              f"FRAME NOTES (what the camera saw, every {pipeline.FRAME_EVERY_SEC:.0f}s):\n{seen}\n\n"
              "Write the recipe.")

    pipeline.log("🧠 Strands agent is matching the cook's words to their hands…", cb)
    models = pipeline.GEMINI_FALLBACKS if pipeline.PROVIDER == "gemini" else [None]
    last = None
    for attempt, m in enumerate(models * 2):  # rotate models on quota / overload errors
        try:
            result = build_agent(out, m)(prompt, structured_output_model=Recipe)
            break
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"  agent {m}: {str(e)[:150]}", flush=True)
            if not any(c in str(e) for c in ("quota", "429", "503", "UNAVAILABLE", "overloaded", "imeout", "500")):
                raise
            import time
            time.sleep(3 + attempt * 2)
    else:
        raise last
    recipe = result.structured_output.model_dump()
    cache.write_text(json.dumps(recipe, ensure_ascii=False, indent=1), encoding="utf-8")
    return recipe


def run(video: Path, cb=None) -> tuple[Path, dict]:
    out, transcript, frames = pipeline.prepare(video, cb)
    return out, make_recipe(out, transcript, frames, cb)


if __name__ == "__main__":
    import sys
    o, r = run(Path(sys.argv[1]))
    print(json.dumps(r, ensure_ascii=False, indent=1))
