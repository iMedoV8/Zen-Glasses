"""Read fixed phrases without a cloud model."""

import re
from unicodedata import category

from zen_glasses.assistant.commands import Command, parse_command

_RULES = (
    ("name_this", r"this is (?:(?P<article>my|the|a|an) )?(?P<name>.+)"),
    ("add_reminder", r"remind me (?P<repeat>every time) i see (?P<name>.+?) to (?P<text>.+)"),
    ("add_reminder", r"remind me to (?P<text>.+) when i see (?P<name>.+)"),
    ("add_reminder", r"remind me to (?P<text>ask (?P<name>.+?) about .+)"),
    ("where_last_seen", r"(?:where are|where is|where did i leave|have you seen) (?P<name>.+)"),
    ("who_did_i_see", r"(?:who did i see|who have i seen)(?: today)?"),
    ("did_i", r"did i (?:take|use) (?P<name>.+?)(?: today)?"),
    ("list_reminders", r"(?:what are|list|show) (?:my )?reminders"),
    ("forget", r"forget (?:everything|all)|delete everything"),
    ("forget", r"forget (?P<name>.+)"),
    ("ask_about_view", r"(?:what is this|read this|translate this|what am i looking at)(?:[ :].*)?"),
)
_WAKE_WORD = re.compile(r"^(?:hey )?zen(?:, ?| |$)", re.IGNORECASE)
_NAME_PREFIX = re.compile(r"^(?:my|the|your) ", re.IGNORECASE)
_EVERYDAY_WORDS = set(
    (
        "great good nice fine cool amazing awesome perfect interesting weird funny strange wrong "
        "right true false it that this ok okay nothing everything easy hard beautiful bad terrible "
        "crazy fun hilarious annoying ridiculous enough"
    ).split()
)
_YES = {"yes", "yes please", "yes delete it", "yes, delete it", "confirm"}
_NO = {"no", "cancel", "stop", "no thanks"}


def _clean(text: str) -> str:
    if any(category(letter) in {"Cc", "Cs"} for letter in text):
        return ""
    return _WAKE_WORD.sub("", " ".join(text.split()), count=1)


def parse(text: str) -> Command | None:
    cleaned = _clean(text)
    words = cleaned.rstrip(" .!?")
    for tool, pattern in _RULES:
        match = re.fullmatch(pattern, words, re.IGNORECASE)
        if match is None:
            continue

        captures = match.groupdict()
        details: dict[str, object] = {"tool": tool, **captures}
        article = details.pop("article", None)
        if name := captures.get("name"):
            name = name if article else _NAME_PREFIX.sub("", name, count=1)
            if tool == "name_this" and not article and name.casefold() in _EVERYDAY_WORDS:
                return None
            details["name"] = name

        if tool == "name_this":
            details["type"] = "item" if article else "person"
        elif tool == "add_reminder":
            reminder = match["text"]
            details["text"] = reminder[0].upper() + reminder[1:]
            details["repeat"] = details.pop("repeat", None) is not None
        elif tool == "forget" and "name" not in details:
            details["name"] = "everything"
        elif tool == "ask_about_view":
            details["question"] = words + ("?" if "?" in cleaned[len(words) :] else "")

        return parse_command(details)
    return None


def cancels_teaching(text: str, *, bare: bool = False) -> bool:
    words = _clean(text).rstrip(" .!?").casefold()
    return (bare and words in {"cancel", "stop"}) or words in {
        "cancel this teaching",
        "stop this teaching",
        "cancel teaching",
        "stop teaching",
        "stop learning",
    }


def yes_or_no(text: str) -> bool | None:
    words = _clean(text).rstrip(" .!?").casefold()
    if words in _YES:
        return True
    if words in _NO:
        return False
    return None
