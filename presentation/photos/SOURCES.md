# Photo sources

Real stock photos from Unsplash (found with pen.dev's stock search or on unsplash.com), used under the [Unsplash License](https://unsplash.com/license): free to use, no permission needed. Cropped in pen.dev (`zen-hud.pen`, frames "POV · …" and "FINAL …").

| File | Slide | Source |
|---|---|---|
| `bottles.jpg` | 9 Which one is mine?, 18 Close; stand-in on 8 | https://unsplash.com/photos/2yJ0XYxPU3s (Alexandre Lecocq), image https://images.unsplash.com/photo-1662196641135-66eb975159ac, resized |
| `bottle-hand.jpg` | 9 Teach a new item | https://images.unsplash.com/photo-1556955827-2c81793a34da |
| `keys.jpg` | 10 Where are my keys? | https://images.unsplash.com/photo-1685886069739-c1b96bba7953 |
| `sign.jpg` | 11 Ask about what I see | https://images.unsplash.com/photo-1772558273523-e98fe91d2367 |
| `../media/photos/people.jpg` (**not in git**: it shows faces) | 10 Meet the TA, 14 Forget | https://images.unsplash.com/photo-1560250056-07ba64664864 |

The people photo is kept out of git because the repository holds no face of a person (RULES.md). Copy `presentation/media/` to the second laptop by hand. Without it, slides 10 and 14 show drawn avatars instead.

## Rung 7 training pictures (`../media/photos/rung7/`, not in git)

Slide 8 (Rungs 6–8) shows four real pictures made by the rung 7 augmentation (`uv run python -m zen_glasses.train.augment_grid --config configs/rung7.yaml --image datasets/sop/kettle_final/151428922006_1.JPG`, seeds 0 and with `--only-new`), cropped from the grids. The product photo is from Stanford Online Products, whose pictures must never be shared publicly ([training and data](../../docs/training-and-data.md)); the room photos are from Hypersim (CC BY-SA 3.0) and ARKitScenes (Apple, non-commercial), filtered for people when downloaded. Every tile was checked by eye: no person. Without the folder (fresh clone, published copy) the slide shows a stand-in drawn in the browser on `bottles.jpg`, labelled as such.
