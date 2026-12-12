import asyncio
import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from zen_glasses.api import messages
from zen_glasses.api.app import create_app
from zen_glasses.config import load_settings

STATIC = Path(__file__).resolve().parents[2] / "src/zen_glasses/api/static"
PAGE_ADDRESSES = {
    "/pair": "text/html",
    "/pair/": "text/html",
    "/pair/pair.css": "text/css",
    "/pair/pair.js": "text/javascript",
    "/css/glass.css": "text/css",
    "/css/fonts.css": "text/css",
    "/fonts/BarlowSemiCondensed-Regular.ttf": "font/ttf",
    "/fonts/BarlowSemiCondensed-Medium.ttf": "font/ttf",
    "/fonts/BarlowSemiCondensed-SemiBold.ttf": "font/ttf",
    "/fonts/BarlowSemiCondensed-Bold.ttf": "font/ttf",
    "/js/api.js": "text/javascript",
    "/headset": "text/html",
    "/headset/": "text/html",
    "/headset/headset.css": "text/css",
    "/headset/headset.js": "text/javascript",
    "/headset/manifest.webmanifest": "application/manifest+json",
    "/headset/maths.js": "text/javascript",
    "/headset/camera.js": "text/javascript",
    "/headset/mirror.js": "text/javascript",
    "/headset/cards.js": "text/javascript",
    "/headset/voice.js": "text/javascript",
    "/headset/diag.js": "text/javascript",
    "/headset/audio-worklet.js": "text/javascript",
    "/js/live.js": "text/javascript",
    "/audience": "text/html",
    "/audience/": "text/html",
    "/audience/audience.css": "text/css",
    "/audience/audience.js": "text/javascript",
    "/memory": "text/html",
    "/memory/": "text/html",
    "/memory/memory.css": "text/css",
    "/memory/memory.js": "text/javascript",
    "/home/home.css": "text/css",
    "/home/home.js": "text/javascript",
}


@pytest.fixture
def page_client():
    return TestClient(
        create_app(load_settings()),
        base_url="https://testserver",
        client=("192.168.1.20", 50000),
        follow_redirects=False,
    )


@pytest.mark.parametrize("address, media_type", PAGE_ADDRESSES.items())
def test_security_pairing_code_public_files(page_client, address, media_type):
    response = page_client.get(address)
    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == media_type
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-cache"


def test_easy_readable_cards_font_is_served_locally(page_client):
    response = page_client.get("/css/fonts.css")
    assert response.status_code == 200
    css = re.sub(r"/\*.*?\*/", "", response.text, flags=re.DOTALL)
    assert "http" not in css.lower()
    assert "//" not in css

    urls = re.findall(r"\burl\(\s*([^)]*?)\s*\)", css, flags=re.IGNORECASE)
    public_fonts = {
        f'"{address}"' for address, media_type in PAGE_ADDRESSES.items() if media_type == "font/ttf"
    }
    assert set(urls) == public_fonts

    faces = re.findall(r"@font-face\s*\{([^}]*)\}", css, flags=re.IGNORECASE)
    assert faces
    for face in faces:
        assert re.findall(r"\bfont-family\s*:\s*([^;]+);", face, flags=re.IGNORECASE) == [
            '"Barlow Semi Condensed"'
        ]

    assert (STATIC / "fonts/OFL.txt").is_file()


def test_security_pairing_code_pair_addresses_show_the_same_page(page_client):
    page = page_client.get("/pair")
    slash = page_client.get("/pair/")
    assert page.status_code == slash.status_code == 200
    assert page.content == slash.content


