"""Photo Try-On Application — накладывает одежду с одного фото на другое."""

import os, uuid, logging, cv2, numpy as np
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("photo-tryon")

app = FastAPI(title="Photo Try-On", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

UPLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")
RESULT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(RESULT_DIR, exist_ok=True)

@app.get("/")
async def root():
    html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates", "index.html")
    return FileResponse(html_path) if os.path.exists(html_path) else {"message": "API running"}

def resize(img, max_w=1024, max_h=1024):
    h, w = img.shape[:2]
    if w > max_w or h > max_h:
        r = min(max_w/w, max_h/h)
        return cv2.resize(img, (int(w*r), int(h*r)), cv2.INTER_AREA)
    return img

def overlay(bg, fg, x=0, y=0):
    bg_h, bg_w = bg.shape[:2]
    fg_h, fg_w = fg.shape[:2]
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(bg_w, x+fg_w), min(bg_h, y+fg_h)
    if x1 >= x2 or y1 >= y2: return bg
    fx1, fy1 = max(0, -x), max(0, -y)
    fx2, fy2 = fx1 + (x2-x1), fy1 + (y2-y1)
    fg_crop = fg[fy1:fy2, fx1:fx2]
    if fg_crop.size == 0: return bg
    if fg_crop.shape[2] == 4:
        alpha = fg_crop[:,:,3]/255.0; beta = 1-alpha; fg_rgb = fg_crop[:,:,:3]
    else:
        alpha = np.ones(fg_crop.shape[:2], dtype=float); beta = np.zeros_like(alpha); fg_rgb = fg_crop
    y1b, x1b = max(0, -y), max(0, -x)
    background = bg.copy()
    background[y1:y2, x1:x2] = (alpha[...,None]*fg_rgb + beta[...,None]*background[y1:y2, x1:x2]).astype(np.uint8)
    return background

@app.post("/upload-person/")
async def upload_person(file: UploadFile = File(...)):
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if img is None: raise HTTPException(400, "Bad person image")
    fn = f"person_{uuid.uuid4().hex}{os.path.splitext(file.filename)[1]}"
    cv2.imwrite(os.path.join(UPLOAD_DIR, fn), img)
    return {"filename": fn}

@app.post("/upload-clothes/")
async def upload_clothes(file: UploadFile = File(...)):
    contents = await file.read()
    nparr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(nparr, cv2.IMREAD_UNCHANGED)
    if img is None: raise HTTPException(400, "Bad clothes image")
    if img.shape[2] == 3:
        alpha = np.full(img.shape[:2], 255, dtype=np.uint8)
        img = cv2.merge([img, alpha])
    fn = f"clothes_{uuid.uuid4().hex}{os.path.splitext(file.filename)[1]}"
    cv2.imwrite(os.path.join(UPLOAD_DIR, fn), img)
    return {"filename": fn}

@app.post("/try-on/")
async def try_on(person: str = File(...), clothes: str = File(...)):
    bg_path = os.path.join(UPLOAD_DIR, person)
    fg_path = os.path.join(UPLOAD_DIR, clothes)
    if not os.path.exists(bg_path) or not os.path.exists(fg_path):
        raise HTTPException(404, "File not found")
    bg = cv2.imread(bg_path)
    fg = cv2.imread(fg_path, cv2.IMREAD_UNCHANGED)
    if bg is None or fg is None: raise HTTPException(400, "Read error")
    bg = resize(bg); fg = resize(fg, max_w=bg.shape[1], max_h=bg.shape[0])
    fg = cv2.resize(fg, (int(fg.shape[1]*0.8), int(fg.shape[0]*1.2)), cv2.INTER_AREA)
    result = overlay(bg, fg, int(bg.shape[1]*0.1), int(bg.shape[0]*-0.1))
    out = f"result_{uuid.uuid4().hex}.jpg"
    cv2.imwrite(os.path.join(RESULT_DIR, out), result)
    return {"result": out}