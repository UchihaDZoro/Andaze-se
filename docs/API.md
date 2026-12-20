# API reference

Base URL: `http://127.0.0.1:8000`. All IDs are 12-character lowercase hex content hashes; anything else returns `404`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/meta` | Model provider, services, and live AWS status `{s3, transcribe, translate, polly, rekognition, bedrock}` (probed, cached 60 s) |
| `GET` | `/api/recipes` | Library: `[{id, title, title_hi, thumb, decoded, ingredients, steps, minutes}]` |
| `POST` | `/api/upload` | Multipart `file` (video). Returns `{id, ready, duration}`; `ready=true` if this exact video was decoded before |
| `POST` | `/api/process/{id}` | Starts the background job; safe to call again (returns the running or finished job) |
| `GET` | `/api/status/{id}` | `{stage 1–5, done, error, log:[{t, msg}]}` for the order-tracker |
| `GET` | `/api/recipe/{id}?lang=en\|hi` | The structured `Recipe` (see `examples/`); `lang=hi` uses Amazon Translate |
| `GET` | `/api/evidence/{id}` | Raw signals: `transcript`, `frames`, `vague`, `labels` |
| `GET` | `/api/video/{id}` | The source video |
| `GET` | `/api/frame/{id}/{t}` | JPEG of the frame nearest to `t` seconds |
| `GET` | `/api/pdf/{id}?serves=N&lang=en\|hi&download=0\|1` | A4 recipe card, scaled to `N` servings (1–50) |
| `POST` | `/api/share/{id}?serves=N&lang=` | Uploads the card to S3; returns `{url, expires_days: 7}` (pre-signed) |
| `GET` | `/api/speak/{id}/{n}?lang=hi\|en` | MP3 of step `n` read by Amazon Polly (neural) |
| `GET` | `/api/labels/{id}` | Amazon Rekognition labels per step photo `{t_start: [labels]}` |

### Demo passcode

When the server sets `UPLOAD_PASSCODE`, `POST /api/upload` and `POST /api/process/{id}` require the header `X-Passcode: <passcode>`; otherwise they return `401`. `GET /api/meta` reports `upload_locked: true`. Uploads over `MAX_UPLOAD_MB` (default 300) return `413`.

### Errors

| Code | Meaning |
|---|---|
| `400` | not a video file (mp4, mov, m4v, webm, mkv) |
| `404` | unknown or malformed ID, or recipe not ready |
| `503` | the AWS service for this feature isn't permitted for the current IAM identity; `detail` says which one |

### Example

```bash
curl -F file=@"Gajar ka halwa.mp4" localhost:8000/api/upload
# {"id":"ab8b2a735af4","ready":false}
curl -X POST localhost:8000/api/process/ab8b2a735af4
curl localhost:8000/api/status/ab8b2a735af4
curl -o card.pdf "localhost:8000/api/pdf/ab8b2a735af4?serves=5"
curl -X POST "localhost:8000/api/share/ab8b2a735af4?serves=5"
```