def test_security_pairing_code_pages_keep_a_real_origin(page_client):
    # In Fetch's same-origin mode, no-referrer makes a POST send Origin: null.
    response = page_client.post(
        "/api/pair", headers={"Origin": "null"}, json={"code": page_client.app.state.pairing.code}
    )
    assert response.status_code == 403

    class ReferrerMeta(HTMLParser):
        def __init__(self):
            super().__init__()
            self.policies = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == "meta" and (attributes.get("name") or "").lower() == "referrer":
                self.policies.append(attributes.get("content"))

    laptop_client = TestClient(
        page_client.app,
        base_url=f"https://localhost:{load_settings().port}",
        client=("127.0.0.1", 50000),
        follow_redirects=False,
    )
    pages = {"/pair/": page_client.get("/pair/"), "/": laptop_client.get("/")}

    invalid_policies = []
    for path, page in pages.items():
        assert page.status_code == 200, path
        meta = ReferrerMeta()
        meta.feed(page.text)
        invalid_policies.extend((path, policy) for policy in meta.policies if policy != "same-origin")
    assert not invalid_policies, f'Expected referrer policy "same-origin", got {invalid_policies}'


def test_security_pairing_code_all_static_files_are_accounted_for():
    from zen_glasses.api.pages import PAGE_FILES

    assert PAGE_FILES.keys() == PAGE_ADDRESSES.keys() | {"/"}
    listed = set()
    for file, _ in PAGE_FILES.values():
        assert file.is_file() and not file.is_symlink()
        assert file.resolve().is_relative_to(STATIC)
        listed.add(file.relative_to(STATIC))

    assert (STATIC / "js/messages.js").is_file()
    assert {file.relative_to(STATIC) for file in STATIC.rglob("*") if file.is_file()} == (
        listed | {Path("js/messages.js"), Path("fonts/OFL.txt")}
    )


@pytest.mark.parametrize("address", PAGE_ADDRESSES)
def test_security_pairing_code_files_require_local_connection(page_client, address):
    assert page_client.get(address, headers={"Origin": "https://testserver"}).status_code == 200
    assert page_client.get(address, headers={"Origin": "https://other.test"}).status_code == 403
    public_client = TestClient(page_client.app, client=("192.0.2.1", 50000), follow_redirects=False)
    assert public_client.get(address).status_code == 403


def test_security_pairing_code_all_api_requests_except_health_and_pair_need_a_token(page_client):
    requests = {
        (method.upper(), path)
        for path, methods in page_client.app.openapi()["paths"].items()
        for method in methods
    }
    public = {("GET", "/api/health"), ("POST", "/api/pair")}
    assert public < requests
    for method, path in sorted(requests - public):
        address = re.sub(r"\{[^}]+\}", "1", path)
        assert page_client.request(method, address).status_code == 401, (method, path)
    assert page_client.get("/api/health").status_code == 200
    assert page_client.post("/api/pair", json={}).status_code == 422


@pytest.mark.parametrize("path", ["/ws/glasses", "/ws/audience"])
def test_security_pairing_code_live_connections_need_a_token(page_client, path):
    with pytest.raises(WebSocketDenialResponse) as denied:
        with page_client.websocket_connect(path, headers={"Origin": "https://testserver"}):
            pytest.fail("Accepted an unpaired connection")
    assert denied.value.status_code == 401


@pytest.mark.parametrize(
    "path",
    ["/docs", "/openapi.json", "/css/other.css", "/fonts/OFL.txt", "/js/messages.js", "/js/%2e%2e/app.py"],
)
def test_security_pairing_code_unlisted_requests_need_a_token(page_client, path):
    assert page_client.get(path).status_code == 401


@pytest.mark.parametrize("path", PAGE_ADDRESSES)
@pytest.mark.parametrize("method", ["HEAD", "POST"])
def test_security_pairing_code_only_get_requests_for_page_files_are_public(page_client, path, method):
    assert page_client.request(method, path).status_code == 401


