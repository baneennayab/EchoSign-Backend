import os
import nltk
import time
import logging
import tempfile
import shutil
import secrets
from datetime import datetime
from fastapi import FastAPI, UploadFile, File, Form, Request, HTTPException, Depends, status
from fastapi.responses import JSONResponse, HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import uvicorn
from dotenv import load_dotenv
import boto3
from nltk.tokenize import word_tokenize
import json

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============ CONFIG ============
AWS_ACCESS_KEY = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
AWS_REGION = os.getenv('AWS_DEFAULT_REGION', 'eu-north-1')
BUCKET_NAME = os.getenv('S3_BUCKET_NAME', 'echosignuobs')

# ============ S3 CLIENT ============
s3_client = None
S3_AVAILABLE = False
try:
    s3_client = boto3.client(
        's3',
        aws_access_key_id=AWS_ACCESS_KEY,
        aws_secret_access_key=AWS_SECRET_KEY,
        region_name=AWS_REGION
    )
    s3_client.head_bucket(Bucket=BUCKET_NAME)
    S3_AVAILABLE = True
    logger.info(f"S3 Connected: {BUCKET_NAME}")
except Exception as e:
    logger.error(f"S3 Failed: {e}")

# ============ SPEECH FALLBACK (VERCEL LITE) ============
speech_recognizer = None

try:
    import speech_recognition as sr
    speech_recognizer = sr.Recognizer()
    logger.info("Google Speech Recognition initialized (Vercel Lite)")
except Exception as e:
    logger.error(f"Speech Recognition initialization failed: {e}")

nltk.download('punkt', quiet=True)

# ============ INDICES ============
video_index = {}    # Approved
pending_index = {}  # Pending

# ============ ACTIVITY LOGGING ============
ACTIVITY_FILE = "activities.json"

class ActivityManager:
    @staticmethod
    def log(action, details, type="info"):
        try:
            logs = []
            if os.path.exists(ACTIVITY_FILE):
                with open(ACTIVITY_FILE, "r") as f:
                    logs = json.load(f)
            
            logs.insert(0, {
                "id": secrets.token_hex(4),
                "timestamp": datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
                "action": action,
                "details": details,
                "type": type
            })
            
            # Keep only last 100 logs
            with open(ACTIVITY_FILE, "w") as f:
                json.dump(logs[:100], f, indent=4)
        except Exception as e:
            logger.error(f"Log failed: {e}")

    @staticmethod
    def get_logs():
        try:
            if os.path.exists(ACTIVITY_FILE):
                with open(ACTIVITY_FILE, "r") as f:
                    return json.load(f)
        except: pass
        return []

def get_public_url(key):
    return f"https://{BUCKET_NAME}.s3.{AWS_REGION}.amazonaws.com/{key}"

def index_s3_files():
    global video_index, pending_index
    if not S3_AVAILABLE: return

    logger.info("Indexing S3...")
    v_idx = {}
    p_idx = {}

    try:
        paginator = s3_client.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=BUCKET_NAME):
            if 'Contents' in page:
                for obj in page['Contents']:
                    key = obj['Key']
                    if not key.endswith('.mp4'): continue
                    
                    if key.startswith('pending/'):
                        filename = key.split('/')[-1]
                        p_idx[key] = {
                            "key": key,
                            "filename": filename,
                            "url": get_public_url(key),
                            "date": obj['LastModified'].strftime('%Y-%m-%dT%H:%M:%SZ'),
                            "size": f"{round(obj['Size']/1024, 1)} KB"
                        }
                    else: 
                        # Any other .mp4 is considered an approved sign
                        filename = key.split('/')[-1]
                        word = filename.replace('.mp4', '').lower().replace('_', ' ').strip()
                        if word:
                            v_idx[word] = {
                                "word": word,
                                "key": key,
                                "url": get_public_url(key),
                                "type": "word" if len(word) > 1 else "letter"
                            }
        
        video_index = v_idx
        pending_index = p_idx
        ActivityManager.log("System Indexed", f"Successfully indexed {len(video_index)} signs and {len(pending_index)} pending reviews.", "info")
        logger.info(f"Indexed: {len(video_index)} Approved, {len(pending_index)} Pending")
    except Exception as e:
        logger.error(f"Index failed: {e}")

# ============ APP ============
app = FastAPI()

