"""Render conceptual overlays on an original local floor-plan image."""
import base64
from html import escape
from pathlib import Path
from filter_deals import number

def annotate(image, width, height, zones):
    if not isinstance(image,bytes) or not image:
        raise ValueError("Original image bytes required")
    mime = "image/png" if image.startswith(b"\x89PNG\r\n\x1a\n") else "image/jpeg" if image.startswith(b"\xff\xd8\xff") else None
    if not mime or not number(width) or not number(height) or not width or not height:
        raise ValueError("PNG/JPEG and actual image dimensions required")
    encoded = base64.b64encode(image).decode("ascii")
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height+42}">',
             f'<image href="data:{mime};base64,{encoded}" width="{width}" height="{height}"/>']
    for z in zones:
        x,y,w,h = (z.get(k) for k in ("x","y","width","height"))
        if not all(number(v) for v in (x,y,w,h)) or not w or not h or x+w>1 or y+h>1 or not z.get("label"):
            raise ValueError("Zone requires bounded normalized coordinates and label")
        color = "#1766b5" if z.get("kind") == "bathroom" else "#16824a"
        parts.append(f'<rect x="{x*width}" y="{y*height}" width="{w*width}" height="{h*height}" fill="{color}" fill-opacity=".2" stroke="{color}" stroke-width="3" stroke-dasharray="7 4"/>')
        parts.append(f'<text x="{x*width+3}" y="{y*height+16}" font-size="14" font-weight="bold" fill="{color}" stroke="white" stroke-width=".5">{escape(str(z["label"]))}</text>')
    parts.append(f'<text x="8" y="{height+24}" font-size="14" fill="#333">Conceptual proposal only - dimensions, code and feasibility unverified</text></svg>')
    return "\n".join(parts)

if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image",type=Path)
    parser.add_argument("zones",type=Path)
    parser.add_argument("--width",type=int,required=True)
    parser.add_argument("--height",type=int,required=True)
    parser.add_argument("--output",type=Path,required=True)
    a=parser.parse_args()
    a.output.write_text(annotate(a.image.read_bytes(),a.width,a.height,json.loads(a.zones.read_text())))