@pytest.mark.parametrize("path", ["/js/../app.py", "//pair"])
def test_security_pairing_code_raw_unlisted_paths_need_a_token(page_client, path):
    # TestClient normalises these paths before giving them to the app.
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": [(b"host", b"testserver")],
        "client": ("192.168.1.20", 50000),
        "server": ("testserver", 443),
    }
    messages = []

    async def receive():
        return {"type": "http.request", "body": b""}

    async def send(message):
        messages.append(message)

    asyncio.run(page_client.app(scope, receive, send))
    assert messages[0]["status"] == 401


def _jsdoc_type(schema):
    if "const" in schema:
        return json.dumps(schema["const"])
    if "enum" in schema:
        return "|".join(json.dumps(value) for value in schema["enum"])
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in schema:
        return "|".join(_jsdoc_type(member) for member in schema["anyOf"])
    if schema["type"] == "array":
        item = _jsdoc_type(schema["items"])
        if schema.get("minItems") == schema.get("maxItems") and "minItems" in schema:
            return "[" + ",".join([item] * schema["minItems"]) + "]"
        return f"{item}[]"
    return {
        "integer": "number",
        "number": "number",
        "string": "string",
        "boolean": "boolean",
        "null": "null",
    }[schema["type"]]


def test_security_pairing_code_message_types_match_the_brain():
    source = (STATIC / "js/messages.js").read_text()
    definitions = re.findall(r"@typedef\s+\{object\}\s+(\w+)(.*?)\*/", source, re.S)
    models = {model.__name__: model for model in messages.Message.__subclasses__()}
    names = [name for name, _ in definitions]
    assert sorted(names) == sorted(models)
    for name, definition in definitions:
        schema = models[name].model_json_schema()
        expected = []
        for field, shape in schema["properties"].items():
            # A default for a message tag still appears in every outgoing message.
            key = field if field in schema["required"] or "const" in shape else f"[{field}]"
            expected.append((_jsdoc_type(shape), key))
        actual = re.findall(r"@property\s+\{([^}]+)\}\s+(\[?\w+\]?)", definition)
        assert sorted((kind.replace(" ", ""), key) for kind, key in actual) == sorted(expected), name
    assert re.sub(r"/\*\*.*?\*/", "", source, flags=re.S).strip() == "export {};"


def test_security_pairing_code_shared_styles_use_approved_values():
    source = (STATIC / "css/glass.css").read_text()
    for value in (
        "rgb(255 255 255 / 18%)",
        "rgb(16 24 28 / 72%)",
        "blur(24px) saturate(1.5)",
        "rgb(255 255 255 / 30%)",
        "22px",
        "#5ec8c0",
        "#f2b84b",
        "#9aa0a6",
        "#c4303c",
        "#0c1719",
    ):
        assert value in source
    assert "-webkit-backdrop-filter:" in source


def test_security_pairing_code_shared_api_exports():
    source = (STATIC / "js/api.js").read_text()
    exports = set(re.findall(r"\bexport\s+(?:async\s+)?(?:function|class)\s+(\w+)", source))
    assert exports == {"BrainError", "request", "pair", "goToPair", "nextPage", "liveUrl"}


UNSAFE_CODE = {
    "innerHTML": r"\binnerHTML\b",
    "outerHTML": r"\bouterHTML\b",
    "insertAdjacentHTML": r"\binsertAdjacentHTML\b",
    "document.write": r"\bdocument\s*\.\s*write(?:ln)?\s*\(",
    "eval": r"\beval\s*\(",
    "Function": r"\bnew\s+Function\b",
    "inline script": r"<script\b[^>]*>(?!\s*</script\s*>)",
    "inline event": r"<[^>]*\s+on[a-z]+\s*=",
    "external link": (
        r"(?:\b(?:src|href|action)\s*=|url\s*\(|\b(?:import|from)\s+)"
        r"\s*['\"]?\s*(?:https?:)?//"
    ),
}


def _unsafe_code(source):
    return {rule for rule, pattern in UNSAFE_CODE.items() if re.search(pattern, source, re.I)}


