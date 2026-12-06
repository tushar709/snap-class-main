import io
import numpy as np
from PIL import Image, ImageOps


def load_rgb_pil_image(source):
    """Load an image from bytes, file-like object, or PIL Image with EXIF orientation applied."""
    if isinstance(source, Image.Image):
        img = source
    elif isinstance(source, (bytes, bytearray)):
        img = Image.open(io.BytesIO(source))
    else:
        raw = source.getvalue() if hasattr(source, "getvalue") else source.read()
        img = Image.open(io.BytesIO(raw))

    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def load_rgb_numpy(source):
    """Load an image source as an EXIF-corrected uint8 RGB numpy array."""
    return np.asarray(load_rgb_pil_image(source), dtype=np.uint8)
