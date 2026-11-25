# Datasheet — Stanford Online Products (SOP)

## Motivation
- **Purpose:** created for deep metric learning research (Song, Xiang, Jegelka, Savarese, "Deep Metric Learning via Lifted Structured Feature Embedding", CVPR 2016).
- **Our use:** main training set and unseen-class test set for the training ladder.

## Composition
- 120,053 images of 22,634 online products in 12 categories (bicycle, cabinet, chair, coffee maker, fan, kettle, lamp, mug, sofa, stapler, table, toaster).
- Official split: 59,551 training images (11,318 classes) and 60,502 test images (11,316 classes); classes do not overlap.
- Images are product photos from online listings; several photos per product.
- No people are the subject; incidental people are not expected (to spot-check).

## Collection process
Collected by the authors from online product listings (see the paper). We do not collect anything.

## Preprocessing (ours)
- Verify download checksum; use the official split files.
- Hold out 10% of training classes (fixed seed 0) as validation → `splits/sop_v1/{train,val,test}.txt`.
- Resize/crop to 224 px at load time; no images are modified on disk.

## Uses
- Allowed for us: course research (to confirm against the official terms).
- Not for: commercial use without checking the terms.

## Distribution
We do not redistribute SOP. Only split ID files (paths) are committed.

## Maintenance
Maintained by the original authors. We pin the version by recording the archive checksum in `splits/sop_v1/SOURCE.md`.

## To fill before use
- [ ] Licence/terms text and URL
- [ ] Archive checksum
- [ ] Spot-check of 200 random images for people or personal content