@pytest.mark.parametrize(
    "rule, source",
    [
        ("innerHTML", "output.innerHTML = message"),
        ("outerHTML", "output.outerHTML = message"),
        ("insertAdjacentHTML", 'output.insertAdjacentHTML("beforeend", message)'),
        ("document.write", "document . write(message)"),
        ("eval", "eval(message)"),
        ("Function", "new Function(message)"),
        ("inline script", "<script>\n run()\n</script>"),
        ("inline event", '<button onclick="run()">Pair</button>'),
        ("external link", '<a href="https://other.test">Other site</a>'),
        ("external link", "background: url(//other.test/image.png)"),
        ("external link", 'import "https://other.test/module.js";'),
    ],
)
def test_security_pairing_code_unsafe_example_is_caught(rule, source):
    assert rule in _unsafe_code(source)


def test_security_pairing_code_page_files_use_safe_code():
    for file in STATIC.rglob("*"):
        if file.is_file() and file.suffix != ".ttf":  # TrueType fonts are binary.
            assert not _unsafe_code(file.read_text()), file


def test_security_pairing_code_pair_page_has_accessible_form_and_status(page_client):
    elements = []

    class Page(HTMLParser):
        def handle_starttag(self, tag, attrs):
            elements.append((tag, dict(attrs)))

    page = Page()
    page.feed(page_client.get("/pair/").text)
    assert [attrs.get("method") for tag, attrs in elements if tag == "form"] == ["post"]
    (code,) = [attrs for tag, attrs in elements if tag == "input"]
    assert code["type"] == "text"
    assert code["inputmode"] == "numeric" and code["maxlength"] == "6"
    assert code["pattern"] == "[0-9]{6}"
    assert any(tag == "label" and attrs.get("for") == code["id"] for tag, attrs in elements)
    assert any(
        tag == "button" and attrs.get("type") == "submit" and "disabled" in attrs for tag, attrs in elements
    )
    assert any(attrs.get("role") == "alert" for _, attrs in elements)
    icons = {
        attrs.get("data-icon")
        for tag, attrs in elements
        if tag == "svg" and attrs.get("aria-hidden") == "true"
    }
    assert icons == {"warning", "lock"}


def test_screen_stereo_view_headset_addresses_show_the_same_page(page_client):
    page = page_client.get("/headset")
    slash = page_client.get("/headset/")
    assert page.status_code == slash.status_code == 200
    assert page.content == slash.content


def test_screen_stereo_view_home_screen_manifest(page_client):
    response = page_client.get("/headset/manifest.webmanifest")
    assert response.status_code == 200
    manifest = response.json()
    assert manifest["name"] == "Zen Glasses"
    assert manifest["start_url"] == "/headset/"
    assert manifest["scope"] == "/"
    assert manifest["display"] == "standalone"
    assert manifest["background_color"] == "#000000"


def test_screen_stereo_view_headset_has_accessible_start_and_status(page_client):
    elements = []

    class Page(HTMLParser):
        def handle_starttag(self, tag, attrs):
            elements.append((tag, dict(attrs)))

    response = page_client.get("/headset/")
    assert response.status_code == 200
    Page().feed(response.text)
    meta = {attrs.get("name"): attrs.get("content", "") for tag, attrs in elements if tag == "meta"}
    assert "viewport-fit=cover" in meta["viewport"]
    assert meta["apple-mobile-web-app-capable"] == "yes"
    assert meta["apple-mobile-web-app-status-bar-style"] == "black-translucent"
    assert any(
        tag == "link"
        and attrs.get("rel") == "manifest"
        and attrs.get("href") == "/headset/manifest.webmanifest"
        for tag, attrs in elements
    )
    assert any(
        tag == "button" and attrs.get("type") == "button" and "disabled" in attrs for tag, attrs in elements
    )
    assert re.search(r">\s*Start\s*</button>", response.text)
    assert any(attrs.get("id") == "camera-sign" and "hidden" in attrs for _, attrs in elements)
    assert re.search(r'id="camera-sign"[^>]*>\s*camera on\s*<', response.text)
    assert any(attrs.get("role") == "status" and attrs.get("aria-atomic") == "true" for _, attrs in elements)


