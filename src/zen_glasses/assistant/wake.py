"""Find the wake phrase at the beginning of a transcript."""

import re

WAKE_SECONDS = 6

# Match whole wake words at the start, including mishearings from the test clips.
_WAKE = re.compile(
    r"\W*(?:hey\W+(?:zenn?|zinn|zan|xen|then|sen)|(?:hi|a|ok(?:ay)?)\W+zen|hazen|hazin|zen|zinn)\b\W*",
    re.IGNORECASE,
)
# While Zen is speaking, require a greeting prefix so TTS saying "Zen" does not cancel itself.
_WAKE_PREFIXED = re.compile(
    r"\W*(?:hey\W+(?:zenn?|zinn|zan|xen|then|sen)|(?:hi|a|ok(?:ay)?)\W+zen|hazen|hazin)\b\W*",
    re.IGNORECASE,
)


def split_wake(text: str, *, require_prefix: bool = False) -> str | None:
    pattern = _WAKE_PREFIXED if require_prefix else _WAKE
    match = pattern.match(text)
    if match is None:
        return None
    return text[match.end() :].strip()