# Mount Static
os.makedirs("static", exist_ok=True)
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory=["templates", "."])
os.makedirs("templates", exist_ok=True)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# ============ AUTH HELPER ============
def check_auth(request: Request):
    """Simple check for admin session cookie."""
    if request.cookies.get("admin_session") == "active":
        return True
    return False

# ============ DUPLICATE CHECK ============
def check_duplicate(name: str):
    base_name = name.strip().lower().replace(' ', '_')
    search_word = base_name.replace('_', ' ')
    
    if search_word in video_index: return f"Video '{search_word}' already exists in Approved."
    
    target_filename = f"{base_name}.mp4"
    for p_key in pending_index:
        if p_key.endswith(f"/{target_filename}"): return f"Video '{search_word}' is already in Pending."
    return None

# ============ ROUTES ============

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("admin.html", {
        "request": request, 
        "page": "login",
        "stats": {"approved": 0, "pending": 0, "s3": "N/A", "whisper": "N/A"},
        "pending_videos": [],
        "approved_videos": []
    })

@app.post("/login")
async def login(username: str = Form(...), password: str = Form(...)):
    if username == "admin" and password == "admin":
        response = RedirectResponse(url="/admin", status_code=303)
        # Use more robust cookie settings for Hugging Face/Proxies
        response.set_cookie(
            key="admin_session", 
            value="active", 
            httponly=True, 
            samesite="none", 
            secure=True,
            max_age=3600*24 # 24 hours
        )
        return response
    else:
        return RedirectResponse(url="/login?error=Invalid Credentials", status_code=303)

@app.get("/logout")
def logout():
    response = RedirectResponse(url="/login", status_code=303)
    response.delete_cookie("admin_session", samesite="none", secure=True)
    return response

@app.get("/admin")
async def admin_main(request: Request):
    return RedirectResponse(url="/admin/dashboard")

@app.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request):
    return await render_admin(request, "dashboard")

@app.get("/admin/library", response_class=HTMLResponse)
async def admin_library(request: Request):
    return await render_admin(request, "library")

@app.get("/admin/upload", response_class=HTMLResponse)
async def admin_upload(request: Request):
    return await render_admin(request, "upload")

@app.get("/admin/reviews", response_class=HTMLResponse)
async def admin_reviews(request: Request):
    return await render_admin(request, "reviews")

@app.get("/admin/activity", response_class=HTMLResponse)
async def admin_activity(request: Request):
    return await render_admin(request, "activity")

@app.get("/admin/settings", response_class=HTMLResponse)
async def admin_settings(request: Request):
    return await render_admin(request, "settings")

async def render_admin(request: Request, page: str):
    if not check_auth(request):
        return RedirectResponse("/login")

    error = request.query_params.get("error")
    success = request.query_params.get("success")
    
    approved_list = sorted(list(video_index.values()), key=lambda x: x['word'])
    engine_status = "ACTIVE (Google Cloud)" if speech_recognizer else "INACTIVE"
    
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "page": page,
        "stats": {
            "approved": len(video_index),
            "pending": len(pending_index),
            "s3": "ONLINE" if S3_AVAILABLE else "OFFLINE",
            "whisper": engine_status
        },
        "pending_videos": list(pending_index.values()),
        "approved_videos": approved_list,
        "activities": ActivityManager.get_logs(),
        "error": error,
        "success": success
    })


# --- ACTIONS ---

