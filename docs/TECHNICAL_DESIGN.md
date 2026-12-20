<img src="assets/logo.svg" alt="andaaz se" width="220">

# Andaaz Se — Technical Design

| | |
|---|---|
| **Status** | Implemented (hackathon release, WINTERHACKS 2026) |
| **Owners** | Andaaz Se team |
| **Last updated** | 20 Dec 2026 |
| **Related** | [README](../README.md) · [PR/FAQ](PRFAQ.md) · [API](API.md) · [AWS setup](AWS_SETUP.md) |

---

## 1. Context

Indian home cooks measure *andaaz se*, by feel. Their recipes survive as phone videos full of phrases like *thoda sa ghee* ("a little ghee"), *ek chutki* ("a pinch") and *jab tak rang badal jaye* ("until the colour changes"). A transcript of those videos is accurate and still useless to a first-time cook, because **the quantity is expressed with the hands and the utensils, not with words**.

Andaaz Se turns such a video into a structured, measured, scalable recipe card, and keeps a visible link from every number back to the moment in the video that justifies it.

## 2. Tenets

These tenets settle design disagreements; earlier tenets win.

1. **Never invent.** An amount is either grounded in what was said or seen, or it is labelled `low` confidence and shown as **CHECK**.
2. **Show the evidence.** Every ingredient, step and decoded phrase carries a timestamp and a sentence of evidence that the user can verify in one tap.
3. **Keep the cook's voice.** We keep her original phrase next to our estimate; we don't replace it.
4. **Private by default.** Family videos never become public. Sharing is explicit, scoped to one file and time-limited.
5. **Pay once per video.** Every expensive stage is cached; re-opening, rescaling or re-rendering a recipe costs nothing.

## 3. Goals and non-goals

**Goals**
- Decode a 1–10 minute Hindi/English/Hinglish cooking video into a recipe in about a minute.
- Convert vague quantities into measurable estimates with confidence and evidence.
- Deliver the recipe as an interactive page, a printable A4 card, a Hindi card, spoken steps and a private share link.

**Non-goals (this release)**
- Nutrition or calorie estimates.
- Recipe generation without a source video.
- Multi-tenant accounts and authentication (single-family deployment).

## 4. Architecture

![Architecture](assets/architecture.svg)

The system is a **staged pipeline** behind a small FastAPI server. Each stage reads the previous stage's cached artifact from `work/<video-id>/` and writes its own.

```mermaid
flowchart LR
    V[video.mp4] --> F[ffmpeg]
    F -->|16 kHz mono audio| S3[(Amazon S3<br/>private)]
    S3 --> TR[Amazon Transcribe<br/>hi-IN + en-IN]
    TR --> TJ[transcript.json]
    F -->|1 frame / 2 s| FR[frames/*.jpg]
    FR --> VM[Vision model<br/>batched]
    VM --> FJ[frames.json]
    TJ --> AG{{Strands agent}}
    FJ --> AG
    AG -. look_closer t .-> FR
    AG --> RJ[recipe.json]
    RJ --> RK[Amazon Rekognition<br/>labels.json]
    RJ --> TL[Amazon Translate<br/>recipe_hi.json]
    RJ --> PDF[recipe_N.pdf]
    TL --> PDF
    RJ --> PL[Amazon Polly<br/>voice/*.mp3]
    PDF --> SH[S3 pre-signed URL<br/>7 days]
```

### 4.1 Components

| Component | File | Responsibility |
|---|---|---|
| Web app | `web/` | Landing, upload with progress, order-tracker, recipe page (scale, seek, listen, share), live architecture view |
| API + job runner | `server.py` | Upload, content-hash IDs, background job per video, stage reporting, recipe/PDF/speech/share endpoints, AWS status probe |
| Ingest | `pipeline.py` | ffmpeg audio + frame extraction, S3 upload, Transcribe job, segment parsing, batched frame description |
| Reasoning | `agent.py` | Strands agent, `look_closer` tool, Pydantic `Recipe` schema, provider fallback |
| AWS delivery | `aws_extras.py` | Translate (Hindi card), Polly (speech), Rekognition (step labels), S3 pre-signed share |
| Rendering | `recipe_pdf.py` | Recipe → HTML → A4 PDF via headless Chrome (correct Devanagari shaping), English and Hindi labels |

### 4.2 Request lifecycle

```mermaid
stateDiagram-v2
    [*] --> Uploaded: POST /api/upload
    Uploaded --> Listening: POST /api/process/{id}
    Listening --> Watching: transcript.json cached
    Watching --> Reasoning: frames.json cached
    Reasoning --> Packing: recipe.json validated
    Packing --> Delivered: labels + Hindi + PDF
    Listening --> Failed: AWS / model error
    Reasoning --> Failed: schema invalid after retries
    Packing --> Delivered: optional AWS step skipped (missing IAM)
    Delivered --> [*]
```

