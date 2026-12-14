# Zen Glasses — TA discussion guide

> **In short.** Four bottles can all be correctly detected as “bottle.” Our AI task is finding **your exact bottle**, even after it moves. We train an image model to put photos of the same item close together as lists of numbers, then test whether it can find the right match. The iPhone headset is how we demonstrate that work.

**Read before Saturday, 12 December 2026.** Start with the training story, then practise one explanation from each of the first five sections. Data preparation is **20%** of the course grade, model building and tuning **40%**, and evaluation **20%**. The problem and report are **10%** each. [Course grading breakdown](README.md#2-why-this-project-scores-well)

[Datasets and splits](#1-datasets-and-splits) · [Inside the model](#2-what-happens-inside-our-model) · [Teaching fingerprints](#what-the-glasses-save-when-you-teach-a-bottle) · [Nine training rungs](#3-the-nine-training-rungs) · [Show the training code](#if-the-ta-asks-to-see-the-training-code) · [Legion and AWS](#where-the-training-ran) · [Results](#5-how-to-explain-the-results) · [TA questions](#7-questions-everyone-should-practise)

## The one-minute training story

> We want to recognise a particular object, like my bottle, among several bottles of the same kind. We start with Stanford Online Products because it gives us many photographs labelled by product ID. We adapt Meta's DINOv3 so it produces a fingerprint that brings pictures of the same item closer and pushes lookalikes apart. We compare nine experiment steps, including training from scratch, freezing the pretrained model, fine-tuning, finding the hardest lookalikes, and trying different losses. Product photos are often too clean for a moving headset. We use CORe50 to check what happens when the same objects move between scenes, then try camera-style changes to the training images and a second training stage on CORe50. We use validation to choose models and keep final test data separate.

## 1. Datasets and splits

**Start with the label.** Two photographs of product ID `A` can form a same-product pair. An image of product ID `B` can be a different-product example even if both are labelled “bottle” by the detector. During training we need those IDs to tell the loss which fingerprints should move closer together. At demo time a user supplies the name and examples of their own bottle. [Training objective](training-and-data.md#1-what-we-train-and-why)

| Data | Use in Zen Glasses |
|---|---|
| **Stanford Online Products (SOP)** | About 120,000 product photos. Main source for the early rungs and the SOP side of validation. Keep the official train/test split and set aside 10% of the training products for validation. Product IDs in one split stay out of the others. |
| **CORe50** | 50 physical objects, including five lookalikes per kind, filmed across 11 sessions. Teach from one session and search in another for the **moved-item check**, which is validation. Rung 8 trains on seven sessions. Sessions 3, 7, and 10 are reserved for final testing. The same object IDs appear across sessions on purpose. |
| **PODS** | Final test on 70 held-out personal objects. The gallery gets three teaching pictures per object. The queries test ordinary views, different poses, clutter, and pose plus clutter. |
| **ARKitScenes and Hypersim** | Filtered room images used to swap backgrounds in rung 7 training. ARKitScenes provides real rooms and Hypersim provides rendered rooms. The swap helps teach that a bottle can be the same bottle after the room changes. |
| **Headset clips** | Final test on footage resembling the actual demo, with teaching pictures taken separately. Use this to check motion, lighting, and real headset views. |
| **Voice command examples and fake data** | Voice examples check whether spoken phrases become the right command. Fake images exercise the code quickly. Both serve separate checks from the object recognition results. |

[Project data and splits](training-and-data.md#5-all-datasets) · [SOP](https://cvgl.stanford.edu/projects/lifted_struct/) · [CORe50](https://proceedings.mlr.press/v78/lomonaco17a.html) · [PODS](https://huggingface.co/datasets/chaenayo/PODS)

### From downloaded pictures to training data

Fix and save the split lists, then prepare the images for each split. Keep each SOP image's product ID with its file path. Keep the object and session IDs for CORe50. The model takes 224 × 224 inputs. **Augmentation** means changing training pictures, for example by cropping or darkening them, while keeping their item labels. Validation checks whether the model can handle views outside those training examples. Versioned split lists and saved run settings make a later comparison repeatable. [Data preparation code](../src/zen_glasses/data/) · [Project data protocol](training-and-data.md#5-all-datasets)

For the **CORe50 moved-item check**, first build a **gallery**, the saved examples, from ten fixed photos of each object in one teaching session. Then use a picture from the separate check session as a **query**, meaning the picture being searched for. Are the closest saved photos from the same physical object? The same object IDs are meant to occur across sessions. One teaching session also belongs to rung 8's seven training sessions. The check session and the three test sessions have their own footage. The protocol saves every fifth frame in the training, check, and test lists to reduce near-duplicate frames. [CORe50 data and moved-item protocol](training-and-data.md#4-data-for-moved-items-replaces-recording-zen-lookalikes)

**Training** updates model weights. **Validation** chooses settings, checkpoints, winners, and cutoffs. **Final test** estimates how the selected setup works on held-out data. The team scores each selected final model on each test set once. **Leakage** means the answer has effectively slipped into an earlier step. If near-identical frames from the same recording were put into train and test at random, the test would be easier than finding the bottle in a new place. SOP separates products, CORe50 and headset clips separate sessions, and PODS preserves its held-out objects. [Evaluation protocol](training-and-data.md#8-how-we-measure-fairly)

## 2. What happens inside our model

**Deep metric learning** means training a neural network to make distances between fingerprints useful. Same-bottle pictures should finish close together. Pictures of another bottle should be farther away. The photos in training have product or object IDs. Those IDs tell the loss which pictures should match. Later, we can compare examples of a bottle with a new ID, even if it was absent from the training data. Teaching that bottle stores examples. Fine-tuning changes weights. **Inference** is running the finished model on a new picture. [What we train](training-and-data.md#1-what-we-train-and-why)

### From a crop to 128 numbers

1. **Prepare the input.** Resize the crop to 224 × 224 pixels and scale its colour values as the model expects. PyTorch holds these values in a **tensor**, an array of numbers with dimensions such as colour, height, and width.
2. **Extract features.** The **backbone** is the main image-processing part of the model. DINOv3-small is a **Vision Transformer**. It divides the picture into 16 × 16 patches, making a 14 × 14 grid of 196 patches. It turns each patch into numbers called a **token** and supplies position information. Its 12 transformer blocks repeatedly mix information across tokens. **Attention** lets a token give more weight to some other tokens than to others, so details from different parts of the image can matter together.
3. **Read the summary.** We take the **CLS token**, a learned summary token that gathers information across the image. For this DINOv3-small backbone, its output has 384 numbers. Meta pretrained the backbone with **self-supervision**, meaning the training signal came from the images themselves. We use that starting point and then fine-tune for our labelled examples. The frozen baseline uses the 384-number features directly.
4. **Produce the fingerprint.** Our **projection head** is the small trainable network after the backbone. A linear layer mixes the input numbers. Batch normalisation regulates their scale. **ReLU** keeps positive values and sets negative values to zero. A second linear layer produces 128 numbers. We scale the final list to length one. This list is the **embedding**, or image fingerprint.
5. **Compare.** **Cosine similarity** measures how closely two vectors point in the same direction. A higher score means a closer match in the model's fingerprint space. The **gallery** holds the saved examples. A **nearest-neighbour** search finds the closest one. The **cutoff**, also called a threshold, is a minimum score for giving a name.

[Backbone and CLS selection](../src/zen_glasses/models/backbones.py) · [Projection head](../src/zen_glasses/models/embedding.py) · [Gallery and similarity](../src/zen_glasses/perception/gallery.py) · [Meta's DINOv3 paper](https://arxiv.org/abs/2508.10104)

**If the TA asks how attention works.** Each patch token produces a **query**, a **key**, and a **value**. A query says what information this token is looking for. A key describes what another token can offer. Comparing the query with all the keys gives weights for mixing the values, which carry the actual information. Multiple attention heads can learn different ways of combining patches. That gives later blocks a way to use evidence from the cap, label, and silhouette together. [Transformer paper](https://arxiv.org/abs/1706.03762)

**If the TA asks where the pretrained knowledge comes from.** Meta trained a large DINOv3 model using signals derived from images. Meta then used that model as a **teacher** for smaller models, including the Vision Transformer Small we use. This is **distillation**. The smaller model learns to imitate useful outputs from the larger one. Our team's stage begins with the resulting small model and fine-tunes it with labelled product and object examples. [DINOv3 training and distillation](https://arxiv.org/html/2508.10104v1#S5)

**Who trained what?** We trained rung 0's **ResNet-18** from random weights. ResNet is a different kind of network that learns small image patterns and combines them, with shortcuts that carry information across layers. Meta trained DINOv3-small and DINOv2-small. We trained the probe in rung 2 and adapted DINOv3 plus our own projection head in later rungs. The demo's “untrained” switch means frozen DINOv3, which is already pretrained by Meta. YOLO-World, the face models, Whisper, and the proposed cloud models are pretrained components. [ResNet paper](https://arxiv.org/abs/1512.03385) · [Project model ownership](training-and-data.md#11-models-we-use-and-who-trained-them)

### What the glasses save when you teach a bottle

1. **Start with one object and give it a name.** “Ahmed's bottle” is the name the wearer wants to see. `bottle` is the kind the detector uses to find a box. Slowly rotate the bottle. The capture code follows one box across frames, checks the crop is large and sharp enough, and collects ten accepted close-ups. If it loses track or runs out of time, it asks you to try again. [Capture and quality checks](../src/zen_glasses/perception/teaching.py) · [Object tracking during teaching](../src/zen_glasses/perception/pipeline.py)
2. **Make one fingerprint per picture for each loaded model.** Each accepted close-up goes through the image model in inference mode. Our fine-tuned model produces 128 numbers. The frozen baseline produces 384. If both models are loaded, ten close-ups give ten fingerprints in each gallery. A cap view and a side view give the model two chances to match a new view. This stage runs locally with the weights fixed. [Embedding code](../src/zen_glasses/models/embedder.py) · [Example creation](../src/zen_glasses/perception/teaching.py)
3. **Save the examples and add them to the search.** The brain saves the name, kind, and fingerprint records in SQLite and keeps the close-up JPEGs on the laptop. The fingerprints are linked to the item and the model that made them. When save succeeds, the brain adds them to that model's live gallery. If a replacement model loads later, the brain can run the saved close-ups through it again. [Item enrolment and save](../src/zen_glasses/enrolment/items.py) · [Gallery restore at startup](../src/zen_glasses/api/startup.py)
4. **Find the taught bottle later.** The same model fingerprints the new crop and compares it with saved fingerprints of eligible bottles. The closest individual example supplies the candidate name. The cutoff and tracker decide whether to display it. Switching models switches galleries too, so a fresh 128-number fingerprint is searched only against examples from that same model. [Gallery lookup](../src/zen_glasses/perception/gallery.py) · [Threshold and tracking](../src/zen_glasses/perception/pipeline.py)

TA wording to practise. **Training** changes the model's weights using the public datasets. **Teaching** adds examples for this particular item using that finished model. **Recognition** searches those examples to name a new picture.

### One triplet and one weight update

Take three photos. The **anchor** is my bottle on the desk. The **positive** is my bottle by the door. The **negative** is a teammate's lookalike bottle. Triplet loss asks for the anchor to be closer to the positive than to the negative by a gap called the **margin**. Suppose the same-bottle distance is `0.50`, the other-bottle distance is `0.60`, and the margin is `0.20`. This triplet's loss is `max(0, 0.50 − 0.60 + 0.20) = 0.10`. If the other-bottle distance reaches `0.75`, this triplet's loss is zero because the gap is already large enough. The figures here are a worked example. [Project triplet implementation](../src/zen_glasses/models/losses.py) · [Triplet loss paper](https://arxiv.org/abs/1503.03832)

`training_step` in the runner performs one update. This excerpt shows its main lines. [Training runner](../src/zen_glasses/train/runner.py)

```python
loss = loss_bundle.fn(model(x), y, batches.generator)
optimizer.zero_grad()
loss.backward()
optimizer.step()
batches.scheduler.step()
```

Here `x` is a batch of pictures and `y` holds their item IDs. `model(x)` runs the **forward pass** and produces fingerprints. The loss turns the mistakes into one number. `zero_grad()` clears the previous update's gradients. `backward()` does **backpropagation**, which computes how changing each trainable weight would affect the loss. The **optimiser** uses those gradients to update the weights. We use **AdamW**, which adjusts updates using recent gradients and applies weight decay to discourage large weights. The **learning rate** controls the size of updates. The **scheduler** changes it during the run. A frozen layer keeps its existing weights. [PyTorch training and gradients](https://docs.pytorch.org/tutorials/beginner/basics/autogradqs_tutorial.html) · [Training settings](training-and-data.md#3-how-training-runs)

**Three details behind a real training run.**

- **Why put several pictures of every product in the batch?** With a `32 × 4` batch, each anchor can see three other views of its own product and photos of 31 other products. The batch-hard code compares fingerprints across the batch. Because the vectors are scaled to length one, higher cosine similarity means shorter distance. It can therefore find the hardest positive and negative for each anchor. The margin decides when their separation is sufficient. [Batch sampling](../src/zen_glasses/data/sampler.py) · [Loss and mining code](../src/zen_glasses/models/losses.py)
- **Why use warm-up and cosine decay?** Many fine-tuning configs start with small steps and raise the learning rate during the first epoch. This is **warm-up**. The scheduler then gradually reduces the learning rate along a cosine curve so later updates are smaller. The head and backbone can start with different rates, and the scheduler scales both. Rung 0's recorded run used a constant rate. [Scheduler code](../src/zen_glasses/train/schedule.py) · [Rung 3 config](../configs/rung3.yaml) · [Rung 0 config](../configs/rung0.yaml)
- **What does `bf16` change?** **Mixed precision** lets PyTorch use a shorter number format for supported operations, which can save GPU memory and speed up computation. The runner enables bfloat16 on CUDA GPUs with native support and records the precision used. Rung 4 computes its batch similarity matrix inside mixed precision. Rung 3 uses a different triplet calculation. Together with the tuning changes, that is a reason to describe the rung 3 to 4 gain as a comparison of recorded setups. [Precision code](../src/zen_glasses/train/schedule.py) · [Recorded comparison caveat](training-and-data.md#3-how-training-runs) · [PyTorch mixed precision](https://docs.pytorch.org/tutorials/recipes/recipes/amp_recipe.html)

## 3. The nine training rungs

A **rung** is a step in the experiment ladder. Think of rungs 0–2 as reference points, 3–6 as ways to train the model, and 7–8 as ways to handle real camera views and moved items. Here is the ladder and its recorded **SOP validation Recall@1**, the percentage of validation searches where the correct product comes first. The frozen starting point and the model trained from scratch are different baselines. Later rows test changes that can help or hurt. [Training ladder](training-and-data.md#22-the-rungs) · [Saved validation results](../results/ladder_validation.csv)

| Rung | What the team tried and why | SOP validation Recall@1 |
|---|---|---:|
| **0** | Train ResNet-18 and a head from scratch with random triplets. See what a model can learn without pretrained weights. | 46.90% |
| **1** | Freeze DINOv3-small and use nearest neighbour. Measure how good the ready-made features are by themselves. | 76.20% |
| **2** | Freeze DINOv3 and train a **linear probe**, a simple logistic-regression classifier, to predict the training product IDs. Compare its normalised output scores as fingerprints for the SOP validation run. The score dropped. The classifier learned to predict the IDs in the training set. | 70.52% |
| **3** | Fine-tune the last two DINOv3 blocks and the new head using triplet loss. Pick the same-item and different-item photos randomly within the batch. See whether adapting the image features helps. | 81.51% |
| **4** | Add **batch-hard mining**. For each anchor, pick its farthest same-item photo and closest different-item photo inside that batch. These give the model the strongest challenges. The recorded row also uses tuned settings. | 91.41% |
| **5** | Compare five loss functions. This asks which training rule produces the most useful fingerprints. Triplet won on SOP validation. | 91.58% |
| **6** | Compare training the last two blocks, training all blocks, and adding **LoRA** adapters. Try each with and without smaller learning rates for earlier layers. Select using both SOP and moved-item validation. The last-two-block setup won and the selected backbone was blended 50/50 with the original DINOv3. | 89.24% |
| **7** | Reuse rung 6's winning training setup with **augmentation**, which means making realistic changes to training images. Add moving-camera blur, low light, tilt, crop changes, indoor backgrounds, and lamp colours. See if this helps when the headset view differs from a product photo. | Pending in the saved table |
| **8** | Continue from rung 7 at a lower learning rate on CORe50. Learn from the same physical objects filmed in different sessions. Check whether it recognises a bottle after it moves and still works on unseen SOP products. | Pending in the saved table |

### Rungs 0–2 give us three starting points

Rung 0 asks how far we get with random weights and our own training data. Rung 1 asks what we get from Meta's pretrained features straight away. Those two runs also use different backbone architectures, so the score gap combines more than one change. Rung 2 asks whether a small supervised classifier can improve frozen features for our task. It learns using **cross-entropy**, a loss that encourages the correct training ID to get a higher score. In the recorded SOP validation run we compare the classifier's normalised scores by nearest neighbour. Its lower result is worth explaining. Learning to classify known products can make that representation less useful when comparing unfamiliar ones. [Frozen runner and probe](../src/zen_glasses/train/frozen.py) · [Baseline scores](../results/ladder_validation.csv)

### Rungs 3 and 4 change how the model learns

**Fine-tuning** starts from pretrained weights and lets some or all of them change for our task. In rung 3 the first ten DINOv3 blocks stay frozen. The last two and the new projection head receive weight updates. The config gives the new head a larger learning rate than the pretrained blocks. The head has to learn the new fingerprint while the backbone adapts what it already knows. Rung 4 keeps this approach and changes **which examples the triplet loss sees**. The farthest photo of the same bottle might be the one under a different lamp. The closest photo of another bottle might show the same cap and angle. Picking those within the batch gives the model harder mistakes to learn from. The recorded rung 4 also uses tuned settings, so the jump from rung 3 cannot be assigned to mining alone. [Rung 3 config](../configs/rung3.yaml) · [Tuned rung 4 config](../configs/rung4_tuned.yaml) · [Triplet selection code](../src/zen_glasses/models/losses.py)

### Rung 5 changes what counts as a mistake

Contrastive loss works on pairs and rewards closeness for matches and separation for different objects. Triplet compares a match and a lookalike against one anchor. Multi-similarity selects and weighs several informative pairs in the batch. ArcFace learns an angle-based centre for each training ID and requires extra separation from the other centres. Supervised Contrastive, or **SupCon**, pulls together multiple same-ID views while comparing them with the other IDs in the batch. The names describe different ways of scoring the same learning problem. [Loss factory](../src/zen_glasses/models/losses.py) · [Contrastive](https://doi.org/10.1109/CVPR.2006.100) · [Triplet](https://arxiv.org/abs/1503.03832) · [Multi-similarity](https://arxiv.org/abs/1904.06627) · [ArcFace](https://arxiv.org/abs/1801.07698) · [SupCon](https://arxiv.org/abs/2004.11362)

### Rung 6 changes which weights are allowed to adapt

Five base choices make ten versions when each is tested with and without layer-wise learning-rate decay. The choices are the last two blocks, all blocks, and LoRA at ranks 4, 8, and 16. Full fine-tuning gives the model the most freedom to adapt and needs more training memory. LoRA trains small add-on matrices that change part of the backbone's behaviour. A **rank** controls the size of those add-ons. **Layer-wise learning-rate decay** makes earlier blocks change less than later ones. For **weight blending**, we average corresponding backbone weights from the original and fine-tuned models and keep the trained head. The aim is to retain useful general vision features while keeping what we learned about lookalikes. The blend itself takes no extra training steps. [Rung 6 configurations](../configs/rung6/) · [LoRA paper](https://arxiv.org/abs/2106.09685) · [WiSE-FT paper](https://arxiv.org/abs/2109.01903)

The team first picked the fine-tuning style, then compared its unblended backbone with three mixes. A 50/50 mix means every backbone weight sits halfway between its original and fine-tuned values. The head stays from the trained run. The saved 89.24% is the SOP result **after** that blend was chosen. [Decision 24](design.md#decisions) · [Saved rung 6 scores](../results/ladder_validation.csv)

**LoRA inside a block.** In this code, each attention block keeps its original query, key, and value weights frozen. The trainable adapter compresses the input into a few numbers and expands them back into a small correction. Rank 4, 8, or 16 is the width of that middle step. The correction starts at zero, so the backbone starts with the pretrained behaviour. The adapter weights and the projection head can then learn for our task. [LoRA implementation](../src/zen_glasses/models/lora.py) · [Training optimiser groups](../src/zen_glasses/train/runner.py)

### Rungs 7 and 8 address the gap between a product photo and the headset

- **Rung 7 changes the SOP training pictures.** It reuses rung 6's winning training settings and starts with pretrained DINOv3 weights. Blur, tilt, partial views, and low light imitate the headset. A background swap can put a product photographed on white into a filtered room image. A lamp colour change imitates warm or cool indoor light. These are transformed training examples with the original product ID. [Rung 7 config](../configs/rung7.yaml)
- **Rung 8 changes the training dataset and resumes from a checkpoint.** Load the actual best model saved by rung 7 and fine-tune it at a lower learning rate on seven CORe50 sessions. A same-object pair can now show the same bottle in two real scenes. To see whether the extra training helps, look at moved-item performance and SOP performance together. A stronger result on one can come with a weaker result on the other. [Rung 8 config](../configs/rung8.yaml) · [Decision 24](design.md#decisions)

## 4. How a training run works

**Follow the sequence.** The YAML config names the data, backbone, trainable layers, loss, and settings. The batch sampler assembles pictures with their IDs. Each training step produces fingerprints, calculates the loss, and updates the trainable weights. At the end of an epoch, the runner scores validation and saves the best checkpoint so far. The project can then compare settings, check folds, and repeat seeds before the final evaluation. [Training runner](../src/zen_glasses/train/runner.py) · [Study and cross-check code](../src/zen_glasses/train/search.py)

### If the TA asks to see the training code

Show **rung 3** first. It is a real run and the first rung that fine-tunes DINOv3. Open these files in order and follow one batch from photos to updated weights.

1. **Open `configs/rung3.yaml` and point to `backbone`, `model`, and `training`.** Say “This run starts with Meta's pretrained DINOv3-small. We train its last two blocks and our 128-number projection head. The batch sampler picks 32 product IDs and four pictures per ID. The labels say which photos show the same product.” The command `uv run python -m zen_glasses.train --config configs/rung3.yaml` reads this config and runs the experiment. [Rung 3 config](../configs/rung3.yaml#L11) · [Command entry point](../src/zen_glasses/train/runner.py#L453)
2. **Open `EmbeddingModel.forward`.** Say “`x` is the batch of pictures. The backbone reads each one. Our head turns the backbone's features into 128 numbers. `normalize` scales each fingerprint to length one, which makes it straightforward to compare directions.” [Model forward pass](../src/zen_glasses/models/embedding.py#L49)
3. **Open `training_step` in `runner.py` and point to the update.** Say “`model(x)` makes the fingerprints. `y` holds the product IDs. Triplet loss uses those IDs to choose two views of the same product and a different product. `loss.backward()` calculates the gradients. `optimizer.step()` uses them to update the head and the two unfrozen blocks.” If asked what changes in rung 4, open `hardest_pairs` to show how it picks the most distant same-product view and the closest different-product view in the batch. [One training step](../src/zen_glasses/train/runner.py#L231) · [Random triplets in rung 3](../src/zen_glasses/models/losses.py#L101) · [Hardest pairs in rung 4](../src/zen_glasses/models/losses.py#L55)
4. **Scroll to the epoch loop and then show the saved log.** Say “The runner repeats that update on batches. After each epoch, validation checks whether each photo's nearest result has the correct product ID. When the score improves, the runner saves the weights in `best.pt`.” In the actual rung 3 log, epoch 0 checks the pretrained backbone with our newly initialised head before any update. It scored **69.32%** Recall@1 on SOP validation. Epoch 20 was the best checkpoint at **81.51%** on that split. [Epoch loop and checkpoint](../src/zen_glasses/train/runner.py#L352) · [Real rung 3 log](../results/rung3_log.csv)

If the TA wants to see the code run, `make smoke` exercises the same training runner on a small generated dataset using the CPU. Open the saved rung 3 log to show the real experiment's measurements. [Smoke target](../Makefile#L28)

### When someone says “round,” ask which unit they mean

| Term | What it means here |
|---|---|
| **Batch and step** | A batch is a group of pictures for one update. A typical `32 × 4` batch means 32 products with four pictures each. This gives the loss both same-product and different-product examples. A step is one weight update. |
| **Epoch and checkpoint** | An epoch is one pass through the run's training batches. A checkpoint saves the model at a given point. We use validation to select the best checkpoint. **Early stopping** can end a run if the validation score stops improving. |
| **Optuna trial** | One attempt with a combination of **hyperparameters**, which are settings chosen outside the model, such as the learning rate or batch size. Short trials train on a subset of the training products and score on validation. The strongest settings then get a full run for each candidate loss or style. The full-run scores choose the winner. |
| **Fold** | A slice of the available training products used in a cross-validation round. With three folds, train on two and check the third, then rotate. This checks whether the setting works across different held-out product groups. The official test set stays sealed. |
| **Seed** | A starting number for random choices such as shuffling photos. Repeating runs with seeds 0, 1, and 2 checks how much the answer changes with that randomness. Several seeds can use the same data split. |

For rungs 6–8, the winner rule gives equal weight to SOP validation Recall@1 and moved-item Recall@1. Rung 6 chooses each full run's checkpoint on SOP validation, then uses the two-score average to choose among styles and blends. Rungs 7 and 8 use the two-score average for checkpoint selection too. The protocol includes tuning, folds, and repeated seeds where specified. The evidence table records what actually ran. In particular, the rung 0 and rung 3 rows each come from one seed with default settings. [Training and validation protocol](training-and-data.md#3-how-training-runs) · [Saved run notes](../results/ladder_validation.csv)

### Where the training ran

| Place | What the project used it for |
|---|---|
| **Legion laptop with NVIDIA RTX 3060 Laptop GPU** | The recorded ResNet-18 from-scratch run **(rung 0)** and first DINOv3 fine-tune **(rung 3)** ran on this machine using CUDA, NVIDIA's GPU platform. The project also kept Legion results for rung 4. |
| **AWS SageMaker in `us-east-1` (Northern Virginia)** | The main **rung 4** comparison reran the tuned settings and three seeds on `ml.g6.2xlarge`. The saved **rung 5** triplet winner seeds ran on `ml.g6.4xlarge`. All ten **rung 6** settings searches ran on SageMaker across G6 sizes. These G6 jobs used NVIDIA L4 GPUs. The team chose and checked the rung 6 blend on the Mac. |
| **M5 MacBook Air** | Local frozen extraction and probe runs **(rungs 1 and 2)**, local evaluation including the reported **rung 6** scores, and the laptop that runs recognition in the demo. The saved results call the Apple GPU path `mps`. |
| **Kaggle or Google Colab** | Alternative GPU notebook environments. The repo includes a notebook to run the same training code there. The ladder results above use the devices listed in their saved rows. |

The approved training plan also supports **rungs 7 and 8** on SageMaker. Their final validation rows are pending in the saved table. The AWS rung 4 rerun gives rung 5 a closer comparison with the same GPU family and software setup. Keep the Legion and AWS seed results separate when explaining that comparison. [Recorded devices and run notes](../results/ladder_validation.csv) · [Rung 4 and 5 AWS plan](../specs/125-rung5-tuned-configs/spec.md) · [Rung 6 search jobs](../specs/131-rung6-tuned-configs/spec.md) · [AWS Regions](https://docs.aws.amazon.com/global-infrastructure/latest/regions/aws-regions.html) · [Notebook workflow](quick-tests/training-time.md#how-one-rung-runs-in-a-notebook-kaggle-or-colab)

### What an AWS training job does

1. **Prepare the job.** The launcher specifies the exact Git commit, YAML config, run mode, and GPU machine type. A **container image** supplies a repeatable software environment with Python and GPU PyTorch. **S3** is private AWS file storage for the approved input bundles and run outputs.
2. **Run our code.** SageMaker starts a temporary GPU machine, supplies the approved public data, and runs the same training or search code we can invoke locally. For SOP, the input contains training and validation pictures only. The later job package adds the approved CORe50 sessions and filtered room pictures, plus rung 7's saved checkpoint when starting rung 8. The final test pictures and personal teaching examples stay local.
3. **Bring back the evidence.** The job writes checkpoints and logs to S3. We download the run folder and verify the saved file hashes. It records the config, seed, code commit, GPU, and precision so the team can explain how the result was produced. The finished model can be exported and loaded locally on the Mac for the demo.

[Project AWS training workflow](../specs/119-sagemaker-training/spec.md#user-scenarios--testing-mandatory) · [Later jobs and inputs](../specs/130-rung78-moved-item-code/spec.md#h-sagemaker) · [Job code](../src/zen_glasses/sagemaker/job.py) · [SageMaker training jobs](https://docs.aws.amazon.com/sagemaker/latest/dg/how-it-works-training.html)

### Where to point in the repo

- **Set up and choose a run.** Python 3.12 is the local default. `uv` installs and runs the locked Python environment, like the dependency and runner part of Maven. A YAML config is like a Spring `application.yml` for an experiment. It gives the model, data, and training settings. A **GPU** speeds up the numerical work. [Package dependencies](../pyproject.toml) · [Example rung 3 config](../configs/rung3.yaml) · [Training notebook](../notebooks/train_rung.ipynb)
- **Load pictures, train, and score.** The `data/` package prepares the splits and crops. The batch sampler groups photos by ID. The runner uses **PyTorch** for tensors, gradients, and updates, **timm** to load the image backbone, and **pytorch-metric-learning** for several of the compared losses. `search.py` runs settings search and cross-checks. `evaluate/` ranks fingerprints and produces measurements. Streamlit's lab app lets us inspect training. [Data and sampler](../src/zen_glasses/data/) · [Runner](../src/zen_glasses/train/runner.py) · [Settings search](../src/zen_glasses/train/search.py) · [Evaluation](../src/zen_glasses/evaluate/) · [Lab app](../app/app.py)
- **Get the result onto the laptop.** A fine-tuning run saves `metadata.json` with its config, seed, commit, and device, `log.csv` with the score by epoch, and `best.pt` with the best checkpoint. Export writes `model.safetensors` with the weights and `manifest.json` with the name, source, fingerprint size, cutoff, and checksum. The checksum allows the loader to check the weights file. At startup the brain looks for `artifacts/zen-ft/` and `artifacts/dinov3-frozen/`. [Run records](../src/zen_glasses/train/records.py) · [Export code](../src/zen_glasses/export/package.py) · [Brain model loading](../src/zen_glasses/api/startup.py)

Three commands worth recognising. The real-data training command requires the prepared SOP data. `make smoke` uses small fake data on CPU to check that the pipeline runs end to end. [Make targets](../Makefile) · [Training entry point](../src/zen_glasses/train/__main__.py)

```sh
make setup
make smoke
uv run python -m zen_glasses.train --config configs/rung3.yaml
```

## 5. How to explain the results

- **Recall@1** asks how often the first result is the correct item. **Recall@5** asks whether a correct match is among the first five. **MAP@R** also rewards putting multiple correct matches high in the ranking. It looks at the first `R` results, where `R` is the number of relevant gallery pictures for that query. In **leave-one-out** evaluation on SOP, each validation picture searches the other validation pictures, with the exact query picture removed from its own search. [Retrieval metrics code](../src/zen_glasses/evaluate/retrieval.py)
- **Precision** asks what share of names actually said are correct. **Coverage** asks how often the app says a name at all. Raising the cutoff can give fewer wrong names and more “not sure” replies. The project picks a cutoff on validation with at least 95% precision, balancing correct names with how many opportunities it catches. Real demo conditions can give different results. [Cutoff selection code](../src/zen_glasses/evaluate/threshold.py)
- A **95% confidence interval** expresses uncertainty in a score or difference. The project uses a **bootstrap**, which means drawing from the measured objects again, with replacement, and recomputing the score many times. Whole-object intervals matter because photos of the same item are similar. To compare two rungs, the same draws are used for both. If the difference interval includes zero or is missing, our wording is “no clear difference.” [Statistics protocol](training-and-data.md#8-how-we-measure-fairly)
- **What the table actually says.** Frozen DINOv3 beat frozen DINOv2 on SOP validation by 5.9 percentage points, with a 95% interval from +5.0 to +6.8 points. The tuned rung 4 and winning rung 5 means were 91.41% and 91.58% on SOP validation. That small gap alone gives no clear evidence of an improvement. Rung 6 recorded 89.24% on SOP validation and 59.57% on the CORe50 moved-item validation check. Those numbers answer different questions. The live bottle demonstration and the final held-out tests have separate evidence. [Backbone comparison](quick-tests/backbone.md) · [Validation results](../results/ladder_validation.csv) · [Metrics summary](../results/ladder_summary.csv)

**Snapshot for rehearsal, 10 December 2026.** The saved validation rows go through rung 6. Rung 7, rung 8, and held-out final scores are pending in those files. Check the latest saved scores before quoting figures on Saturday.

**If two sources sound different.** The early build instructions name DINOv2 for the baselines. Decision 2 and the run configs use DINOv3 as the main backbone and retain DINOv2 for comparison. The training notes describe learned feature scaling for rung 2. The runner and its recorded SOP row use normalised probe scores. [Early baseline instructions](implementation-plan.md#phase-13-shared-model-parts-and-the-two-baselines-rungs-1-and-2-code-tasks-101-and-102) · [Decision 2](design.md#decisions) · [Rung 2 code](../src/zen_glasses/train/frozen.py) · [Validation results](../results/ladder_validation.csv)

## 6. The demo in brief

The iPhone joins the laptop's local Wi-Fi or hotspot and scans a pairing QR code. **FastAPI** on the laptop is the equivalent of the Spring Boot web server. It serves the plain HTML, CSS, and JavaScript pages over trusted HTTPS. The phone sends frames on a **WebSocket**, a connection that stays open for messages in both directions. Pretrained **YOLO-World** locates each bottle. Our model compares fingerprints and the laptop sends labels back to the headset and Audience screen. SQLite stores confirmed sightings and reminders. The local phone-to-laptop loop can work on Wi-Fi without internet. [System diagram and routes](system.md#1-the-big-picture) · [YOLO-World paper](https://arxiv.org/abs/2401.17270)

On the selected demo branch, `task/405-mission-control` at `1352091`, the start, pairing, headset, and Audience pages are wired. Teach, sightings, and item reminders have backend code. Real object recognition and the switch between frozen and fine-tuned models depend on the local model files. The voice and typing controls call assistant routes absent from that server. The deck labels its replays. Press **L** on a demo slide to open the live Audience view. [Presentation spec](../specs/410-presentation/spec.md) · [Deck controls](../presentation/README.md)

**Privacy in one answer.** The live stream, face fingerprints, and database stay local. The approved on-request cloud design allows command audio or text, a single picture for an explicit Ask, or matching memory records for a memory question. Cloud use can be switched off. Local recognition uses the trained model on the laptop. [Privacy and security rules](../RULES.md#2-privacy-and-security-never-break-these-if-a-task-seems-to-need-it-stop-and-ask) · [Decision 13](design.md#decisions)

<details>
<summary>Feature-by-feature reference for demo questions</summary>

| Feature | What happens under the hood | Status on the selected demo branch |
|---|---|---|
| **Which one is mine?** | Compare fingerprints for the four bottle crops and name the match only when it clears the cutoff and stays steady. The Audience switch selects our trained model or frozen DINOv3, each with its own saved fingerprints and cutoff. | Recognition and switch wired. Both local model packages are needed for the comparison. |
| **Teach a new item** | Give the bottle a name and collect about ten useful close-ups from several views. Save the name, close-ups, and fingerprints. The gallery can use them immediately after teaching. The saved close-ups also let the brain regenerate fingerprints if the model changes. | Capture and item enrolment API present. **Enrolment** means saving examples of a named item. The spoken “this is mine” entry point depends on the assistant. |
| **Where did I leave it?** | Read the latest confirmed sighting for that item and display its time and picture. The timestamp is the evidence. A shelf or desk may be visible in the photo. | Last-seen API and Audience sightings present. The conversational version depends on the assistant. |
| **Item reminders** | Save a note against the item's ID. A confirmed match for that ID can trigger a reminder card. The other three bottles have different identities. | Item reminder API and live delivery present. Creating a reminder by speech depends on the assistant. |
| **People** | In the design, pretrained **YuNet** finds a face and **SFace** creates the face fingerprint. The wearer's naming action adds a known face. That name can appear in sightings and trigger a person reminder. People who have never been named remain unknown. | Approved design. Person recognition and person reminders are covered in the “meet the TA” replay. |
| **Voice and typing** | Speech-to-text writes down the words. The language model proposes a command from a fixed list, such as “add reminder,” with details such as the item and message. The server checks those details. Typing starts at the text step. The approved backup uses local `faster-whisper` for speech and fixed phrases to pick commands. | Browser controls present. The selected server lacks the assistant routes. |
| **Ask about what I see** | For “read this menu,” send the question and one picture to a pretrained cloud vision model. Show and speak its answer. The vision model can return text only. | Approved design and replay. |
| **Did I do it today?** | The designed rule logs an up-close sighting when a named item fills at least 15% of the frame for at least two seconds. A reply can say “I saw the medicine held up close at 08:14.” This is evidence of seeing the box. | Approved design for the live app. |
| **Video search** | Run object recognition on sampled frames from a walk-through file. Use the position in the clip and a saved snapshot to answer where the item was seen. | A standalone video memory path exists. An upload-and-search page is part of the design. |
| **Forget** | Ask for confirmation. Remove the target's examples, fingerprints, sightings, reminders, and related files so it stops appearing by name. | Approved design and replay. |

[Feature requirements](requirements.md) · [Enrolment API](../src/zen_glasses/api/enrolments.py) · [Memory API](../src/zen_glasses/api/memory.py) · [Reminder engine](../src/zen_glasses/reminders/engine.py) · [Video memory code](../src/zen_glasses/perception/video_memory.py) · [OpenCV model zoo](https://github.com/opencv/opencv_zoo) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper)

</details>

## 7. Questions everyone should practise

| If the TA asks… | Say it in your own words |
|---|---|
| **Why metric learning?** | We want the model to recognise a newly taught object by comparing a few examples. We train it to produce useful fingerprints, then add examples to the gallery when the wearer teaches an item. |
| **What did your group actually train?** | We trained ResNet-18 from scratch as a baseline and a classifier on frozen features as another comparison. Our main work fine-tunes Meta's DINOv3 and trains our projection head. YOLO-World is a pretrained detector for finding the object. |
| **Can you show where the model actually learns?** | In `training_step`, `model(x)` makes fingerprints, triplet loss checks them against the product IDs, `loss.backward()` computes gradients, and `optimizer.step()` changes the trainable weights. |
| **Where did you train the model?** | We used the Legion for rungs 0 and 3, then AWS SageMaker with NVIDIA L4 GPUs for the main rung 4 comparison, rung 5, and rung 6 work. We brought the files back for local checks and run the demo model on the Mac. |
| **What exactly happens when you teach a bottle?** | The app collects ten clear close-ups. The finished model turns each one into a fingerprint and the laptop adds the examples under the new name. The model's weights stay fixed. |
| **Why use both SOP and CORe50?** | SOP gives many labelled products and checks how we generalise to unseen IDs. CORe50 shows the same physical objects in different scenes, which tests what happens when a taught item moves. |
| **What changes between rungs 3, 4 and 5?** | Rung 3 opens the last two blocks for training. Rung 4 picks harder triplets inside the batch. Rung 5 compares five ways to calculate the loss and chooses from full-run validation scores. |
| **Why compare LoRA, partial and full fine-tuning?** | They let different amounts of the backbone change. We want to gain lookalike recognition while keeping features useful outside studio product photos. Full training also needs more memory. |
| **What is the difference between rung 7 and rung 8?** | Rung 7 makes SOP training pictures resemble headset views. Rung 8 starts from rung 7's saved weights and trains on real objects filmed in several scenes. |
| **What is the difference between a trial, a fold, and a seed?** | A trial tries settings. A fold changes which group of products is used for checking. A new seed changes random choices like shuffling or initial weights. |
| **How do you avoid leakage?** | SOP separates product IDs. CORe50 separates sessions. We use validation for every choice and save the test sets for final scoring. Randomly mixing adjacent video frames across splits would make the problem too easy. |
| **Why did rung 6 get a lower SOP score than rung 5?** | Rung 5 chose the best loss using SOP validation. From rung 6 onward we also care about recognising the same object after it moves. The scores establish the SOP drop. We need comparable moved-item evidence to say what the change gained there. |
| **Can you claim 91.58% on the headset?** | 91.58% is the recorded SOP validation Recall@1 for rung 5. Headset performance needs its own test, and a live demo is its own evidence. |
| **What if the bottles really look identical?** | The camera needs clues such as a scratch, cap detail, or visible pattern. A new angle or blur can hide those clues. The threshold lets the app say “not sure,” although it can still make mistakes. |

**Rehearse in three turns.** One person explains SOP, CORe50, and the split rules. One traces a picture through the backbone and explains a triplet weight update. One walks the ladder and reads the results with their limits. Then rotate. If everyone can do all three, use the demo section to practise the phone walkthrough. [Demo script and checks](demo-and-report.md)