def test_screen_stereo_view_creates_inline_autoplay_video():
    source = (STATIC / "headset/cards.js").read_text()
    created = re.search(
        r"""\b(\w+)\s*=\s*document\s*\.\s*createElement\s*\(\s*["']video["']\s*\)""",
        source,
    )
    assert created, "Each eye needs a video created by document.createElement"
    video = re.escape(created[1])
    for setting in ("muted", "playsInline", "autoplay"):
        assert re.search(rf"\b{video}\s*\.\s*{setting}\s*=\s*true\b", source), setting
    assert re.search(
        rf"""\b{video}\s*\.\s*setAttribute\s*\(\s*["']playsinline["']\s*,\s*(?:""|'')\s*\)""",
        source,
    )


def test_screen_stereo_view_requests_ideal_camera_resolution():
    source = (STATIC / "headset/camera.js").read_text()
    request = re.search(r"\bgetUserMedia\s*\(([^)]*)\)", source)
    assert request
    # 4:3 (Fit work, 2026-12-04): the iPhone camera's full picture, taller at the same width.
    for dimension, pixels in (("width", 1280), ("height", 960)):
        assert re.search(
            rf"\b{dimension}\s*:\s*\{{\s*ideal\s*:\s*{pixels}\s*,?\s*\}}",
            request[1],
        ), f"getUserMedia should request an ideal {dimension} of {pixels}"


def test_screen_connect_page_home_script_polls_without_caching():
    source = (STATIC / "home/home.js").read_text()
    assert re.findall(r"\bfetch\(([^\n]*)\)", source) == ['"/api/connect/status", { cache: "no-store" }']
    assert re.search(r"setTimeout\(pollStatus, 1000\)", source)
    assert "textContent" in source
    assert not _unsafe_code(source)


def test_screen_connect_page_lockout_and_missing_address_take_priority_over_disconnection():
    source = (STATIC / "home/home.js").read_text()
    state = re.search(r"function connectionState\(status\) \{(.*?)\n\}", source, re.S)
    assert state
    assert re.findall(r"\bif\s*\(([^)]+)\)", state[1]) == [
        "status.phone_connected",
        "status.locked",
        "status.address === null",
        "wasConnected",
    ]
    assert state[1].strip().endswith('return "waiting";')


def test_screen_connect_page_status_and_title_only_write_changed_text():
    source = (STATIC / "home/home.js").read_text()
    for element in ("statusText", "title"):
        assert re.search(
            rf"if\s*\({element}\.textContent !== (\w+)\)\s*{element}\.textContent = \1;",
            source,
        )


def test_security_pairing_code_home_script_only_uses_version_in_qr_url():
    source = (STATIC / "home/home.js").read_text()
    assert re.findall(r"\.src\s*=\s*([^;]+);", source) == ['"/api/connect/qr.png?n=" + status.code_number']
    assert re.search(r"\bstatus\.code_number\s*!==\s*\w+", source)


def test_security_pairing_code_scan_clears_fragment_before_pairing():
    source = (STATIC / "pair/pair.js").read_text()
    validation = r"/^#code=([0-9]{6})$/.exec(window.location.hash)"
    clear = 'history.replaceState(null, "", location.pathname + location.search)'
    send = "await pair(scannedCode)"
    headset = 'window.location.replace("/headset/")'
    assert source.index(validation) < source.index(clear) < source.index("await pair(")
    assert source.count(send) == 1
    assert source.index(clear) < source.index(send) < source.index(headset)
    shared = (STATIC / "js/api.js").read_text()
    assert re.search(r'apiUrl\("/api/pair"\),\s*\{\s*method:\s*"POST",\s*json:\s*\{\s*code\s*\}', shared)


