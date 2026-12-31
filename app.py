import hashlib, os, secrets, time, uuid
from pathlib import Path

from dotenv import load_dotenv

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from postgrest.exceptions import APIError
from pydantic import BaseModel, Field
from supabase import create_client

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
MAX_IMAGE = 10 * 1024 * 1024
BUCKET = "artworks"

# The secret key bypasses row level security: it must stay on the server.
sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

def public(row):
    row["image"] = sb.storage.from_(BUCKET).get_public_url(row["image"])
    return row

app = FastAPI(title="Art Auction")

@app.get("/api/artworks")
def artworks():
    rows = sb.rpc("list_artworks", {}).execute().data
    return {"now": int(time.time()), "artworks": [public(r) for r in rows]}

class Bid(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: str = Field(max_length=254, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")
    amount: int = Field(gt=0, le=1_000_000_000)

@app.post("/api/artworks/{art_id}/bids")
def place_bid(art_id: int, bid: Bid):
    try:
        sb.rpc("place_bid", {"p_artwork_id": art_id, "p_name": bid.name.strip(),
                             "p_email": bid.email.strip().lower(), "p_amount": bid.amount}).execute()
    except APIError as e:
        if e.code == "P0001":  # a rule in place_bid() rejected the bid
            raise HTTPException(409, e.message)
        raise
    return {"ok": True}

def hash_password(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def check_admin(password: str):
    # A password changed in the admin panel is stored (hashed) in Supabase.
    # Until then, ADMIN_PASSWORD from the environment is used.
    rows = sb.table("admin_settings").select("salt,password_hash").eq("id", 1).execute().data
    if rows:
        ok = secrets.compare_digest(hash_password(password, bytes.fromhex(rows[0]["salt"])), rows[0]["password_hash"])
    else:
        ok = bool(ADMIN_PASSWORD) and secrets.compare_digest(password.encode(), ADMIN_PASSWORD.encode())
    if not ok:
        raise HTTPException(401, "Wrong admin password")

class NewPassword(BaseModel):
    new_password: str = Field(min_length=8, max_length=100, pattern=r"^[!-~]([ -~]*[!-~])?$")

@app.post("/api/admin/password")
def change_password(body: NewPassword, x_admin_password: str = Header("")):
    check_admin(x_admin_password)
    salt = secrets.token_bytes(16)
    sb.table("admin_settings").upsert(
        {"id": 1, "salt": salt.hex(), "password_hash": hash_password(body.new_password, salt)}).execute()
    return {"ok": True}

@app.post("/api/admin/artworks/{art_id}/close")
def close_bidding(art_id: int, x_admin_password: str = Header("")):
    check_admin(x_admin_password)
    now = int(time.time())
    # Only touches an auction that is still open.
    if not sb.table("artworks").update({"ends_at": now}).eq("id", art_id).gt("ends_at", now).execute().data:
        raise HTTPException(409, "Already closed or not found")
    return {"ok": True}

@app.delete("/api/admin/artworks/{art_id}")
def delete_artwork(art_id: int, x_admin_password: str = Header("")):
    check_admin(x_admin_password)
    rows = sb.table("artworks").delete().eq("id", art_id).execute().data  # its bids go with it
    if not rows:
        raise HTTPException(404, "Artwork not found")
    sb.storage.from_(BUCKET).remove([rows[0]["image"]])
    return {"ok": True}

@app.post("/api/admin/artworks")
def add_artwork(
    title: str = Form(min_length=1, max_length=80), artist: str = Form(min_length=1, max_length=60),
    description: str = Form("", max_length=500), start_price: int = Form(gt=0),
    increment: int = Form(gt=0), days: float = Form(gt=0, le=60),
    image: UploadFile = File(...), x_admin_password: str = Header("")):
    check_admin(x_admin_password)
    blob = image.file.read(MAX_IMAGE + 1)
    if len(blob) > MAX_IMAGE:
        raise HTTPException(413, "Image must be under 10 MB")
    if blob[:3] == b"\xff\xd8\xff": ext = "jpg"
    elif blob[:8] == b"\x89PNG\r\n\x1a\n": ext = "png"
    elif blob[:4] == b"RIFF" and blob[8:12] == b"WEBP": ext = "webp"
    else: raise HTTPException(415, "Use a JPG, PNG or WEBP image")
    name = f"{uuid.uuid4().hex}.{ext}"
    save_artwork(name, blob, {"title": title, "artist": artist, "description": description,
        "start_price": start_price, "increment": increment, "ends_at": int(time.time() + days * 86400)})
    return {"ok": True}

def save_artwork(name: str, blob: bytes, fields: dict):
    kind = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[name.rsplit(".", 1)[1]]
    sb.storage.from_(BUCKET).upload(name, blob, {"content-type": kind})
    try:
        sb.table("artworks").insert({**fields, "image": name}).execute()
    except Exception:
        sb.storage.from_(BUCKET).remove([name])  # do not leave an orphaned image
        raise

@app.get("/api/admin/results")
def results(x_admin_password: str = Header("")):
    check_admin(x_admin_password)
    return sb.rpc("auction_results", {}).execute().data

@app.get("/admin")
def admin_page():
    return FileResponse(BASE / "static" / "admin.html")

app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")