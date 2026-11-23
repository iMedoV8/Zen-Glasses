# Datasheet — Headset clips (planned, not released)

## Motivation
Egocentric test set to measure how each ladder rung copes with head-mounted footage (motion blur, tilt, low light).

## Composition
- Target ≥ 10 walk-throughs, 30–90 s, recorded through the phone in the VR box.
- Labels: per clip CSV `start_ms,end_ms,item_id,visible`, double-checked.
- May show consenting teammates; no bystanders.

## Collection
After Zen Lookalikes s4; rooms with items placed; consent forms signed. Dates *to fill*.

## Preprocessing
Frames at 4 fps (matching the live loop), detector crops, labels from time ranges.

## Uses
Test only. Never used for training or tuning.

## Distribution
Not released. Stored on the recorder's laptop with disk encryption; deleted at course end.
