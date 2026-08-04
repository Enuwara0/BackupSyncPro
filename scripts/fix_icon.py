import math
from PIL import Image, ImageDraw, ImageOps

def create_rounded_mask(size, radius):
    # Creates a highly smooth rounded rectangle mask (antialised)
    mask = Image.new('L', size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size[0], size[1]), radius=radius, fill=255)
    return mask

def apply_squircle(img_path):
    img = Image.open(img_path).convert("RGBA")
    
    # We want a squircle. A corner radius of about 22% of the width is Apple-like.
    w, h = img.size
    radius = int(w * 0.22)
    
    mask = create_rounded_mask((w, h), radius)
    img.putalpha(mask)
    img.save(img_path, "PNG")

apply_squircle("assets/icon.png")