The UI polls `GET /api/status/{id}` every 1.2 s and maps the log to five stops on an order-tracker: **Listening → Watching → Reasoning → Packing → Delivered**.

## 5. The decoding approach

### 5.1 Two signals on one timeline

| Signal | Source | Example at 0:18 in *gajar ka halwa* |
|---|---|---|
| Speech | Transcribe segment | “थोड़ा घी नाकेंगे” (*thoda ghee daalenge*) |
| Vision | frame note | `action: explaining with hand gestures; gesture: hands moving and gesturing` |

The agent receives both as `[18s] …` lines, so alignment is by timestamp rather than by guesswork.

### 5.2 Grounding rules (system prompt, abridged)

1. Words say **what**, frames say **how much**. When the cook says *itna* ("this much"), the frame at that moment holds the answer, so the agent calls `look_closer`.
2. Physical anchors: steel katori ≈ 150 ml · kitchen chammach ≈ 1 tbsp · chutki ≈ ⅛ tsp · mutthi ≈ 30–40 g.
3. Never invent an ingredient that was neither said nor seen; if unsure, use confidence `low` and say why.
4. Every ingredient, step and vague moment must carry its timestamp.
5. `look_closer` is called at most 3 times, on the most ambiguous amounts, which bounds cost and latency.

### 5.3 Structured output

The agent must return a `Recipe` validated by Pydantic (Strands `structured_output_model`). Free text never reaches the UI.

```mermaid
classDiagram
    class Recipe {
      title, title_hi
      serves : int
      total_minutes : int
      summary, category, difficulty
      equipment : list~str~
      tips : list~str~
    }
    class Ingredient {
      name, name_hi
      qty : float
      unit, display
      original_phrase
      confidence : high|medium|low
      t : seconds
      evidence
    }
    class Step {
      n : int
      instruction, original_quote
      t_start, t_end
      heat, done_when
      approx_minutes
    }
    class VagueMoment {
      t : seconds
      phrase, meaning
      confidence
      evidence
    }
    Recipe "1" *-- "many" Ingredient
    Recipe "1" *-- "many" Step
    Recipe "1" *-- "many" VagueMoment
```

A real output is in [`examples/carrot-halwa/recipe.json`](../examples/carrot-halwa/recipe.json).

### 5.4 Scaling servings

Amounts scale linearly by `servings / recipe.serves` and are rounded to kitchen units: cups, tsp and tbsp to the nearest ¼ (¾ cup); grams and ml to the nearest 5; pieces to whole numbers with a minimum of 1. Non-numeric amounts (*a handful*) are left as said. The PDF is rendered per serving count and cached as `recipe_{N}.pdf`.

## 6. AWS service design

| Service | API | Configuration | Cached as |
|---|---|---|---|
| Amazon S3 | `PutObject`, `GetObject`, presign | Bucket `andaaz-se-<account>-<region>`, Block Public Access on | — |
| Amazon Transcribe | `StartTranscriptionJob` | `IdentifyMultipleLanguages=True`, `LanguageOptions=[hi-IN, en-IN]` | `transcript.json` |
| Amazon Rekognition | `DetectLabels` | `MaxLabels=25`, `MinConfidence=62`, people and furniture filtered out, top 6 kept | `labels.json` |
| Amazon Translate | `TranslateText` | en → hi, fields translated in parallel (8 workers); invalidated when `recipe.json` changes | `recipe_hi.json` |
| Amazon Polly | `SynthesizeSpeech` | `VoiceId=Kajal`, `Engine=neural`, `hi-IN` / `en-IN` | `voice/<sha>.mp3` |
| S3 pre-signed URL | `generate_presigned_url` | `shares/<id>/<file>.pdf`, `ExpiresIn=7 days`, inline disposition | — |
| Amazon Bedrock | `Converse` (via Strands) | Nova Pro (vision), Claude (agent), `maxTokens` set explicitly | — |

**Graceful degradation.** Every optional AWS call goes through one guard that turns `AccessDenied` into an `AwsPermissionError`. The job skips that step and logs why; the API returns `503` with a plain message the UI shows as a toast. `GET /api/meta` probes each service (cached for 60 s) and the architecture view shows a live green or grey light per service.

## 7. Security and privacy

