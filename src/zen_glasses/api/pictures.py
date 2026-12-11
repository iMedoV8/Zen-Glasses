"""Check headset pictures before decoding pixels."""

import warnings
from base64 import b64decode
from binascii import Error as Base64Error
from collections.abc import Callable
from io import BytesIO

import cv2
import numpy as np
from PIL import Image

from zen_glasses.api.messages import ErrorCode

MAX_FRAME_PIXELS = 12_000_000


class PictureError(Exception):
    def __init__(self, code: ErrorCode, message: str):
        super().__init__(message)
        self.code = code


def frame_bytes(jpeg_b64: str, max_bytes: int) -> bytes:
    # Check encoded length before allocating the decoded bytes.
    size_error = "The picture exceeds the frame size limit."
    if len(jpeg_b64) > 4 * ((max_bytes + 2) // 3):
        raise PictureError("FILE_TOO_LARGE", size_error)
    try:
        picture = b64decode(jpeg_b64, validate=True)
    except (Base64Error, ValueError):
        raise PictureError("UNSUPPORTED_MEDIA", "Send a JPEG picture encoded as base64.") from None
    if len(picture) > max_bytes:
        raise PictureError("FILE_TOO_LARGE", size_error)
    if not picture.startswith(b"\xff\xd8\xff"):
        raise PictureError("UNSUPPORTED_MEDIA", "Send a JPEG picture.")
    return picture


def decode_frame(
    jpeg_b64: str, max_bytes: int, remember: Callable[[bytes], None] | None = None
) -> np.ndarray:
    picture = frame_bytes(jpeg_b64, max_bytes)
    unsupported = "Send a complete JPEG picture."
    size_error = "The picture exceeds the 12-megapixel limit."
    try:
        # Pillow reads JPEG dimensions here without loading the pixels.
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(picture), formats=["JPEG"]) as header:
                if header.width * header.height > MAX_FRAME_PIXELS:
                    raise PictureError("FILE_TOO_LARGE", size_error)
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise PictureError("FILE_TOO_LARGE", size_error) from None
    except (OSError, ValueError, SyntaxError):
        raise PictureError("UNSUPPORTED_MEDIA", unsupported) from None

    if b"\xff\xd9" not in picture:
        raise PictureError("UNSUPPORTED_MEDIA", unsupported)
    try:
        frame = cv2.imdecode(np.frombuffer(picture, dtype=np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        raise PictureError("UNSUPPORTED_MEDIA", unsupported) from None
    if frame is None:
        raise PictureError("UNSUPPORTED_MEDIA", unsupported)
    if remember is not None:
        remember(picture)
    return frame
