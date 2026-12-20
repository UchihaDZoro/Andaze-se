# Deploying Andaaz Se on Amazon EC2

The live demo runs on a single `t3.medium` Ubuntu 24.04 instance in `us-east-1`.

| Piece | How |
|---|---|
| Compute | One EC2 instance, encrypted 30 GB gp3 volume, Elastic IP |
| Credentials | An IAM **instance role** (`andaaz-se-server`): S3 on the project bucket only, Transcribe, Translate, Polly, Rekognition. No access keys on the server |
| Secrets | `GEMINI_API_KEY` and `UPLOAD_PASSCODE` stored as **SSM Parameter Store** `SecureString` under `/andaaz-se/`, read once at boot |
| Network | Security group opens ports 80 and 443 only. Caddy terminates HTTPS with a Lets Encrypt certificate and proxies to the app on 127.0.0.1:8000. No SSH: administration goes through SSM |
| Process | `systemd` runs `server.py` as the `ubuntu` user on 127.0.0.1:8000 and restarts it on failure; Caddy (also systemd) serves ports 80 and 443 |
| Cost control | Browsing is open; decoding a new video needs the demo passcode, and uploads are capped at 300 MB |

## Steps

1. Store the secrets:
   ```bash
   aws ssm put-parameter --name /andaaz-se/gemini-api-key  --type SecureString --value "<your key>"
   aws ssm put-parameter --name /andaaz-se/upload-passcode --type SecureString --value "<passcode>"
   ```
2. Upload the app bundle (code, `web/`, decoded `work/` and `uploads/`) to `s3://<bucket>/deploy/andaaz-app.tar.gz`.
3. Create the instance role with `AmazonSSMManagedInstanceCore` plus the app policy, and an instance profile of the same name.
4. Launch the instance with [`user-data.sh`](user-data.sh) as user data. It installs ffmpeg, Chrome (for PDFs) and Noto fonts (for Devanagari), pulls the bundle, writes `.env` from Parameter Store with mode 600, and starts the service.

[`deploy-policy.json`](deploy-policy.json) is the policy the deploying IAM user needs. Role creation is limited to roles named `andaaz-se-*`.