def test_screen_stereo_view_draws_the_helmet_look():
    """Decision 22: each colour has one meaning, and every kind of card is drawn."""
    css = (STATIC / "headset/headset.css").read_text().lower()
    for colour in ("#07090c", "#ff3b6b", "#ffb020", "#ff453a", "#2ee6a8"):
        assert colour in css, colour
    for look in ("mine", "unsure", "everyday", "stranger"):
        assert f'[data-look="{look}"]' in css, look
    assert "dashed" in css
    maths = (STATIC / "headset/maths.js").read_text()
    for look in ("mine", "unsure", "everyday", "stranger"):
        assert f'"{look}"' in maths, look
    cards = (STATIC / "headset/cards.js").read_text()
    assert "nothing saved" in cards  # A stranger gets no name, no score and no record.


def test_screen_stereo_view_text_never_below_13px():
    css = (STATIC / "headset/headset.css").read_text()
    for size in re.findall(r"font-size:\s*([0-9.]+)px", css):
        assert float(size) >= 13, size


def test_screen_connect_page_typed_code_opens_the_headset_view():
    source = (STATIC / "pair/pair.js").read_text()
    assert 'window.location.replace(nextPage() ?? "/headset/")' in source
    assert 'showMessage("Paired.")' not in source


@pytest.mark.parametrize("view", ["typing", "scanning", "paired", "failed"])
def test_screen_connect_page_sets_pairing_view(view):
    source = (STATIC / "pair/pair.js").read_text()
    assert f'document.body.dataset.view = "{view}"' in source


def test_security_pairing_code_scan_displays_code_as_text_after_clearing_fragment():
    source = (STATIC / "pair/pair.js").read_text()
    (display,) = re.finditer(r'document\.querySelector\("#scan-code"\)\.textContent\s*=', source)
    assert source.index("history.replaceState(") < display.start() < source.index("await pair(scannedCode)")


def test_screen_connect_page_scan_offers_manual_typing_and_a_headset_link(page_client):
    page = page_client.get("/pair/").text
    assert re.search(r'<button\b[^>]*\bid="show-form"[^>]*\btype="button"', page)
    assert re.search(r'<a\b[^>]*\bid="start-link"[^>]*\bhref="/headset/"', page)

    source = (STATIC / "pair/pair.js").read_text()
    assert re.search(
        r'document\.querySelector\("#show-form"\)\.addEventListener\("click"[^}]*'
        r'document\.body\.dataset\.view = "typing";\s*updateForm\("ready"\);\s*code\.focus\(\);',
        source,
    )


def test_voice_push_to_talk_headset_listens_for_hey_zen_and_taps():
    """Task 404: "Hey Zen" clips go to the laptop's wake check; a tap or "Hey Zen" alone opens a command."""
    voice = (STATIC / "headset/voice.js").read_text()
    assert '"/api/assistant/listen"' in voice
    assert '"/api/assistant/voice"' in voice
    # Clips only ever go to this brain's own API, through the shared request helper.
    assert re.findall(r"""request\(\s*command\s*\?\s*"([^"]+)"\s*:\s*"([^"]+)\"""", voice) == [
        ("/api/assistant/voice", "/api/assistant/listen")
    ]
    assert "fetch(" not in voice
    assert "localStorage" not in voice and "indexedDB" not in voice  # The phone keeps no audio.
    headset = (STATIC / "headset/headset.js").read_text()
    click = re.search(r'root\.addEventListener\("click", \(event\) => \{(.*?)\n\}\);', headset, re.S)
    assert click and click[1].rstrip().endswith("voice.wake();")  # A plain tap talks.
    assert "if (held || fitOpen) return;" in click[1]  # A long press opens Fit instead.
    assert "voice.unlock()" in headset and "voice.stop()" in headset


