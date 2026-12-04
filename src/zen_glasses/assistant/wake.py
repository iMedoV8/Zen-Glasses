"""Find the wake phrase at the beginning of a transcript."""

import re

WAKE_SECONDS = 6

# Accept hey zen/zan/xen/zenn/then/sen, hi zen, a zen, ok/okay zen, hazen (one word), or zen on its own.
_WAKE = re.compile(
    r"\W*(?:hey\W+(?:zenn?|zan|xen|then|sen)|(?:hi|a|ok(?:ay)?)\W+zen|hazen|zen)\b\W*", re.IGNORECASE
)


def split_wake(text: str) -> str | None:
    match = _WAKE.match(text)
    if match is None:
        return None
    return text[match.end() :].strip()
