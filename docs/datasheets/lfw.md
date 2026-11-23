# Datasheet — Labeled Faces in the Wild (LFW), evaluation only

## Motivation
Public face verification benchmark (Huang et al., 2007, UMass Amherst). **Our use:** check the pretrained SFace model's verification accuracy; no training.

## Composition
13,233 images of 5,749 people (public figures), collected from news photos. Standard "View 2" protocol: 6,000 pairs in 10 folds.

## Our handling
- Downloaded to a laptop; used only by the face evaluation script; not committed; no images shown in the report.
- Known issues: demographic imbalance; results do not generalise to our users. Stated in the model card.

## To fill before use
- [ ] Terms of use text and URL
- [ ] Checksum
