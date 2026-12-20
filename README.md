<div align="center">

<img src="docs/assets/logo.svg" alt="andaaz se" width="340">

### The recipe she never wrote down.

**Film Dadi explaining a recipe. Andaaz Se listens to her words, reads her hands, and turns _“thoda sa”_ into a measured recipe card a first-timer can actually cook from.**

[![WINTERHACKS 2026](https://img.shields.io/badge/WINTERHACKS-2026-ff9900?style=for-the-badge&labelColor=232f3e)](https://www.wemakedevs.org/aws/winter)
[![Built on AWS](https://img.shields.io/badge/Built%20on-AWS-ff9900?style=for-the-badge&logo=amazonwebservices&logoColor=white&labelColor=232f3e)](#where-aws-fits)
[![Strands Agents](https://img.shields.io/badge/Agent-Strands-ff9900?style=for-the-badge&labelColor=232f3e)](https://strandsagents.com)
[![Python](https://img.shields.io/badge/Python-3.10+-ff9900?style=for-the-badge&logo=python&logoColor=white&labelColor=232f3e)](#run-it-locally)
[![License: MIT](https://img.shields.io/badge/License-MIT-ff9900?style=for-the-badge&labelColor=232f3e)](LICENSE)

[**Live demo**](https://100-49-146-43.sslip.io) · [**Demo video**](https://youtu.be/JHHL7Cs54aQ) · [**Project writeup (PDF)**](docs/Andaaz_Se_Writeup.pdf) · [**Technical design**](docs/TECHNICAL_DESIGN.md) · [**PR/FAQ**](docs/PRFAQ.md) · [**API**](docs/API.md) · [**AWS setup**](docs/AWS_SETUP.md)

<img src="docs/assets/screenshots/01-home.png" alt="Andaaz Se home page" width="100%">

</div>

---

## For judges: start here

| | |
|---|---|
| **Live demo** | **[https://100-49-146-43.sslip.io](https://100-49-146-43.sslip.io)** (works on desktop and mobile) |
| **Demo passcode** | **`thodasa-2026`**, only needed to decode a *new* video. Browsing, servings scaling, Hindi, read-aloud, PDFs and share links are open to everyone |
| **Demo video** (under 3 min) | [https://youtu.be/JHHL7Cs54aQ](https://youtu.be/JHHL7Cs54aQ) |
| **Project writeup** (5-page PDF) | **[docs/Andaaz_Se_Writeup.pdf](docs/Andaaz_Se_Writeup.pdf)**, also as text in [docs/WRITEUP.md](docs/WRITEUP.md) |
| **Technical design** | [docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md) · [PR/FAQ](docs/PRFAQ.md) · [API](docs/API.md) · [AWS setup](docs/AWS_SETUP.md) · [Deployment](deploy/README.md) |

**The project writeup** ([PDF](docs/Andaaz_Se_Writeup.pdf)) is our full project writeup: who it's for, what it does, the product walkthrough, where each AWS service fits (with live status), how the decoding works, and what we learned. Read it first if you only have five minutes.

**Try it in 2 minutes:**
1. Open the live demo and pick **Carrot Halwa** (Dadi's gajar ka halwa) from *All recipes*.
2. Open the **Andaaz decoded** tab: each *“thoda sa”* shows the frame, her words and the reasoning; click a timestamp to jump to that second of her video.
3. Change servings, switch to **हिंदी** (Amazon Translate), press **Listen** on a step in **Method** to hear it read aloud (Amazon Polly), download the **Recipe card** PDF and create a **share link** (S3 pre-signed URL).
4. Scroll to **Architecture**: the status lights show which AWS services the live server can call right now.
5. To decode your own video, drop it in the search bar and enter the passcode above.

## The problem

It's December. You live away from home and you're craving the gajar ka halwa Dadi makes every winter. You call and ask for the recipe:

> _“Bas thoda sa ghee daalo, ek kilo gajar, aur chalate raho jab tak rang badal na jaye. Cheeni andaaz se.”_

That's love, not a recipe. Families film these moments every winter, but a video still doesn't tell you **how much** _thoda sa_ is. **The amount is in her hands, not her words.** Transcription alone fails, and a recipe generator would just invent numbers.

## The solution

Andaaz Se treats a cooking video as **two signals that need to agree**:

| Signal | What it captures | How |
|---|---|---|
| **What she said** | ingredients, order, vague phrases (_thoda sa, ek chutki, itna_) | Amazon Transcribe, Hindi + English in one sentence |
| **What she showed** | the katori she held up, the pinch, the flame, the colour of the food | a frame every 2 s → vision notes, checked by Amazon Rekognition |

A **Strands agent** lines the two up on the same timeline and turns every vague phrase into a measurable estimate, **with a confidence level and the evidence behind it**. When it isn't sure, it calls a `look_closer` tool to re-examine the exact frame.

<div align="center">
<img src="docs/assets/screenshots/02-recipe-page.png" alt="Recipe page" width="100%">
<sub>The recipe page: every amount shows what she actually said, a confidence badge and a jump-to-moment button. The buy box scales servings, switches to Hindi, downloads the card and shares it.</sub>
</div>

## Features

- **Thoda-sa decoder.** “thoda ghee” → **≈ 2 tbsp**, rated _likely_, with the agent's real evidence: _“The cook says ‘thoda ghee’ around 18s and gestures with hands.”_
- **Every line links back to the video.** Tap the timestamp on any ingredient or step to watch her say it.
- **Rescales to any number of servings,** from 1 to 30, with kitchen-friendly fractions (¾ cup, not 0.73 cup).
- **A printable A4 recipe card** with a photo of every step taken **from her own video**, the heat, the time and a _“done when…”_ cue.
- **Hindi recipe card** for the elders in the family (Amazon Translate).
- **Every step read aloud** in a neural Hindi voice for hands-free cooking (Amazon Polly).
- **A private share link** for the family WhatsApp group (S3 pre-signed URL, expires in 7 days).
- **Honest about uncertainty.** Low-confidence amounts are labelled **CHECK** and never presented as fact.
- **An order-tracker progress screen** while a video is decoded, about a minute end to end.

## Architecture

<img src="docs/assets/architecture.png" alt="Andaaz Se architecture: client, prepare, listen + watch, reason, deliver" width="100%">

```mermaid
sequenceDiagram
    autonumber
    actor U as You
    participant W as Web app
    participant API as FastAPI job runner
    participant S3 as Amazon S3
    participant T as Amazon Transcribe
    participant V as Vision model
    participant A as Strands agent
    participant X as Rekognition · Translate · Polly
    U->>W: drop cooking video
    W->>API: POST /api/upload → POST /api/process/{id}
    API->>S3: put audio (private bucket)
    API->>T: StartTranscriptionJob (hi-IN + en-IN)
    T-->>API: timestamped transcript
    API->>V: frames every 2 s (batched)
    V-->>API: gesture · utensil · quantity · heat
    API->>A: transcript + frame notes
    A->>V: look_closer(t) when unsure
    A-->>API: typed Recipe (amounts + confidence + evidence)
    API->>X: label step photos · Hindi card · voice
    API-->>W: live stages → recipe ready
    U->>W: scale · listen · download · share
    W->>API: POST /api/share/{id}
    API->>S3: upload card → pre-signed URL (7 days)
```

Full details, including the decoding algorithm, data model, failure modes, cost model and scaling plan, are in **[docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md)**.

## Where AWS fits

| Stage | Service | Why this service |
|---|---|---|
| Media storage | **Amazon S3** | Audio, transcripts and recipe cards in a private bucket with all public access blocked |
| Speech → text | **Amazon Transcribe** | `IdentifyMultipleLanguages` across `hi-IN` + `en-IN`, because she switches language mid-sentence |
| Step-photo check | **Amazon Rekognition** | `DetectLabels` confirms what the camera actually saw in each step (kadhai, carrot, milk…) |
| Hindi card | **Amazon Translate** | The whole recipe (steps, cues, tips) for family members who read Hindi |
| Read aloud | **Amazon Polly** | Neural `hi-IN` voice (Kajal) reads each step while your hands are busy |
| Sharing | **S3 pre-signed URLs** | Share the PDF on WhatsApp without making anything public |
| Hosting | **Amazon EC2** + IAM role + **SSM Parameter Store** | One instance, no keys on disk; the Gemini key and demo passcode are SecureString parameters |
| Agent framework | **Strands Agents** (AWS open source) | Model-agnostic agent loop, `@tool` for `look_closer`, Pydantic structured output |
| Models | **Amazon Bedrock** (Nova Pro for vision, Claude for the agent) | Default provider; switching is one environment variable |

> **Status.** S3, Transcribe, Rekognition, Translate, Polly and S3 sharing all run live in the deployed demo on **Amazon EC2**, with an IAM instance role (no access keys on the server) and secrets in **SSM Parameter Store** (see [`deploy/`](deploy/)). When a permission is missing, the app says so and skips that step instead of failing. The architecture panel in the UI shows **live status lights** probed from the server. Amazon Bedrock returned `Operation not allowed` on both our new accounts during the event, so the demo runs **the same Strands agent on Gemini** (`MODEL_PROVIDER=gemini`). With Bedrock enabled it runs on Bedrock with no code change.

## Run it locally

**Requirements:** Python 3.10+, `ffmpeg` on PATH, Google Chrome or Edge (renders the PDF), and AWS credentials (`aws configure`) for `us-east-1`.

```bash
git clone https://github.com/UchihaDZoro/Andaze-se.git && cd Andaze-se
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # optional: add GEMINI_API_KEY, otherwise Amazon Bedrock is used
python server.py                # → http://127.0.0.1:8000
```

The IAM policy you need is in [`infra/iam-policy.json`](infra/iam-policy.json); a step-by-step guide is in [docs/AWS_SETUP.md](docs/AWS_SETUP.md).

Decode videos from the command line: `python process_all.py "path/to/video.mp4"`.

| Variable | Default | Purpose |
|---|---|---|
| `MODEL_PROVIDER` | `gemini` if `GEMINI_API_KEY` is set, else `bedrock` | which model provider the agent and vision step use |
| `AGENT_MODEL` | `us.anthropic.claude-sonnet-5-5` | Bedrock model for the agent |
| `FRAME_MODEL` | `us.amazon.nova-pro-v1:0` | Bedrock model for frame notes |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini fallback model |
| `FRAME_EVERY_SEC` | `2` | frame sampling interval |
| `AWS_REGION` | `us-east-1` | region for every AWS client |
| `PDF_BROWSER` | auto-detected | path to Chrome or Edge if not found |

## Repository layout

```
andaaz-se/
├── server.py          FastAPI app: upload, background job with live stages, recipe/PDF/speak/share API, AWS status probe
├── pipeline.py        ffmpeg → S3 → Amazon Transcribe; frame sampling + vision notes (all cached per video)
├── agent.py           Strands agent, look_closer tool, Pydantic Recipe schema
├── aws_extras.py      Amazon Translate · Amazon Polly · Amazon Rekognition · S3 pre-signed sharing
├── recipe_pdf.py      A4 recipe card in English or Hindi (HTML → headless Chrome, so Devanagari renders)
├── process_all.py     batch decode from the command line
├── web/               front-end: index.html · app.js · styles.css (vanilla JS, GSAP, Lenis)
├── infra/             least-privilege IAM policy for the app
├── deploy/            EC2 deployment: setup script (user data), deployer IAM policy, guide
├── examples/          a real decoded recipe (carrot halwa) as JSON
└── docs/              technical design · PR/FAQ · API · AWS setup · writeup PDF · diagrams · screenshots
```

## Challenges we hit

- **“Thoda sa” isn't in the audio.** We combine speech and vision and give the model physical anchors (steel katori ≈ 150 ml, kitchen chammach ≈ 1 tbsp, chutki ≈ ⅛ tsp).
- **Hinglish.** Single-language transcription garbled mixed sentences; Transcribe's multi-language identification fixed it.
- **Elders explain more than they cook.** Most of our family videos are Dadi _sitting and explaining_ with her hands, so the vision step reads gestures as well as pots.
- **Bedrock access.** New accounts were blocked during the event; Strands' model-agnostic design meant switching providers took one setting, not a rewrite.
- **Hidden IAM dependency.** Amazon Translate with `SourceLanguageCode="auto"` also needs `comprehend:DetectDominantLanguage`; we found it on the live server and added it to the role.
- **HTTPS on mobile.** Phone browsers try HTTPS first, so a plain-IP link failed on phones. Caddy with a Let's Encrypt certificate fixed it without a domain purchase.
- **Pre-signed URLs and role credentials.** On EC2 a share link is signed with the instance role's temporary credentials, so it lasts hours rather than the 7 days it lasts when signed with long-term keys. Fine for a demo; production would sign with a dedicated key or serve shares through CloudFront signed URLs.

## What's next

- A family cookbook built from many videos, deduplicated by dish
- Serverless deployment: S3 upload → EventBridge → Step Functions (Transcribe ∥ frames → agent → deliver), Lambda + ECS Fargate for ffmpeg
- Run the agent on Amazon Bedrock with Guardrails once access is enabled
- Voice playback of the cook's own original line for each step

## Credits

Recipes recorded by **our Dadi and aunt** for this project. Dish photos on the landing page are serving suggestions from [Unsplash](https://unsplash.com); every step photo inside a recipe comes from the cook's own video. The interface is inspired by the Amazon look; this project is **not affiliated with Amazon**.

Built for **WINTERHACKS 2026**, WeMakeDevs × AWS Builder Center. Licensed under [MIT](LICENSE).
