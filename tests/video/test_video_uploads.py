MP4_BRANDS = (b"isom", b"iso2", b"iso3", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ")
MP4 = "video/mp4"
MOV = "video/quicktime"


def file_start(brand):
    return b"\x00\x00\x00\x18ftyp" + brand


def test_security_upload_checks_accepts_only_mp4_and_mov_starts():
    from zen_glasses.video.uploads import has_video_header

    for brand in MP4_BRANDS:
        assert has_video_header(file_start(brand), MP4), brand
        assert not has_video_header(file_start(brand), MOV), brand
    assert has_video_header(file_start(b"qt  "), MOV)
    assert not has_video_header(file_start(b"qt  "), MP4)

    for content_type, brand in ((MP4, b"isom"), (MOV, b"qt  ")):
        start = file_start(brand)
        for length in range(len(start)):
            assert not has_video_header(start[:length], content_type), length
        assert has_video_header(start + b"\x00\x00\x00\x00", content_type)
        assert not has_video_header(start, "application/octet-stream")
        assert not has_video_header(start, None)

    fake_starts = (
        b"RIFF\x04\x00\x00\x00AVI ",
        file_start(b"heic"),
        file_start(b"avif"),
        file_start(b"M4A "),
        b"#EXTM3U\n#EXTINF:1,\nclip.mp4\n",
        b"\x00\x00\x00\x18moovisom",
        file_start(b"fake") + b"\x00\x00\x00\x00isom",
    )
    for start in fake_starts:
        assert not has_video_header(start, MP4), start
        assert not has_video_header(start, MOV), start
