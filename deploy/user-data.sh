#!/bin/bash
# Andaaz Se: one-shot server setup for Ubuntu 24.04 on EC2.
# The instance role grants S3/Transcribe/Translate/Polly/Rekognition and reads secrets
# from SSM Parameter Store, so no AWS keys or API keys are baked into this script.
set -euxo pipefail
export DEBIAN_FRONTEND=noninteractive
REGION=us-east-1
BUCKET=andaaz-se-211107604715-us-east-1

apt-get update
apt-get install -y python3-venv python3-pip ffmpeg fonts-noto-core wget
wget -q -O /tmp/chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
apt-get install -y /tmp/chrome.deb

mkdir -p /opt/andaaz && cd /opt/andaaz
python3 -m venv venv
venv/bin/pip install -q --upgrade pip boto3
venv/bin/python - <<PY
import boto3
boto3.client("s3", region_name="$REGION").download_file("$BUCKET", "deploy/andaaz-app.tar.gz", "/opt/andaaz/app.tar.gz")
PY
tar xzf app.tar.gz && rm app.tar.gz
venv/bin/pip install -q -r app/requirements.txt

venv/bin/python - <<PY
import boto3
ssm = boto3.client("ssm", region_name="$REGION")
get = lambda n: ssm.get_parameter(Name=n, WithDecryption=True)["Parameter"]["Value"]
with open("/opt/andaaz/app/.env", "w") as f:
    f.write(f"GEMINI_API_KEY={get('/andaaz-se/gemini-api-key')}\n")
    f.write(f"UPLOAD_PASSCODE={get('/andaaz-se/upload-passcode')}\n")
    f.write("AWS_REGION=$REGION\n")
PY
chown -R ubuntu:ubuntu /opt/andaaz
chmod 600 /opt/andaaz/app/.env

cat > /etc/systemd/system/andaaz.service <<'UNIT'
[Unit]
Description=Andaaz Se web app
After=network-online.target
Wants=network-online.target

[Service]
User=ubuntu
WorkingDirectory=/opt/andaaz/app
Environment=HOST=0.0.0.0
Environment=PORT=80
Environment=PDF_BROWSER=/usr/bin/google-chrome
AmbientCapabilities=CAP_NET_BIND_SERVICE
ExecStart=/opt/andaaz/venv/bin/python server.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now andaaz
echo "ANDAAZ SETUP DONE"