def test_voice_wake_phrase_headset_gate_and_queue_limits():
    voice = (STATIC / "headset/voice.js").read_text()
    assert re.search(r"\bconst MIN_LEVEL = 0\.008;", voice)
    assert re.search(r"\bconst MAX_QUEUE = 3;", voice)


def test_voice_wake_phrase_headset_updates_each_fit_panel():
    headset = (STATIC / "headset/headset.js").read_text()
    assert 'querySelectorAll("[data-fit-voice]")' in headset


def test_voice_wake_phrase_headset_behaviour_in_node():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node is not installed")
    result = subprocess.run(
        [node, "--experimental-vm-modules", "--test", str(Path(__file__).with_name("voice.test.mjs"))],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_privacy_stays_on_laptop_headset_shows_when_the_microphone_is_on():
    page = (STATIC / "headset/index.html").read_text()
    assert "data-mic" in page
    cards = (STATIC / "headset/cards.js").read_text()
    assert "showMic(state)" in cards and "eye.mic.hidden = !words[state]" in cards


def test_screen_stereo_view_fits_the_vr_box():
    """Square eyes that fill round lenses, a saved fit for eye spacing and size, and 60 fps where possible."""
    cards = (STATIC / "headset/cards.js").read_text()
    assert "setFit(fit)" in cards and "toEye(edges)" in cards
    headset = (STATIC / "headset/headset.js").read_text()
    assert '"zen.fit"' in headset and "HOLD_FOR_FIT" in headset
    page = (STATIC / "headset/index.html").read_text()
    for action in ("spacing-down", "spacing-up", "size-down", "size-up", "fit-done"):
        assert f'data-action="{action}"' in page, action
    camera = (STATIC / "headset/camera.js").read_text()
    assert re.search(r"frameRate\s*:\s*\{\s*ideal\s*:\s*60\s*\}", camera)


def test_screen_audience_mission_control_mirrors_the_helmet():
    """Task 405: the laptop page mirrors the helmet with the same kinds of boxes, lists and controls."""
    page = (STATIC / "audience/index.html").read_text()
    for part in (
        "data-picture",
        "data-boxes",
        "data-in-view",
        "data-today",
        "data-reminders",
        "data-models",
        "data-form",
    ):
        assert part in page, part
    assert 'data-model-slot="trained"' in page and 'data-model-slot="untrained"' in page
    assert 'content="no-referrer"' not in page  # The pairing POST needs a real Origin.
    script = (STATIC / "audience/audience.js").read_text()
    assert 'new LiveConnection("/ws/audience"' in script
    assert '"/api/connect/status"' in script  # Laptop-only: pairs itself without typing.
    for look in ("mine", "unsure", "everyday", "stranger"):
        assert f'"{look}"' in script, look
    assert "localStorage.setItem" not in script  # It keeps nothing but the pairing token (set in api.js).
    home = (STATIC / "home/index.html").read_text()
    assert 'href="/audience/"' in home


def test_screen_audience_mirror_waits_for_decode_and_paint():
    script = (STATIC / "audience/audience.js").read_text()
    assert ".decode()" in script
    assert "requestAnimationFrame(" in script


def test_screen_audience_mirror_reuses_boxes_by_track():
    script = (STATIC / "audience/audience.js").read_text()
    assert re.search(r"\.get\(item\.track_id\)", script)
    assert re.search(r"\.set\(item\.track_id,", script)


def test_screen_audience_mirror_serializes_memory_refreshes():
    script = (STATIC / "audience/audience.js").read_text()
    assert re.search(r"\bREFRESH\s*=\s*30_?000\b", script)
    assert "if (memoryRefreshing)" in script
    assert "while (memoryAgain)" in script


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_screen_audience_mirror_behaviour_in_node():
    # Runs the real page script with controlled decodes, paints and API replies (tests/api/audience.test.mjs).
    test_file = Path(__file__).with_name("audience.test.mjs")
    result = subprocess.run(
        ["node", "--experimental-vm-modules", "--test", str(test_file)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
