"""Register materialized, authorized images from any connector; no network fetch."""
import hashlib
from pathlib import Path
from datetime import date
from urllib.parse import urlparse

MAX_IMAGE_BYTES=25*1024*1024
SOURCES={"drive","dropbox","upload","listing_gallery","mls_export","library"}

def register_image(path,*,source_type,source_ref,kind,captured_on=None,source_url=None):
    if source_type not in SOURCES or not isinstance(source_ref,str) or not source_ref.strip():
        raise ValueError("Explicit original source type and reference required")
    if kind not in {"photo","floorplan"}:
        raise ValueError("Register individual photos or floor plans; videos need extracted frames")
    if captured_on is not None:
        date.fromisoformat(captured_on)
    if source_url is not None:
        u=urlparse(source_url)
        if u.scheme!="https" or not u.hostname or u.username or u.password:
            raise ValueError("Invalid original source URL")
    p=Path(path)
    if not 0<p.stat().st_size<=MAX_IMAGE_BYTES:
        raise ValueError("Image missing or exceeds size limit")
    data=p.read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16]==b"IHDR" and len(data)>24:
        width=int.from_bytes(data[16:20],"big");height=int.from_bytes(data[20:24],"big")
        if not width or not height:
            raise ValueError("Invalid PNG dimensions")
        mime="image/png"
    elif data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        mime="image/jpeg";width=height=None
    else:
        raise ValueError("Unsupported image or non-image response")
    digest=hashlib.sha256(data).hexdigest()
    return {"id":"image-"+digest,"sha256":digest,"source_type":source_type,"source_ref":source_ref,
            "source_url":source_url,"kind":kind,"captured_on":captured_on,"mime_type":mime,
            "byte_count":len(data),"width":width,"height":height,"retrieval_status":"materialized_header_checked",
            "note":"Bytes and header verified; actual visual review is a separate agent action."}
