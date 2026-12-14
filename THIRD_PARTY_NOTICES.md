# Third-party notices

> **In short.** The [MIT licence](LICENSE) covers the code and documents we wrote. Everything on this page belongs to other people and keeps its own licence. This is a summary to help you, not legal advice: read the original terms before you reuse something.

## Copied into this repository

| What | Where | Licence |
|---|---|---|
| Barlow Semi Condensed font | `src/zen_glasses/api/static/fonts/` | [SIL OFL 1.1](src/zen_glasses/api/static/fonts/OFL.txt) |
| Instrument Sans font | `presentation/vendor/fonts/` | [SIL OFL 1.1](presentation/vendor/fonts/OFL-instrument-sans.txt) |
| JetBrains Mono font | `presentation/vendor/fonts/` | [SIL OFL 1.1](presentation/vendor/fonts/OFL-jetbrains-mono.txt) |
| three.js r159 | `presentation/vendor/` | [MIT](presentation/vendor/LICENSE-three.txt) |
| GSAP 3.12.5 | `presentation/vendor/` | [GSAP standard licence](https://gsap.com/standard-license): free to use, but **not** an open source licence |
| Stock photos | `presentation/photos/`, and inside some pictures in `docs/images/` | [Unsplash licence](https://unsplash.com/license); each photo is listed in [SOURCES.md](presentation/photos/SOURCES.md) |
| Numbers worked out from CORe50 photos | `presentation/data/fingerprints.js`, `docs/images/watch-it-learn.jpg` | From [CORe50](https://vlomonaco.github.io/core50/) (Lomonaco and Maltoni, 2017), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Assistant skills by Matt Pocock | `.claude/skills/` (`codebase-design`, `diagnosing-bugs`, `grill-me`, `grilling`, `handoff`, `pr`) | [MIT](licenses/mattpocock-skills.txt); part of `pr` comes from HumanLayer, [Apache 2.0](licenses/humanlayer.txt) |
| Assistant skill `e2e` by Tester Army | `.claude/skills/e2e/` | [Apache 2.0](licenses/tester-army-e2e.txt) |
| GitHub Spec Kit | `.specify/`, `.claude/skills/speckit-*` | [MIT](licenses/spec-kit.txt) |

## Installed or downloaded separately

These are not in the repository. `make setup` installs the libraries, and you download the models yourself.

| What | Used for | Licence |
|---|---|---|
| [Ultralytics](https://github.com/ultralytics/ultralytics) and its [CLIP copy](https://github.com/ultralytics/CLIP) | Running the YOLO-World object detector | **AGPL-3.0** |
| [DINOv3-small](https://github.com/facebookresearch/dinov3/blob/main/LICENSE.md) | The starting point for our model | DINOv3 License (Meta) |
| DINOv2-small | One comparison | Apache 2.0 |
| YuNet and SFace (OpenCV) | Finding and recognising faces | MIT and Apache 2.0 |
| [Parakeet TDT 0.6B v2](https://huggingface.co/mlx-community/parakeet-tdt-0.6b-v2) (NVIDIA) | Speech to text on a Mac | CC BY 4.0 |
| Whisper | Backup speech to text on the laptop | MIT |
| [Qwen3 4B Instruct](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit) | Understanding commands without the cloud | Apache 2.0 |
| Silero VAD | Noticing when someone speaks | MIT |
| Other Python libraries | Everything else | Mostly MIT, BSD and Apache 2.0; each one is listed in `uv.lock` |

**About the AGPL.** Our own files stay MIT, so you can reuse them alone. When you run the app with Ultralytics, the two work as one program. If you share that program or offer it over a network, the AGPL can require you to offer its full source code under the AGPL.

**About trained models.** No trained weights are in this git repository. Our published trained model is hosted separately on Hugging Face at [iMedoV8/Zen](https://huggingface.co/iMedoV8/Zen) under the DINOv3 License (**Built with DINOv3**), for research and non-commercial use. If you share a model trained from DINOv3 with this code, the DINOv3 License asks you to pass on a copy of it under the same terms.

## Datasets

None of these pictures are in the repository, only lists of file names in `splits/`. Get each dataset from its official source.

| Dataset | Terms we found |
|---|---|
| [Stanford Online Products](https://cvgl.stanford.edu/projects/lifted_struct/) (Song et al., 2016) | For research. The official page states no licence, so do not share the pictures |
| [CORe50](https://vlomonaco.github.io/core50/) | CC BY 4.0 |
| [PODS](https://huggingface.co/datasets/chaenayo/PODS) | MIT |
| [ARKitScenes](https://github.com/apple/ARKitScenes) | Apple's non-commercial licence |
| [Hypersim](https://github.com/apple/ml-hypersim) | CC BY-SA 3.0 |