@app.post("/admin/action")
async def admin_action(request: Request, key: str = Form(...), action: str = Form(...)):
    if not check_auth(request): return RedirectResponse("/login")
    if not S3_AVAILABLE: raise HTTPException(500, "S3 Offline")
    
    try:
        filename = key.split('/')[-1]
        word = filename.replace('.mp4', '').lower().replace('_', ' ')

        if action == "approve":
            s3_client.copy_object(Bucket=BUCKET_NAME, CopySource={'Bucket': BUCKET_NAME, 'Key': key}, Key=filename)
            s3_client.delete_object(Bucket=BUCKET_NAME, Key=key)
            ActivityManager.log("Approved Video", f"Sign '{word}' was approved and added to library.", "success")
            
        elif action == "reject":
            s3_client.delete_object(Bucket=BUCKET_NAME, Key=key)
            ActivityManager.log("Rejected Video", f"Submission '{word}' was rejected and removed.", "error")
            
        index_s3_files()
        return RedirectResponse(url="/admin/reviews?success=Action successful", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/admin/reviews?error={str(e)}", status_code=303)

@app.post("/admin/delete")
async def admin_delete(request: Request, key: str = Form(...)):
    if not check_auth(request): return RedirectResponse("/login")
    if not S3_AVAILABLE: raise HTTPException(500, "S3 Offline")
    
    try:
        filename = key.split('/')[-1]
        word = filename.replace('.mp4', '').lower().replace('_', ' ')
        s3_client.delete_object(Bucket=BUCKET_NAME, Key=key)
        ActivityManager.log("Deleted Video", f"Sign '{word}' was permanently removed from library.", "error")
        index_s3_files()
        return RedirectResponse(url="/admin/library?success=Video deleted successfully", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/admin/library?error={str(e)}", status_code=303)

@app.post("/admin/edit")
async def admin_edit(request: Request, old_key: str = Form(...), new_name: str = Form(...)):
    """Renames file in S3 by Copy + Delete"""
    if not check_auth(request): return RedirectResponse("/login")
    if not S3_AVAILABLE: raise HTTPException(500, "S3 Offline")

    clean_name = new_name.strip().lower().replace(' ', '_')
    clean_name = ''.join(c for c in clean_name if c.isalnum() or c == '_')
    new_filename = f"{clean_name}.mp4"
    
    if new_filename == old_key:
        return RedirectResponse(url="/admin", status_code=303) # No change

    # Check collision
    try:
        s3_client.head_object(Bucket=BUCKET_NAME, Key=new_filename)
        return RedirectResponse(url=f"/admin?error=Name '{new_name}' already taken", status_code=303)
    except:
        pass # Good, doesn't exist

    try:
        # Copy to new name
        s3_client.copy_object(Bucket=BUCKET_NAME, CopySource={'Bucket': BUCKET_NAME, 'Key': old_key}, Key=new_filename)
        # Delete old
        s3_client.delete_object(Bucket=BUCKET_NAME, Key=old_key)
        
        old_word = old_key.replace('.mp4', '').replace('_', ' ')
        ActivityManager.log("Renamed Video", f"Sign '{old_word}' was renamed to '{new_name}'.", "info")
        
        index_s3_files()
        return RedirectResponse(url="/admin/library?success=Video renamed successfully", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/admin/library?error={str(e)}", status_code=303)

@app.post("/admin/upload")
async def admin_upload(request: Request, file: UploadFile = File(...), name: str = Form(...)):
    if not check_auth(request): return RedirectResponse("/login")
    if not S3_AVAILABLE: raise HTTPException(500, "S3 Offline")
    
    err = check_duplicate(name)
    if err: return RedirectResponse(url=f"/admin?error={err}", status_code=303)
    
    clean_name = name.strip().lower().replace(' ', '_')
    clean_name = ''.join(c for c in clean_name if c.isalnum() or c == '_')
    filename = f"{clean_name}.mp4"

    try:
        content = await file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
            tmp.write(content)
            temp_path = tmp.name
        s3_client.upload_file(temp_path, BUCKET_NAME, filename, ExtraArgs={'ContentType': 'video/mp4'})
        os.unlink(temp_path)
        index_s3_files()
        return RedirectResponse(url="/admin/upload?success=Video uploaded successfully", status_code=303)
    except Exception as e:
        return RedirectResponse(url=f"/admin/upload?error={str(e)}", status_code=303)

@app.get("/api/pending")
async def get_pending_api(request: Request):
    if not check_auth(request): return JSONResponse({"error": "Unauthorized"}, 401)
    return list(pending_index.values())

# ============ MOBILE API ============
@app.post("/upload")
async def mobile_upload(file: UploadFile = File(...), name: str = Form(...)):
    if not S3_AVAILABLE: raise HTTPException(500, "S3 Offline")
    
    err = check_duplicate(name)
    if err: raise HTTPException(400, err)
    
    clean_name = name.strip().lower().replace(' ', '_')
    clean_name = ''.join(c for c in clean_name if c.isalnum() or c == '_')
    filename = f"{clean_name}.mp4"
    key = f"pending/{filename}"

    try:
        content = await file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp4") as tmp:
            tmp.write(content)
            temp_path = tmp.name
        s3_client.upload_file(temp_path, BUCKET_NAME, key, ExtraArgs={'ContentType': 'video/mp4'})
        os.unlink(temp_path)
        
        global pending_index
        pending_index[key] = {
             "key": key,
             "filename": filename,
             "url": get_public_url(key),
             "date": datetime.utcnow().strftime('%Y-%m-%dT%H:%M:%SZ'),
             "size": "New"
        }
        return {"message": "Video uploaded for review!", "status": "pending"}
    except Exception as e:
        raise HTTPException(500, str(e))

@app.get("/")
def home(request: Request):
    if check_auth(request): return RedirectResponse("/admin")
    return RedirectResponse("/login")

@app.post("/translate")
async def translate(sentence: str = Form(None), audio: UploadFile = File(None)):
    text = ""
    # Only try whisper if audio is present AND model loaded
    # Only try whisper if audio is present AND model loaded
    if audio:
        try:
            content = await audio.read()
            # If we utilize Google Speech Recognition, it prefers PCM WAV.
            # We save the uploaded file to a temporary location first.
            suffix = os.path.splitext(audio.filename)[1] if audio.filename else ".wav"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(content)
                temp_path = tmp.name
                
            final_path = temp_path
            
            # Conversion: Use MoviePy/FFmpeg to ensure we have a valid PCM WAV
            try:
                try:
                    from moviepy.editor import AudioFileClip
                except ImportError:
                    from moviepy import AudioFileClip
                
                import imageio_ffmpeg
                
                # Check if we need to set ffmpeg binary path explicitly
                ffmpeg_bin = imageio_ffmpeg.get_ffmpeg_exe()
                logger.info(f"Using FFmpeg binary: {ffmpeg_bin}")
                
                wav_path = temp_path + ".converted.wav"
                # Load audio
                clip = AudioFileClip(temp_path)
                # Write specifically as PCM WAV
                clip.write_audiofile(wav_path, codec='pcm_s16le', logger=None)
                clip.close()
                final_path = wav_path
            except Exception as e:
                logger.error(f"Post-processing audio failed: {e}")
                # We still try with the original final_path (which might already be a WAV)
                pass
            
            if speech_recognizer:
                # Google Speech (Now receives a valid WAV from MoviePy)
                try:
                    with sr.AudioFile(final_path) as source:
                        audio_data = speech_recognizer.record(source)
                        text = speech_recognizer.recognize_google(audio_data)
                except sr.UnknownValueError:
                     logger.warning("Google Speech could not understand audio")
                     # If we have sentence, we can ignore this error
                     if not sentence:
                         return {"error": "Could not understand audio. Please speak clearly.", "videos": []}
                except sr.RequestError as e:
                     logger.error(f"Google Speech error: {e}")
                     if not sentence:
                         return {"error": "Speech service unavailable.", "videos": []}
            
            # Cleanup
            if os.path.exists(temp_path): os.unlink(temp_path)
            if os.path.exists(final_path) and final_path != temp_path: os.unlink(final_path)
            
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            # Don't return error immediately, maybe they sent text too? 
            # But if audio was main intent, let them know.
            if not sentence:
                return {"error": f"Transcription failed: {str(e)}", "videos": []}
    
    if sentence:
        text = sentence.strip() if not text else text + " " + sentence.strip()

    if not text: return {"transcribed_text": "", "keywords": [], "videos": []}

    processed = text.capitalize()
    
    # Tokenize everything but keep it simple
    try:
        raw_tokens = word_tokenize(text)
    except Exception:
        raw_tokens = text.split()
        
    videos = []
    interpreted_keywords = []

    for token in raw_tokens:
        word = token.lower().strip()
        if not word: continue
        
        # 1. Check if full word exists
        if word in video_index:
            videos.append(video_index[word])
            interpreted_keywords.append(token)
        else:
            # 2. Break down into letters (Finger-spelling)
            # This ensures EVERY word has a representation
            found_any_letter = False
            for char in word:
                if char in video_index:
                    v = video_index[char].copy()
                    v['type'] = 'letter'
                    v['word'] = char.upper()
                    videos.append(v)
                    found_any_letter = True
            
            if found_any_letter:
                interpreted_keywords.append(token)
            elif word.isalnum():
                # Even if no letters found (rare), still count as keyword for UI
                interpreted_keywords.append(token)
                    
    return {"transcribed_text": processed, "keywords": interpreted_keywords, "videos": videos}

@app.get("/")
def read_root():
    return {"message": "EchoSign API is running", "engine": "Active"}

@app.get("/health")
def health():
    return {"status": "ok", "indexed": len(video_index)}

@app.on_event("startup")
async def startup():
    # Download NLTK data for production
    try:
        import nltk
        nltk.download('punkt', quiet=True)
        nltk.download('punkt_tab', quiet=True)
    except:
        pass
    index_s3_files()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)), reload=True)