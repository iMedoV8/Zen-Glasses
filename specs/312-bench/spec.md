> **In short.** Run `make bench` to record the laptop's speed on a fixed set of object pictures.

# Task 312 · Speed numbers

The first `make bench` run records its four measures in `results/speed.csv` and saves the raw timings and run details in `results/speed.json`.

The benchmark uses fixed dataset pictures with warm-up and timed pictures. This replaces the build plan’s three replays of a two-minute clip. There is no such benchmark clip, and Decision 24 replaced the project's own lookalike recordings with public data. [Decision 24](../../docs/design.md#decisions)

- [`speed-4-fps`](../../docs/requirements.md#14-speed-targets) covers picture processing and peak process memory.
- [`speed-reminder`](../../docs/requirements.md#14-speed-targets) covers the time from the first picture entering the pipeline to creation of the item reminder message.
- [`speed-command`](../../docs/requirements.md#14-speed-targets) supplies the word-rule target for the row labelled “typed command, word rules, cloud off”. The spoken-command trial recorded medians of 0.94 seconds with cloud and 1.81 seconds with cloud off. [Voice trial](../../docs/quick-tests/voice-live-check.md)

The laptop measures perception, message creation and typed replies. Phone round-trip time, display time and speech remain live trial measurements.
