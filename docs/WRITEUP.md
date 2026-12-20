# Andaaz Se — WINTERHACKS 2026 writeup

> The designed version is [Andaaz_Se_Writeup.pdf](Andaaz_Se_Writeup.pdf). This text version is for submission forms.

## Who it's for

The grandchild a thousand kilometres from Dadi's kitchen. Every winter, families crave recipes that exist only in an elder's hands: *thoda sa ghee*, *ek chutki namak*, *andaaz se*. Families film these moments, but a video doesn't tell a first-time cook how much "a little" is. Andaaz Se is for young people living away from home who want **their family's** version of a dish, and for elders who want their recipes to outlive them.

## What it does

Andaaz Se turns a cooking video, in Hindi, English or both, into a measured recipe card. It treats the video as two signals on one timeline:

- **What she said:** Amazon Transcribe with multi-language identification (hi-IN + en-IN).
- **What she showed:** a frame every two seconds read for gestures, utensils, quantities and heat.

A Strands agent aligns the two and turns every vague phrase into a measurable estimate with a confidence level and evidence: *thoda ghee* → **≈ 2 tbsp, likely**, *"the cook says 'thoda ghee' around 18s and gestures with hands."* When unsure, it calls a `look_closer` tool on the exact frame, and it never invents an amount: low-confidence items are flagged **CHECK**.

The result is a recipe page that works like an Amazon product page. Every amount links to the moment she said it, servings rescale from 1 to 30 in kitchen units, and there's a printable A4 card with step photos from her own video, a Hindi card, steps read aloud and a private share link for the family WhatsApp group.

## Where AWS fits

- **Amazon S3:** a private media bucket with all public access blocked, plus 7-day pre-signed links for sharing cards.
- **Amazon Transcribe:** `IdentifyMultipleLanguages` across Hindi and English, because the cook switches mid-sentence.
- **Strands Agents** (AWS open source): the agent loop, the `look_closer` tool and Pydantic structured output.
- **Amazon Rekognition:** `DetectLabels` confirms what each step photo shows.
- **Amazon Translate:** the full Hindi recipe card.
- **Amazon Polly:** a neural hi-IN voice (Kajal) reads each step aloud.
- **Amazon Bedrock:** the default models (Nova Pro for vision, Claude for the agent).

Each stage is cached per video, so a recipe costs about $0.30 once and every later view is free. S3, Transcribe, Rekognition, Translate, Polly and S3 sharing all run live in the deployed demo on Amazon EC2 (IAM instance role, secrets in SSM Parameter Store), and the site shows a status light for each. Bedrock was blocked on our new accounts, so the agent runs the same Strands code on Gemini with one setting.

**Try it live:** https://100-49-146-43.sslip.io · **Demo passcode** (only needed to decode a new video): `thodasa-2026`

**Repo:** github.com/UchihaDZoro/Andaze-se · **Demo:** https://youtu.be/JHHL7Cs54aQ
