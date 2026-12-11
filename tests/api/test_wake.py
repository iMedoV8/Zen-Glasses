import pytest


@pytest.mark.parametrize(
    ("text", "command"),
    [
        ("Hey Zen.", ""),
        ("hey, zen, this is my bottle", "this is my bottle"),
        ("Okay Zen where are my keys", "where are my keys"),
        ("Zen what is this", "what is this"),
        ("Hey Then where is my bottle", "where is my bottle"),
        (" ...Hi? ZEN! List my reminders.", "List my reminders."),
        ("Hey Zan", ""),
        ("Hey Xen", ""),
        ("Hey Zenn", ""),
        ("A Zen", ""),
        ("OK Zen", ""),
        ("Hazen, where are my keys?", "where are my keys?"),
        ("Hey Sen.", ""),
        ("Hazelnut is tasty", None),
        ("citizen", None),
        ("zenith is a word", None),
        ("hey zend", None),
        ("then I left", None),
        ("I said hey zen", None),
        ("heyzen", None),
        ("", None),
    ],
)
def test_voice_wake_phrase_split_wake(text, command):
    from zen_glasses.assistant.wake import split_wake

    assert split_wake(text) == command


@pytest.mark.parametrize(
    ("text", "command", "near_miss"),
    [
        ("Hey Zinn.", "", "Hey Zinnia is here"),
        ("Zinn, what is this?", "what is this?", "Zinnia is here"),
        ("Hazin, where are my keys?", "where are my keys?", "Hazing is bad"),
    ],
    ids=["hey-zinn", "zinn", "hazin"],
)
def test_voice_wake_phrase_measured_mishearings(text, command, near_miss):
    from zen_glasses.assistant.wake import split_wake

    assert split_wake(near_miss) is None
    assert split_wake(text) == command
