# EchoSign - Sign Language Backend Admin Panel

EchoSign is a robust backend system built with FastAPI, designed to manage a sign language video library and provide AI-powered translation from speech/text to sign language videos. It integrates seamless storage with AWS S3 and utilizes advanced NLP for accurate translation.

## 🚀 Features

- **Admin Dashboard**: Comprehensive interface for managing approved and pending sign language videos.
- **S3 Integration**: Seamless video storage and retrieval using Amazon S3.
- **AI-Powered Translation**: 
  - Converts text to sign language video sequences.
  - Converts speech to sign language (via Google Speech Recognition fallback).
- **Video Management**: 
  - Upload, edit, rename, and delete videos.
  - Approval workflow for user-submitted videos.
- **RESTful API**: Clean API endpoints for mobile application integration.
- **Modern UI**: Sleek, responsive admin interface with daily stats and activity logs.

## 🛠 Tech Stack

- **Backend**: Python, FastAPI, Uvicorn
- **Frontend (Admin)**: HTML5, CSS3 (Modern Glassmorphism Design), Jinja2 Templates
- **Storage**: AWS S3 (via Boto3)
- **AI/NLP**: NLTK (Tokenization), Google Speech Recognition
- **Media Processing**: MoviePy (Audio conversion)
- **Deployment**: Ready for Render, Vercel, or Docker

## 🔧 Installation

1. **Clone the repository**:
   ```bash
   git clone https://github.com/baneennayab/signlanguageadmin.git
   cd signlanguageadmin
   ```

2. **Set up a virtual environment**:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Environment Variables**:
   Create a `.env` file in the root directory and add your credentials:
   ```env
   AWS_ACCESS_KEY_ID=your_access_key
   AWS_SECRET_ACCESS_KEY=your_secret_key
   AWS_DEFAULT_REGION=your_region
   S3_BUCKET_NAME=your_bucket_name
   ADMIN_USER=admin
   ADMIN_PASSWORD=admin
   ```

5. **Run the server**:
   ```bash
   python voice_server.py
   ```
   Access the admin panel at `http://localhost:8000/login`.

## 📂 Project Structure

- `voice_server.py`: Main FastAPI application and API routes.
- `templates/`: Admin panel HTML templates.
- `static/`: CSS, JS, and image assets.
- `requirements.txt`: Project dependencies.
- `Dockerfile`: Containerization configuration.
- `render.yaml`: Configuration for Render.com deployment.

## 📦 API Endpoints

- `POST /translate`: Converts text or audio to sign language videos.
- `POST /upload`: Allows mobile app to upload sign language videos for review.
- `GET /health`: Health check endpoint.
- `/admin/*`: Admin dashboard routes.

## 📄 License

This project is licensed under the MIT License.
