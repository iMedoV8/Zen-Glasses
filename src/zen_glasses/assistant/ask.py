"""Prepare a single current-view picture for an explicit ask."""

from io import BytesIO

from PIL import Image, ImageOps


def prepare_picture(jpeg: bytes) -> bytes:
    with Image.open(BytesIO(jpeg), formats=["JPEG"]) as picture:
        ImageOps.exif_transpose(picture, in_place=True)
        picture.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        output = BytesIO()
        # Write only the pixels into a new JPEG, without the input's metadata.
        pixels = picture.convert("RGB")
        pixels.info.clear()
        pixels.save(output, format="JPEG")
        return output.getvalue()
