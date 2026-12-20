# AWS setup

About 10 minutes, all in `us-east-1`.

## 1. Create an IAM user (or role)

1. Open the IAM console, go to **Users**, choose **Create user**, and name it something like `andaaz-se-app`.
2. Attach an inline policy from [`infra/iam-policy.json`](../infra/iam-policy.json). It is least-privilege: S3 is scoped to `andaaz-se-*` buckets, and only the Transcribe, Translate, Polly, Rekognition and Bedrock actions the app calls are allowed.
3. Create an access key for **CLI** use and run:

```bash
aws configure          # region: us-east-1, output: json
aws sts get-caller-identity
```

> When running on AWS (EC2, ECS or Lambda), use an IAM **role** instead of access keys.

## 2. S3 bucket

Nothing to do. On first run the app creates `andaaz-se-<account-id>-us-east-1` and turns on all four **Block Public Access** settings.

## 3. Amazon Bedrock (default model provider)

Open the Bedrock console and go to **Model access**. Enable **Amazon Nova Pro** and **Anthropic Claude Sonnet**; the app calls them through `us.` cross-region inference profiles.

If Bedrock is unavailable on your account (new accounts can see `Operation not allowed`), put a Gemini key in `.env`:

```bash
GEMINI_API_KEY=your-key
```

The same Strands agent then runs on Gemini; nothing else changes.

## 4. Check what's live

Start the app and scroll to **Under the hood**. Each AWS node has a status light (green means live, grey means the permission is missing), probed by `GET /api/meta`. Features whose service is missing are skipped with a clear message instead of failing.

| Feature | Needs |
|---|---|
| Decode a video | S3 + Transcribe + (Bedrock or Gemini) |
| Hindi recipe card | Translate |
| Listen to steps | Polly (+ Translate for Hindi) |
| Step-photo labels | Rekognition |
| Share with family | S3 |
