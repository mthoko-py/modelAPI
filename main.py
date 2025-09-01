import shutil
import subprocess
import os
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# ------------------------
# CONFIG
# ------------------------

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Be strict in production!
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = "C:/Users/Mthokon/pifuhd"
UPLOAD_DIR = os.path.join(BASE_DIR, "sample_images")
OUTPUT_DIR = os.path.join(BASE_DIR, "results", "pifuhd_final", "recon")
CHECKPOINT_PATH = os.path.join(BASE_DIR, "checkpoints", "pifuhd.pt")
TEXTURE_SCRIPT = os.path.join(BASE_DIR, "project_texture_blender.py")
BLENDER_PATH = r"C:\Users\Mthokon\Desktop\blender-3.6.12-windows-x64\blender.exe"

# ✅ Serve results folder statically
app.mount("/static", StaticFiles(directory=OUTPUT_DIR), name="static")

# ------------------------
# ROUTES
# ------------------------

@app.post("/upload-image/")
async def upload_image(file: UploadFile = File(...)):
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Clear old images
    for old_file in os.listdir(UPLOAD_DIR):
        if old_file.endswith((".png", ".jpg", ".jpeg")):
            os.remove(os.path.join(UPLOAD_DIR, old_file))

    # Extract name (without extension)
    stem = Path(file.filename).stem
    ext = Path(file.filename).suffix
    safe_name = stem.replace(" ", "_")  # Optional: clean up name

    image_path = os.path.join(UPLOAD_DIR, f"{safe_name}{ext}")
    with open(image_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Run PIFuHD
    result = subprocess.run([
        "python", "-m", "apps.simple_test",
        "-c", CHECKPOINT_PATH,
        "-i", UPLOAD_DIR,
        "-r", "256"
    ], cwd=BASE_DIR, capture_output=True, text=True)

    print("\U0001F4E6 PIFuHD stdout:", result.stdout)
    print("\U0001F4E6 PIFuHD stderr:", result.stderr)

    output_obj_path = os.path.join(OUTPUT_DIR, f"result_{safe_name}_256.obj")
    output_glb_path = os.path.join(OUTPUT_DIR, f"result_{safe_name}_256.glb")

    if not os.path.exists(output_obj_path):
        raise HTTPException(status_code=404, detail=f"❌ OBJ not found: {output_obj_path}")

    # ✅ Use cropped image (saved by EvalWPoseDataset) for better color retention
    cropped_path = os.path.join(UPLOAD_DIR, f"{safe_name}_cropped_texture.jpg")

    conversion = subprocess.run([
        BLENDER_PATH,
        "--background",
        "--python", TEXTURE_SCRIPT,
        "--", output_obj_path, cropped_path, output_glb_path
    ], capture_output=True, text=True)

    print("\U0001F3A8 Blender stdout:", conversion.stdout)
    print("\U0001F3A8 Blender stderr:", conversion.stderr)

    if conversion.returncode != 0:
        raise HTTPException(status_code=500, detail="❌ Blender GLB conversion failed")

    return {"url": f"/static/result_{safe_name}_256.glb"}

@app.get("/download-glb/{filename}")
def download_glb(filename: str):
    glb_path = os.path.join(OUTPUT_DIR, f"result_{filename}_256.glb")
    if not os.path.exists(glb_path):
        raise HTTPException(status_code=404, detail="GLB not found")
    return FileResponse(
        glb_path,
        media_type="model/gltf-binary",
        filename=f"result_{filename}_256.glb",
        headers={"Content-Disposition": f'attachment; filename="result_{filename}_256.glb"'}
    )

@app.get("/download-obj/{filename}")
def download_obj(filename: str):
    obj_path = os.path.join(OUTPUT_DIR, f"result_{filename}_256.obj")
    if not os.path.exists(obj_path):
        raise HTTPException(status_code=404, detail="OBJ not found")
    return StreamingResponse(open(obj_path, "rb"), media_type="text/plain")
