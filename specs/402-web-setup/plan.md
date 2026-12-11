# Implementation Plan: Web setup and pairing page

**Branch**: `task/402-web-setup` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## In short

```text
GET /pair → local network and website checks → in the fixed list? yes → file
                                                                  no  → token check, as now
/pair/pair.js → /js/api.js → POST /api/pair → save token → return or "Paired."
```

## Technical Context

Python 3.12, the installed FastAPI, and plain HTML, CSS and JavaScript modules. Tests use pytest. There is no database change, new package, Node or build step (Decision 16 (plain pages served by the brain)).

## Project Structure

```text
src/zen_glasses/api/
├── app.py               # public list, page routes, Retry-After
├── pages.py             # the fixed list and its routes
└── static/
    ├── css/glass.css    # shared look
    ├── js/api.js        # shared requests
    ├── js/messages.js   # message descriptions only
    └── pair/            # index.html, pair.css, pair.js
tests/api/test_pages.py
```

## Design

### Serving files

- `pages.py` has one dictionary, `PAGE_FILES`: web address → (file, media type). It lists `/pair` and `/pair/` (the same HTML), `/pair/pair.css`, `/pair/pair.js`, `/css/glass.css` and `/js/api.js`. Page links start with `/`.
- Add one `GET` route per entry, with `include_in_schema=False`. Return a `FileResponse` with `X-Content-Type-Options: nosniff` and `Cache-Control: no-cache`.
- In `app.py`, add `("GET", address)` to `PUBLIC_REQUESTS` for each entry. Do not change the order of checks: `check_connection` still runs first.
- **Do not use** the build plan's example (`StaticFiles` at `/`). It serves every file in the folder.
- `messages.js` has only JSDoc comments (types that editors read) and `export {}`. Browsers never load it, so it is not listed. A test fails if any other file is missing from the list.

### Shared JavaScript: `/js/api.js`

- `request(path, { method, json, form })` accepts only addresses on the brain that still start with `/api/` after `new URL()`. It adds the token, refuses redirects and returns the `Response`. Later pages can load snapshots as a `Blob` (image data), because `<img>` cannot send a token.
- Failures throw `BrainError`, with the status, code, message and `retryAfter`. If there is no connection, its message is "Lost the laptop. Check Wi-Fi." Only a 401 calls `goToPair()`, because pairing cannot fix a 403.
- `pair(code)` sends the code without an old token, handles its own 401 and saves the new token in `localStorage` as `zen.token`. All storage use is inside `try/catch`.
- `goToPair()` removes the token and opens `/pair/?next=…`. `nextPage()` accepts only `/headset/`, `/audience/` or `/memory/`; anything else gives `null`.
- `liveUrl(path)` accepts only `/ws/glasses` or `/ws/audience`. It returns a `wss://` address on this host with an encoded token. Browsers hide why a live connection was refused, so later pages call `request("/api/models")` to check the token.

### Shared styles: `/css/glass.css`

Approved values, as CSS variables:

| Part | Value |
|---|---|
| Card | `rgb(255 255 255 / 18%)` over `rgb(16 24 28 / 72%)` |
| Blur | `blur(24px) saturate(1.5)`, also with `-webkit-` |
| Border, corners | `rgb(255 255 255 / 30%)`, 22 px |
| Confirmed, reminder, not sure | `#5ec8c0`, `#f2b84b`, `#9aa0a6` |
| Delete, dark text | `#c4303c`, `#0c1719` |

Include only the system font, dark background, card, button, icon circle and visible focus style. Task 403 adds the headset styles.

### Pairing page

- One real, labelled text input (`inputmode="numeric"`, `maxlength="6"`) covers six drawn boxes.
- A form sends the code. The button is off until there are six digits, and while sending. After a wrong code, it says "Try again".
- Messages appear in an element with `role="alert"`, next to a warning or lock icon. The icons are SVG in the HTML; JavaScript changes only text and attributes.
- A 401 with `retryAfter` is a lockout. Clear the code, turn the form off for that many seconds, then return to normal. There is no countdown, because `Retry-After` is always 60, even late in a lockout.

## Testing

- **Access:** list API routes with `app.openapi()["paths"]`. `app.routes` hides routes inside included routers. For `/js/../app.py` and `//pair`, call the app directly (ASGI): `TestClient` changes those paths before sending them.
- **Messages:** compare JSDoc names, fields, optional fields and fixed values with every `Message` subclass. Existing tests check the models against the documented examples.
- **Page files:** use small unsafe examples to prove that each text check works.
- **Behaviour:** there is no Node, so check the JavaScript by hand in a browser.

## Constitution Check

- **Rules:** tests come first, and existing tests stay unchanged. All data stays protected, and text is treated as data.
- **Privacy:** HTTPS, local network only, pairing, and nothing personal in Git. Nothing new goes to the cloud.
- **Experiments and speed targets:** none; training and the live view do not change.
- **Review:** a different AI model reviews the code, and the pull request says no teammate reviewed it. The team lead chose not to wait for a teammate. `RULES.md` is unchanged. Faces, forget and cloud use do not change.

## Complexity Tracking

None.
