"""Adds three sample artworks so you can try the site. Delete them in the Supabase dashboard."""
import struct, time, zlib
from app import save_artwork, sb

def png(bg, fg, shape, w=400, h=500):
    rows = b""
    for y in range(h):
        rows += b"\0" + b"".join(bytes(fg if shape(x, y) else bg) for x in range(w))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))

samples = [
    ("Evening Sun", 800, (232, 168, 92), (150, 52, 38), lambda x, y: (x-200)**2 + (y-200)**2 < 110**2),
    ("Blue Hills", 1200, (198, 214, 222), (38, 72, 100), lambda x, y: y > 300 + ((x % 260) - 130)**2 / 140),
    ("Crossing", 500, (232, 226, 210), (54, 88, 62), lambda x, y: abs(x-150) < 30 or abs(y-320) < 30),
]
if sb.table("artworks").select("id").limit(1).execute().data:
    raise SystemExit("Artworks already exist; nothing added.")
for i, (title, price, bg, fg, shape) in enumerate(samples):
    save_artwork(f"sample{i}-{int(time.time())}.png", png(bg, fg, shape), {
        "title": title, "artist": "Sample Artist", "description": "Sample listing.",
        "start_price": price, "increment": 50, "ends_at": int(time.time()) + (i+2)*86400})
print("Added 3 sample artworks.")
