import struct
from base64 import b64encode
from io import BytesIO

import numpy as np
import pytest
from PIL import Image


def jpeg_bytes():
    output = BytesIO()
    Image.new("RGB", (16, 16), (240, 20, 10)).save(output, format="JPEG")
    return output.getvalue()


def test_security_upload_checks_valid_colour_jpeg_decodes_to_bgr():
    from zen_glasses.api.pictures import decode_frame

    picture = decode_frame(b64encode(jpeg_bytes()).decode(), 2 * 1024 * 1024)
    assert picture.shape == (16, 16, 3)
    np.testing.assert_allclose(picture[8, 8], [10, 20, 240], atol=3)


@pytest.mark.parametrize("bad", [b"not jpeg", b"\xff\xd8\xffbroken", jpeg_bytes()[:-8]])
def test_security_upload_checks_refuses_broken_jpeg(bad):
    from zen_glasses.api.pictures import PictureError, decode_frame

    with pytest.raises(PictureError) as error:
        decode_frame(b64encode(bad).decode(), 2 * 1024 * 1024)
    assert error.value.code == "UNSUPPORTED_MEDIA"


@pytest.mark.parametrize(("width", "height"), [(4000, 3001), (65535, 65535)])
def test_security_upload_checks_refuses_header_size_before_decoding(width, height, monkeypatch):
    from zen_glasses.api import pictures

    jpeg = bytearray(jpeg_bytes())
    marker = jpeg.index(b"\xff\xc0")
    struct.pack_into(">HH", jpeg, marker + 5, height, width)

    def must_not_decode(*args, **kwargs):
        pytest.fail("Decoded an oversized picture")

    monkeypatch.setattr(pictures.cv2, "imdecode", must_not_decode)
    with pytest.raises(pictures.PictureError) as error:
        pictures.decode_frame(b64encode(jpeg).decode(), 2 * 1024 * 1024)
    assert error.value.code == "FILE_TOO_LARGE"


def test_security_upload_checks_oversized_header_does_not_emit_jpeg_warning(recwarn):
    from zen_glasses.api.pictures import PictureError, decode_frame

    jpeg = bytearray(jpeg_bytes())
    marker = jpeg.index(b"\xff\xc0")
    struct.pack_into(">HH", jpeg, marker + 5, 10_000, 10_000)
    with pytest.raises(PictureError) as error:
        decode_frame(b64encode(jpeg).decode(), 2 * 1024 * 1024)
    assert error.value.code == "FILE_TOO_LARGE"
    assert not recwarn.list


def test_security_upload_checks_truncated_jpeg_with_embedded_end_marker_is_broken():
    from zen_glasses.api.pictures import PictureError, decode_frame

    jpeg = jpeg_bytes()[:-2]
    # JPEG accepts application segments containing arbitrary bytes, including an end marker.
    jpeg = jpeg[:2] + b"\xff\xe1\x00\x04\xff\xd9" + jpeg[2:]
    with pytest.raises(PictureError) as error:
        decode_frame(b64encode(jpeg).decode(), 2 * 1024 * 1024)
    assert error.value.code == "UNSUPPORTED_MEDIA"
