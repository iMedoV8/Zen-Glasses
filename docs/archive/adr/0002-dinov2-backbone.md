# Decision 2: DINOv2-small as the main backbone

- Status: Accepted
- Date: 2026-11-23
- Deciders: Team lead

## Context
The team has limited data and compute. The backbone must give strong general visual features, fine-tune well, and run fast enough for the live loop on a laptop.

## Decision
Use DINOv2-small (ViT-S/14, self-supervised, 384-dimensional features; Oquab et al., 2023) with a projection head. ResNet-18 trained from scratch is kept as rung 0 to show what pretraining buys.

## Consequences
- Strong frozen baseline (rung 1) and good fine-tuning starting point.
- About 21 M parameters: fine-tuning the last blocks is feasible on a laptop GPU; full fine-tuning is measured in rung 6.
- Licence and weights source recorded in the model card.

## Alternatives considered
- **CLIP ViT-B/32:** good, larger and slower; text alignment not needed.
- **ResNet-50 (ImageNet):** older features, weaker on fine-grained retrieval.
- **DINOv2-base:** better features but ~4× the compute; possible stretch experiment.