- **No public data.** The bucket has all four Block Public Access settings on. Shared cards use pre-signed `GET` URLs scoped to one object and expiring in 7 days. (When signed with an EC2 instance role's temporary credentials, as in the live demo, a URL stops working when those credentials expire, which is a few hours.)
- **Least privilege.** [`infra/iam-policy.json`](../infra/iam-policy.json) grants only the actions listed above, with S3 scoped to the project bucket.
- **Input validation.** Video IDs must match `^[0-9a-f]{12}$` before touching the filesystem (no path traversal); serving counts are clamped to 1–50; uploads must have a video extension.
- **Secrets.** API keys come from `.env` (git-ignored) or the default AWS credential chain; nothing is logged.
- **Cook's identity.** The agent is instructed to refer to "the cook" and never to guess names or relationships.

## 8. Cost model

Approximate list prices in `us-east-1`; check the AWS pricing pages before relying on them.

| Item, for one 5-minute video | Usage | ≈ Cost |
|---|---|---|
| Amazon Transcribe (batch) | 5 min | $0.12 |
| Vision + agent (Bedrock Nova Pro / Claude) | ~150 frames batched + 1 agent run | $0.05–0.15 |
| Amazon Rekognition `DetectLabels` | ~6 step photos | $0.01 |
| Amazon Translate | ~3,000 characters | $0.05 |
| Amazon Polly neural | ~3,000 characters, on demand | $0.05 |
| Amazon S3 | a few MB | < $0.01 |
| **Total** | | **≈ $0.30 per recipe, paid once** |

Because every stage is cached, re-opening, rescaling, re-rendering and re-sharing a recipe adds no AI cost.

## 9. Failure modes

| Failure | Detection | Behaviour |
|---|---|---|
| Model quota, 429 or 503 | exception text | rotate to the next model, exponential back-off, up to 2 rounds |
| Agent output fails schema | Pydantic validation | Strands re-asks for structured output; the job fails visibly if it still fails |
| IAM permission missing for an optional service | `AccessDenied` | step skipped, reason logged, UI toast, grey status light |
| Transcribe job fails | job status `FAILED` | job error surfaced in the tracker with a Close button |
| No speech in the clip | empty transcript | recipe page shows a clear empty state instead of invented ingredients |
| Same video uploaded twice | content-hash ID | returns the cached recipe instantly |

## 10. Testing

- **Golden videos:** real family videos (gajar halwa, adrak chai, amla candy, Bombay Karachi halwa, chhole, matar paneer) decoded end to end; outputs reviewed against what the cook said.
- **UI flows:** upload → tracker → recipe; servings scaling (1 kg → 1.3 kg for 5); timestamp seek; tabs; PDF inline and download; share link; language toggle with missing IAM (graceful 503). Checked on desktop and mobile widths.
- **API:** every endpoint exercised for success and failure (invalid ID → 400/404, missing permission → 503).

## 11. Scaling to production

The hackathon build runs as one process. The production shape is fully serverless and event-driven:

```mermaid
flowchart LR
    U[Upload via<br/>pre-signed PUT] --> S3[(S3 raw/)]
    S3 -->|ObjectCreated| EB[EventBridge]
    EB --> SF[Step Functions]
    SF --> P1[ECS Fargate task<br/>ffmpeg]
    P1 --> TR[Transcribe]
    P1 --> FR[Lambda: frame notes<br/>Bedrock Nova]
    TR --> AG[AgentCore Runtime<br/>Strands agent]
    FR --> AG
    AG --> DY[(DynamoDB<br/>recipes)]
    AG --> D1[Lambda: Rekognition · Translate · Polly · PDF]
    D1 --> S3o[(S3 cards/)]
    DY --> API[API Gateway + Lambda]
    API --> CF[CloudFront + Amplify<br/>web app]
```

- Step Functions gives retries, timeouts and a visual audit trail per video; the transcription and frame stages run in parallel.
- Amazon Bedrock Guardrails filter content, and Bedrock prompt caching covers the long system prompt.
- Amazon Cognito adds family accounts, and recipes move to DynamoDB with S3 for media.

## 12. Alternatives considered

| Option | Why not |
|---|---|
| Transcript-only LLM recipe | Cannot recover amounts expressed with hands, and invents numbers |
| Single multimodal call on the whole video | Loses timestamps, provides no evidence trail, costs more to retry, cannot be cached per stage |
| Client-side PDF (jsPDF) | Poor Devanagari shaping; headless Chrome renders Hindi correctly |
| Real-time streaming transcription | Unnecessary for recorded videos; batch Transcribe supports multi-language identification |

## 13. Open questions

- How should the system handle a video where the cook corrects herself (*nahi nahi, thoda aur*)? Currently the later statement wins.
- Should users be able to override an estimate and feed the correction back as a family-specific calibration (*Dadi's katori = 180 ml*)?


## Deployment

The live demo (https://100-49-146-43.sslip.io) runs on one EC2 `t3.medium` (Ubuntu 24.04) with an IAM instance role: S3 limited to the project bucket, plus only the Transcribe, Translate (with `comprehend:DetectDominantLanguage` for auto-detect), Polly and Rekognition actions the app uses. Secrets (`GEMINI_API_KEY`, `UPLOAD_PASSCODE`) are SSM Parameter Store `SecureString` values read once at boot. Caddy terminates HTTPS (Let's Encrypt) and proxies to the app on `127.0.0.1:8000`. The security group opens only 80 and 443, and administration goes through SSM, not SSH. Decoding a new video requires the demo passcode (`X-Passcode` header, constant-time compare) and uploads are capped at 300 MB. Details: [deploy/README.md](../deploy/README.md).
