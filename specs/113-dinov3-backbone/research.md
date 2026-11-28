# Research: DINOv3-small as the main backbone

## R1. Which weights, and from where

- **Decision**: timm's `vit_small_patch16_dinov3.lvd1689m` (Hugging Face `timm/vit_small_patch16_dinov3.lvd1689m`), the official Meta weights converted by timm, licence `dinov3-license`.
- **Checked on 2026-11-28**: timm 1.0.31 (our locked version) lists it; the timm copy is not gated on Hugging Face (Meta's own copy, `facebook/dinov3-vits16-pretrain-lvd1689m`, is gated). Model: 12 blocks, 384 numbers out, 21.6 M parameters, 4 register tokens, rotary position encoding, ImageNet mean and std.
- **Alternatives**: Meta's gated copy through `transformers` (a second loading path for no gain); the `qkvb` variants (one has a non-commercial licence).

## R2. Which output is the fingerprint

- **Decision**: the CLS token after the final norm (`global_pool="token"`). timm's DINOv3 default is the average of patch tokens; timm's DINOv2 default, which we use today, is the CLS token. Using the CLS token for both keeps quick test "Backbone" fair: the two backbones differ only in their weights, not in how the fingerprint is read out.

## R3. Picture size

- **Decision**: keep `image_size: 224` (14 × 14 squares of 16 pixels, 196 tokens; DINOv2 at 224 has 256). DINOv3's native size is 256; 224 keeps the time budget and the comparison with the DINOv2 rows. Rotary encoding handles either size.

## R4. Licence (DINOv3 License, last updated 19 August 2025)

Source: <https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md>. In short:
- We may use, copy, modify and make derivative works (our fine-tuned model is one), royalty-free.
- Anyone we give DINOv3 weights or a model built from them to gets a copy of the licence, under the same terms.
- A publication of results made with it must acknowledge DINOv3 (the report does, and cites Siméoni et al., 2025).
- No reverse engineering; no use for military, weapons, espionage or nuclear purposes, or by anyone under trade sanctions; privacy and data-protection law applies.
- Using the weights means accepting these terms. The team lead accepted them on 2026-11-28.

None of these conflicts with the course project: weights stay out of git, and the dataset release (Zen Lookalikes) contains no DINOv3 material.
