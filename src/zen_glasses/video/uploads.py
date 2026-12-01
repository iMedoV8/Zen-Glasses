"""Check the first bytes of a video upload."""

MP4_BRANDS = {b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V "}


def has_video_header(prefix: bytes, content_type: str | None) -> bool:
    """Check that the first 12 bytes have a brand matching the declared type."""
    if len(prefix) < 12 or prefix[4:8] != b"ftyp":
        return False
    brand = prefix[8:12]
    if content_type == "video/quicktime":
        return brand == b"qt  "
    return content_type == "video/mp4" and brand in MP4_BRANDS
