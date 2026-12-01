import asyncio
import stat
from threading import Event
from types import SimpleNamespace

import pytest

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


async def chunks(*parts):
    for part in parts:
        yield part


@pytest.mark.parametrize(
    "name", ["path/" + "a" * 32 + ".mp4", "..", "A" * 32 + ".mp4", "a" * 32 + ".mov", "a" * 32 + ".mp4\n"]
)
def test_security_upload_checks_rejects_invalid_reserved_name(tmp_path, name):
    from zen_glasses.video.uploads import save_upload

    directory = tmp_path / "videos"

    async def unread():
        pytest.fail("An invalid filename read an upload.")
        yield b""

    with pytest.raises(ValueError, match="Invalid upload name"):
        asyncio.run(save_upload(unread(), MP4, directory, file_name=name))
    assert list(tmp_path.iterdir()) == []


def test_security_upload_checks_does_not_delete_reserved_name_collision(tmp_path):
    from zen_glasses.video.uploads import save_upload

    path = tmp_path / ("a" * 32 + ".mp4")
    path.write_bytes(b"original")
    with pytest.raises(FileExistsError):
        asyncio.run(save_upload(chunks(file_start(b"isom")), MP4, tmp_path, file_name=path.name))
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == b"original"


@pytest.mark.parametrize("extra", [0, 1])
def test_security_upload_checks_counts_received_bytes(tmp_path, monkeypatch, extra):
    from zen_glasses.video import uploads
    from zen_glasses.video.uploads import save_upload

    monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", 20)
    real_header_check = uploads.has_video_header

    def check_bytes(prefix, content_type):
        assert type(prefix) is bytes
        return real_header_check(prefix, content_type)

    monkeypatch.setattr(uploads, "has_video_header", check_bytes)
    directory = tmp_path / "videos"
    body = file_start(b"isom") + b"x" * (8 + extra)
    incoming = chunks(bytearray(body[:6]), bytearray(body[6:13]), body[13:])
    if extra:
        with pytest.raises(uploads.UploadTooLarge):
            asyncio.run(save_upload(incoming, MP4, directory))
        assert list(directory.iterdir()) == []
    else:
        path = asyncio.run(save_upload(incoming, MP4, directory))
        assert path.suffix == ".mp4" and len(path.stem) == 32
        assert path.read_bytes() == body
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.parametrize("failure", ["disconnect", "timeout", "disk", "short", "type"])
def test_privacy_no_video_stored_deletes_uploads(tmp_path, monkeypatch, failure):
    from zen_glasses.video import uploads
    from zen_glasses.video.uploads import save_upload

    directory = tmp_path / "videos"
    now = 0

    async def incoming():
        nonlocal now
        if failure == "short":
            yield b"ftyp"
            return
        if failure == "type":
            yield file_start(b"qt  ")
            return
        yield file_start(b"isom")
        assert len(list(directory.iterdir())) == 1
        if failure == "disconnect":
            raise ConnectionError("Disconnected")
        if failure == "timeout":
            now = 3600
        yield b"more"

    if failure == "disk":
        real_write = uploads._UploadFile.write

        def fail_write(self, *parts):
            real_write(self, *parts)
            if parts == (b"more",):
                raise OSError("Disk failed")

        monkeypatch.setattr(uploads._UploadFile, "write", fail_write)

    error = {
        "disconnect": ConnectionError,
        "timeout": TimeoutError,
        "disk": OSError,
        "short": uploads.InvalidVideoType,
        "type": uploads.InvalidVideoType,
    }[failure]
    with pytest.raises(error):
        asyncio.run(save_upload(incoming(), MP4, directory, clock=lambda: now))
    assert not directory.exists() or list(directory.iterdir()) == []


@pytest.mark.parametrize("cancel", [False, True])
def test_speed_4_fps_slow_save_does_not_block_messages(tmp_path, monkeypatch, cancel):
    from zen_glasses.video import uploads
    from zen_glasses.video.uploads import save_upload

    directory = tmp_path / "videos"
    real_write = uploads._UploadFile.write
    release = Event()

    async def run():
        loop = asyncio.get_running_loop()
        writing = asyncio.Event()

        def slow_write(self, *parts):
            real_write(self, *parts)
            loop.call_soon_threadsafe(writing.set)
            assert release.wait(3), "Event loop did not respond during the write"

        monkeypatch.setattr(uploads._UploadFile, "write", slow_write)
        task = asyncio.create_task(save_upload(chunks(file_start(b"isom")), MP4, directory))
        try:
            await asyncio.wait_for(writing.wait(), 5)
            assert not task.done()
            if cancel:
                task.cancel()
                tick = asyncio.Event()
                loop.call_soon(tick.set)
                await tick.wait()
                assert not task.done()
                assert len(list(directory.iterdir())) == 1
        finally:
            release.set()
        if cancel:
            with pytest.raises(asyncio.CancelledError):
                await task
            assert list(directory.iterdir()) == []
        else:
            assert (await task).read_bytes() == file_start(b"isom")

    asyncio.run(run())


def test_privacy_no_video_stored_cleans_up_only_generated_uploads(tmp_path):
    from zen_glasses.video.uploads import delete_upload, remove_leftover_uploads

    directory = tmp_path / "videos"
    directory.mkdir()
    leftover = directory / ("a" * 32 + ".mp4")
    leftover.write_bytes(b"fake")
    other = directory / "keep.mp4"
    other.write_bytes(b"keep")
    link = directory / ("b" * 32 + ".mp4")
    link.symlink_to(other)
    remove_leftover_uploads(directory)

    assert list(directory.iterdir()) == [other]
    assert other.read_bytes() == b"keep"
    delete_upload(leftover)
    with pytest.raises(ValueError):
        delete_upload(other)
    folder_link = tmp_path / "folder-link"
    folder_link.symlink_to(directory)
    leftover.write_bytes(b"fake")
    with pytest.raises(OSError):
        remove_leftover_uploads(folder_link)
    assert leftover.exists()


@pytest.mark.parametrize("as_link", [False, True])
def test_security_upload_checks_never_replaces_existing_upload(tmp_path, monkeypatch, as_link):
    from zen_glasses.video import uploads
    from zen_glasses.video.uploads import save_upload

    directory = tmp_path / "videos"
    directory.mkdir()
    name = "0" * 32
    path = directory / f"{name}.mp4"
    original = tmp_path / "original" if as_link else path
    original.write_bytes(b"existing")
    if as_link:
        path.symlink_to(original)
    monkeypatch.setattr(uploads, "uuid4", lambda: SimpleNamespace(hex=name))

    with pytest.raises(FileExistsError):
        asyncio.run(save_upload(chunks(file_start(b"isom")), MP4, directory))
    assert path.is_symlink() == as_link
    assert path.read_bytes() == b"existing"
