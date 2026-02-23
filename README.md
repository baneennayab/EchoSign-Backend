# EchoSign Backend

FastAPI backend for the EchoSign mobile app. It provides sign-language translation APIs, admin moderation tools, and S3-based video storage.

## What This Backend Does

- Translate input text into sign video sequence metadata
- Accept user video uploads for review (`pending/` workflow)
- Admin dashboard to approve, reject, rename, and manage signs
- Activity tracking and health endpoints for operations
- Cloud storage integration with AWS S3

## Stack

- Python + FastAPI
- Uvicorn / Gunicorn
- Jinja2 templates for admin panel
- Boto3 for AWS S3
- NLTK tokenization
- SpeechRecognition fallback for audio input

## Project Layout

```text
.
|- voice_server.py
|- requirements.txt
|- Dockerfile
|- render.yaml
|- vercel.json
|- templates/
|- static/
|- populate_database.py
|- push_dataset_to_s3.py
```

## Local Setup

1. Clone repo

```bash
git clone https://github.com/baneennayab/EchoSign-Backend.git
cd EchoSign-Backend
```

2. Create and activate venv

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate
```

3. Install dependencies

```bash
pip install -r requirements.txt
```

4. Create `.env`

```env
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key
AWS_DEFAULT_REGION=eu-north-1
S3_BUCKET_NAME=echosignuobs
ADMIN_USER=admin
ADMIN_PASSWORD=admin
```

5. Run backend

```bash
python voice_server.py
```

Server default URL: `http://127.0.0.1:8000`

## Main Endpoints

- `POST /translate` -> text/audio to sign mapping
- `POST /upload` -> upload sign videos for pending review
- `GET /videos` -> list indexed signs
- `GET /health` -> service health
- `GET /login` -> admin login page
- `GET /admin/dashboard` -> moderation dashboard

## Deployment

This repo includes deployment files for:

- Render (`render.yaml`)
- Docker (`Dockerfile`)
- Vercel (`vercel.json`)

## Security Notes

- Never commit `.env`, keys, or private cloud credentials.
- Do not commit runtime artifacts such as `activities.json`, `*.log`, and local test media.
- Configure strong admin credentials before production.

## License

No license file is currently included.
Add a LICENSE file before public redistribution.