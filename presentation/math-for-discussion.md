# Zen Glasses: the math, for the discussion

> **In short.** Every formula our project uses, in the order a picture travels: picture → tokens → attention → fingerprint → distance → loss → weight update → score → confidence interval → "not sure" cutoff. Each part has the formula, what it means in plain words, our real numbers, and a question the doctor may ask. The numbers come from the code (`src/zen_glasses/`), the configs (`configs/`) and `results/`. Formulas for rung 5's other losses are the standard ones from their papers, as used by the `pytorch-metric-learning` library.

---

## 0. The whole project in one line

We learn a function **f** that turns a picture **x** into 128 numbers on a sphere, so that

```
‖f(x₁) − f(x₂)‖ is small   when x₁, x₂ show the same item
‖f(x₁) − f(x₂)‖ is large   when they show lookalikes
```

Recognising an item is then just: **find the nearest saved fingerprint**. This is called **deep metric learning**: we learn the *distance*, not a list of class names.

---

## 1. A picture becomes tokens

| Step | Math | Our numbers |
|---|---|---|
| Resize | x ∈ ℝ^(3×224×224) | 3 colours, 224 × 224 pixels |
| Cut into patches | 224 / 16 = 14 → 14 × 14 grid | **196 patches** of 16 × 16 pixels |
| Each patch → token | t = W·vec(patch) + b | each token has **d = 384** numbers |
| Extra tokens | 1 summary (CLS) + 4 register tokens | **201 tokens** in all |

So the model holds a 201 × 384 table of numbers and refines it through 12 blocks.

---

## 2. Attention (inside each of the 12 blocks)

Each token is turned into three vectors:

```
Q = X·W_Q     K = X·W_K     V = X·W_V          (X is the 201 × 384 token table)

Attention(Q, K, V) = softmax( Q·Kᵀ / √d_k ) · V
```

- **Q·Kᵀ** is a 201 × 201 table: how much each token "matches" every other token (a dot product).
- **softmax** turns each row into weights that are positive and add up to 1:  softmax(z)ᵢ = e^(zᵢ) / Σⱼ e^(zⱼ).
- Multiplying by **V** mixes the tokens' information using those weights.
- **Multi-head:** 6 heads, each with d_k = 384 / 6 = **64**. Each head can learn a different kind of "looking".

**Why divide by √d_k?** If q and k have d_k random entries with variance 1, their dot product has variance d_k. Dividing by √d_k = 8 brings it back to variance 1, so the softmax doesn't become too sharp (almost one-hot) and its gradients don't vanish.

**Positions (RoPE).** Before the dot product, q and k are rotated by an angle that depends on the token's position in the grid. A dot product of two rotated vectors depends only on the *difference* of their angles, so attention sees **relative** position.

**The rest of a block:**

```
h = x + LayerScale₁ · Attention(LayerNorm(x))        (skip connection)
y = h + LayerScale₂ · MLP(LayerNorm(h))
MLP: 384 → 1536 → 384, with a GELU in between
LayerNorm(x) = γ · (x − mean(x)) / √(var(x) + ε) + β
```

The **skip connection** (x + …) lets the gradient flow straight back through 12 blocks. **LayerScale** multiplies each branch by small learned numbers, so a block starts out changing the input only a little.

**Cost:** attention is O(n²·d) for n tokens: Q·Kᵀ alone is about 201² × 384 ≈ 15.5 million multiply-adds per block. That's why the picture is cut into 16-pixel patches, not single pixels.

---

## 3. From the summary token to the fingerprint (our head)

```
h  = CLS token after block 12                      (384 numbers)
z  = W₂ · ReLU( BatchNorm( W₁·h + b₁ ) ) + b₂       W₁: 384×384,  W₂: 384×128
f  = z / ‖z‖                                        (scaled to length 1)
```

- **ReLU(u) = max(0, u)**: keeps positives, zeroes negatives. Without it, two linear layers would collapse into one.
- **BatchNorm** normalises each number across the batch: (u − μ_batch) / σ_batch, then a learned scale and shift.
- **Dividing by ‖z‖** puts every fingerprint on the unit sphere in 128 dimensions. Only the *direction* matters, not the length.

**What we train (parameter counts from the model code):**

| Part | Numbers (parameters) | Trained? |
|---|---|---|
| DINOv3-small backbone | 21,586,944 | frozen, except… |
| …its last 2 blocks | 3,746,816 | **yes** (17% of the backbone) |
| Our head | 197,888 = (384·384 + 384) + 2·384 + (384·128 + 128) | **yes** |
| Trained in total | 3,944,704 of 21,784,832 | **about 18%** |

(The slide's "about 17%" counts the last 2 blocks against the backbone only.)

---

## 4. Similarity and distance

For two unit vectors f and g:

```
cosine similarity:  cos θ = f · g = Σᵢ fᵢ gᵢ                   range −1 … 1
distance:           ‖f − g‖² = ‖f‖² + ‖g‖² − 2 f·g = 2 − 2 cos θ
so                  ‖f − g‖ = √(2 − 2 cos θ)                  range 0 … 2
```

Because the lengths are 1, **higher cosine = shorter distance**. They always rank neighbours in the same order. The code computes the distance exactly this way: `sqrt(clamp(2 − 2·similarity, min=1e-12))`. The tiny minimum avoids √0, whose gradient is infinite.

**Recognition** = nearest neighbour:  answer = the label of argmax over saved fingerprints g of (f · g).

---

## 5. Triplet loss (rungs 0, 3, 4, 5 winner, 6–8)

For an **anchor** a, a **positive** p (same item) and a **negative** n (different item):

```
L(a, p, n) = max( 0,  d(a, p) − d(a, n) + m )
```

- It wants  d(a, n) ≥ d(a, p) + m: the wrong item at least a **margin m** farther away than the right one.
- If that already holds, the loss is **0** and that triplet teaches nothing.
- Our margin: 0.2 at first; tuned by Optuna in rung 5 to **m ≈ 0.247**, then kept in rungs 6 to 8.

**Worked example** (m = 0.2): d(a,p) = 0.50, d(a,n) = 0.60 → L = max(0, 0.50 − 0.60 + 0.2) = **0.10**. If d(a,n) grows to 0.75 → L = max(0, −0.05) = **0**.

**Gradient intuition:** when L > 0, ∂L/∂d(a,p) = +1 and ∂L/∂d(a,n) = −1. Gradient descent therefore *shrinks* d(a,p) and *grows* d(a,n).

**Why a margin?** Without it (m = 0), the model could reach zero loss by putting everything at the same point, where all distances are 0. The margin forces a real gap.

---

## 6. Batch-hard mining (rung 4 on)

Each batch has **P products × K photos**. Rung 4 used 32 × 4 = 128 photos; the rung 5 winner 64 × 4 = 256; rung 8 32 × 4. For every anchor a in the batch:

```
hardest positive:  p* = argmax over same-product photos p   of d(a, p)
hardest negative:  n* = argmin over other-product photos n  of d(a, n)

L_batch = (1 / #anchors) · Σₐ max( 0,  d(a, p*) − d(a, n*) + m )
```

**Why it works:** random triplets are mostly easy (a shoe vs a lamp) and give L = 0, so there's no gradient. Batch-hard picks the worst pair for every photo, so almost every anchor teaches something. This was our **biggest single gain: +0.099** Recall@1 (rung 3 → 4).

**Cost:** one 256 × 256 matrix of distances, D = √(2 − 2·F·Fᵀ), where F is the batch's fingerprints. That's cheap on a GPU.

---

## 7. Rung 5: the other four losses (standard formulas)

s(i,j) is cosine similarity and d(i,j) is distance.

| Loss | Formula (idea) | Our one full run (SOP val R@1) |
|---|---|---|
| **Triplet** (winner) | max(0, d(a,p) − d(a,n) + m) | 0.912 |
| **Multi-similarity** | (1/α)·log(1 + Σ_pos e^(−α(s−λ))) + (1/β)·log(1 + Σ_neg e^(β(s−λ))): a soft weighting where harder pairs count more | 0.911 |
| **Contrastive** | same item: pull the distance toward 0; different item: max(0, m − d), push beyond a margin | 0.895 |
| **SupCon** | −log( e^(s(a,p)/τ) / Σ_{k≠a} e^(s(a,k)/τ) ): a softmax over the batch with temperature τ | 0.860 |
| **ArcFace** | a classifier on the sphere: logit = s·cos(θ_y + m) for the true class, s·cos θ_j for the others; then cross-entropy. Our s = 64 | 0.808 |

**Doctor's question: "Is triplet really better than multi-similarity?"** No, we can't claim that. The gap is 0.0007, from **one run each**, which is far inside run-to-run noise (see §11). The honest statement: they tie; triplet won the rule, and its 3-seed mean is 0.916.

**Why ArcFace is last:** it learns one weight vector per *training* product (10,187 classes). That's a classifier, and our validation products are all new. Same reason as rung 2.

---

## 8. Rung 2: why a classifier goes down

A linear probe gives each training product a score, then uses **softmax cross-entropy**:

```
p(y | x) = e^(w_y·h) / Σ_c e^(w_c·h)          L = −log p(y_true | x)
```

It learns weights w_c for the 10,187 **training** products, with the backbone frozen. We then compared validation photos using these class scores. But every validation product is *new*, so no w_c fits it, and scores built to separate the old products describe new ones worse than the original features did: **0.705 vs 0.762**, a change of −0.057.

This is the math reason for metric learning: a loss on **distances** works for classes the model has never seen (an open set). A loss on **class names** works only for a closed set.

---

## 9. How the weights are updated

**Gradient descent:** θ ← θ − η·∇θL. Backpropagation (the chain rule, layer by layer) computes ∇θL.

**AdamW** (our optimiser; PyTorch defaults β₁ = 0.9, β₂ = 0.999):

```
m_t = β₁·m_{t−1} + (1 − β₁)·g_t              running mean of the gradient
v_t = β₂·v_{t−1} + (1 − β₂)·g_t²             running mean of the squared gradient
m̂ = m_t / (1 − β₁ᵗ),   v̂ = v_t / (1 − β₂ᵗ)   bias correction for the first steps
θ ← θ − η·( m̂ / (√v̂ + ε)  +  λ·θ )
```

- Dividing by √v̂ gives every weight its own step size.
- **λ·θ is weight decay**, applied separately from the gradient. That separation is the "W" in AdamW. It pulls weights toward 0, which limits overfitting. Ours is λ ≈ 0.039 for the rung 5 winner and 0.05 elsewhere.

**Two learning rates:** the head gets η = 10⁻³ (new, random, must learn fast). The pretrained blocks get η ≈ 7.9 × 10⁻⁵ (rung 5 winner, found by Optuna) so they don't forget what DINOv3 learned. Rung 8 divided rung 7's rates by ten: head 10⁻⁴, blocks ≈ 8.7 × 10⁻⁶.

**Learning-rate schedule** (code: `train/schedule.py`), with W = warm-up steps (1 epoch) and T = total steps:

```
warm-up  (step ≤ W):   factor = 0.1 + 0.9 · step / W            rises from 10% to 100%
then:                  factor = ½ · (1 + cos(π · (step − W) / (T − W)))   falls from 100% to 0
η_used = η · factor
```

Warm-up avoids big, random early steps while the head is still random. The cosine curve makes the last updates very small, so training settles into a good spot.

**LLRD (rung 6 option):** block i of n gets η·dⁿ⁻¹⁻ⁱ with d < 1, so earlier blocks learn more slowly.

**bf16:** a 16-bit number format with 8 exponent bits (the same range as 32-bit floats) but only 7 fraction bits (about 2–3 significant digits). It halves memory, and the range is safe for gradients.

**Early stopping:** stop when the validation score hasn't improved for **3 epochs** (patience), and keep the best epoch.

---

## 10. Rung 6: two other ways to adapt the model

**LoRA** (low-rank adaptation) on the attention's Q/K/V layer in all 12 blocks:

```
y = W·x + (α / r) · B·A·x        A: r×384,  B: 1152×r,  B starts at 0
```

W stays frozen; only A and B learn. The update B·A has **rank ≤ r** (we tried r = 4, 8, 16), so it needs r·(384 + 1152) = 1,536·r numbers per block instead of 384 × 1152 = 442,368. Because B starts at 0, the model starts exactly as pretrained.

**WiSE-FT** (blend the weights; our rung 6 winner):

```
θ_blend = (1 − a)·θ_pretrained + a·θ_fine-tuned       we tried a = 0.25, 0.5, 0.75; chose a = 0.5
```

It is a straight line between two points in weight space; our trained head is kept as it is. Fine-tuning on catalogue photos moved the weights away from what works for moved items; going halfway back recovers part of that. On the measured runs, **a = 0.5 lifted moved items from about 0.43–0.53 to about 0.59–0.61**, while the catalogue dipped by about 0.01–0.02.

---

## 11. The score: Recall@1

**Catalogue (leave-one-out):** each of the **5,896** validation photos is a question. The search space is the other 5,895 photos (1,131 products). It's a hit if the nearest one shows the same product.

```
Recall@1 = (1/N) · Σ_q  1[ label(nearest other photo to q) = label(q) ]
Recall@k = hit if the right product is among the k nearest
```

**Moved-item check (CORe50):** the saved fingerprints are **500** teaching pictures (10 for each of 50 objects, session 11). The questions are **2,965** pictures from session 9. Recall@1 = the share whose nearest teaching picture is the right object.

**Why Recall@1:** the glasses say one name, so "is the top answer right?" is exactly the user's experience. (We also save Recall@5 and MAP@R, which measure how high *all* the right photos rank.)

---

## 12. Is a difference real? Confidence intervals

**Bootstrap by product** (code: `evaluate/intervals.py`; 1,000 resamples, seed 0):

1. Draw 1,131 products **with replacement**. Each drawn product brings *all* its photos.
2. Recompute Recall@1 on that pretend dataset.
3. Repeat 1,000 times. The 95% interval runs from the 2.5th to the 97.5th percentile.

**Why draw whole products, not single photos?** Photos of the same product are correlated: if one is hard, its siblings usually are too. Treating them as independent would make the interval too narrow:

```
naive (photos independent):  1.96 · √( p(1−p)/n ) = 1.96 · √(0.762·0.238/5896) ≈ ±0.011
by product (what we report): rung 1 = 0.762, 95% interval [0.746, 0.777]       ≈ ±0.016
```

**Paired difference** (DINOv3 vs DINOv2): subtract the two models' per-question results *first*, then bootstrap the differences with the same draws. Both models face the same hard questions, so that noise cancels: **+0.059, 95% interval [0.050, 0.068]**. Zero is not inside, so DINOv3 is really better.

**Wilson interval** (for live trials, a share k/n):

```
centre = (p + z²/2n) / (1 + z²/n),   half-width = z·√( p(1−p)/n + z²/4n² ) / (1 + z²/n),   z = 1.96
```

It behaves well with small n and with p near 0 or 1, where the plain p ± 1.96·√(p(1−p)/n) can go below 0 or above 1.

**Seeds:** for rungs 4 and 5 we trained the winner with **3 seeds** and report the mean. The spread across seeds shows how much of a difference is just luck.

**Be honest:** most rungs still have **no interval** yet. Say so, and don't claim a difference is real without one.

---

## 13. Choosing settings without touching the test set

**Optuna TPE** (Tree-structured Parzen Estimator): after a few tries, it splits past tries into "good" (top scores) and "bad". It models the density of each, l(x) for good and g(x) for bad, and next tries the x with the largest **l(x) / g(x)**: settings that look like good tries and unlike bad ones.

- The learning rate is searched on a **log scale** (10⁻⁶ to 10⁻⁴), because 10⁻⁶ vs 10⁻⁵ matters as much as 10⁻⁵ vs 10⁻⁴.
- Each try trains for **3 epochs on 30% of the training products**, 20 tries per search.
- **Median pruner:** after each epoch, a try is stopped if its score is below the median of earlier tries at the same epoch. Weak tries don't waste compute.

**3-fold cross-validation by product:** the training products are split into 3 groups. Train on 2, score on the third, rotate, and average. This estimates how well the settings work on new products, with less luck than a single split.

**The rule that keeps the numbers honest:** searching, early stopping and choosing all use **validation only**. Each **test** set is opened **once**, for the final number. Otherwise the test score is biased upward: if you pick the best of many tries *on* the test set, you're partly picking luck.

**Model choice from rung 6 on:** score = ½·(R@1 catalogue + R@1 moved). For example: rung 7 = ½(0.870 + 0.761) ≈ 0.815; rung 8 = ½(0.817 + 0.959) ≈ **0.888**, the highest.

---

## 14. When to say "not sure": the cutoff

Code: `evaluate/threshold.py`. For each validation picture we know its best similarity score s and whether that best guess was right. A cutoff t names the item only when s ≥ t:

```
precision = right names said / names said
recall    = right names said / pictures whose best guess is right
F1        = 2·precision·recall / (precision + recall)
```

**Rule:** among cutoffs with **precision ≥ 0.95**, pick the one with the best F1 (ties go to the lower cutoff). This turns "a wrong label is worse than no label" into a number: at most about 1 wrong name in 20 on validation.

In the app: the item cutoff for our trained model is a cosine of **0.78** (`configs/app.yaml`). The face cutoff starts at **0.363**, and its config says that value is not yet measured with our camera.

---

## 15. "Watch it learn" (slide 18)

```
gap = mean cosine(same item) − mean cosine(different item)      within the 5 cans
pretrained: 0.108   →   our rung 6 model: 0.138
```

- **PCA** squeezes 128 (or 384) numbers to 3: it keeps the 3 directions with the most variance, the top eigenvectors of the covariance matrix.
- **Orthogonal Procrustes** turns the "after" map to line up with "before": the rotation R that minimises ‖X·R − Y‖, found by an SVD (Xᵀ·Y = U·Σ·Vᵀ → R = U·Vᵀ), plus one overall scale. There's no stretching per axis, so shape changes come from the model, not the drawing.

---

## 16. Numbers to have ready

| What | Value |
|---|---|
| Tokens / size / heads | 196 patches + 5 = 201 tokens, d = 384, 6 heads × 64 |
| Fingerprint | 128 numbers, length 1 |
| Trained share | about 18% (3.94 M of 21.78 M), last 2 blocks + head |
| Triplet margin | 0.2, tuned to 0.247 |
| Batch | P × K: 32 × 4 (rung 4, 8), 64 × 4 (rung 5 winner) |
| Learning rates (rung 5 winner) | head 10⁻³, blocks ≈ 7.9 × 10⁻⁵, weight decay ≈ 0.039 |
| Schedule | 1 epoch warm-up from 10%, then cosine to 0; patience 3 |
| Search | Optuna TPE, 20 tries, 3 epochs on 30%, median pruner; 3 folds; 3 seeds |
| Catalogue R@1 (val) | 0.469 → 0.762 → 0.705 → 0.815 → 0.914 → 0.916 → 0.892 → 0.870 → 0.817 (rungs 0–8) |
| Moved R@1 (val) | rung 1 0.818, rung 6 0.596, rung 7 0.761, rung 8 0.959 |
| Interval, rung 1 | [0.746, 0.777]; DINOv3 − DINOv2 = +0.059 [0.050, 0.068] |
| Cutoff rule | precision ≥ 0.95, best F1; app item cutoff 0.78 |

---

## 17. Math questions to practise

1. **"Why normalise the fingerprint to length 1?"** Then distance and cosine carry the same information (d² = 2 − 2cos). The loss can't cheat by making vectors longer, and the distance is bounded between 0 and 2, so one margin means the same thing everywhere.
2. **"Why √d_k in attention?"** The dot product of two d_k-dimensional random vectors has variance d_k. Dividing by √d_k keeps the softmax from becoming too sharp, which would make its gradients almost zero.
3. **"What happens with margin 0?"** All fingerprints can collapse to one point and the loss is 0. The margin forbids that.
4. **"Why is batch-hard better than random triplets?"** Most random triplets already satisfy the margin, so their loss and gradient are 0. Hardest pairs always carry a gradient.
5. **"Why does a classifier fail on new products?"** Softmax cross-entropy learns one weight vector per training class (a closed set). Our questions are about products never seen (an open set), so you need a distance that generalises.
6. **"Is your 0.0007 win of triplet over multi-similarity significant?"** No. It's one run each; the 3 seeds and the ±0.016 interval width show differences that small are noise.
7. **"Why bootstrap by product?"** Photos of one product are correlated. Resampling single photos treats them as independent and gives an interval about a third too narrow (±0.011 vs ±0.016).
8. **"How do you know you didn't overfit the validation set?"** Settings were picked on validation with 3 folds and 3 seeds, but the test set is untouched until the end; that's the unbiased check. We haven't run it yet.
9. **"What does WiSE-FT do geometrically?"** It takes the point halfway along the straight line between the pretrained and the fine-tuned weights.
10. **"Why the log scale for the learning rate?"** Its effect is multiplicative; a step from 10⁻⁶ to 10⁻⁵ matters about as much as from 10⁻⁵ to 10⁻⁴.
11. **"What is AdamW's W?"** Weight decay applied directly to the weights, separate from the gradient's adaptive scaling. In plain Adam with L2 regularisation, the decay gets divided by √v̂ and becomes uneven.
12. **"How is 0.959 so high?"** Be honest: rung 8 trained on the same 50 CORe50 objects in other sessions. No picture or session is shared, but the objects are familiar. PODS (new objects) is the real test, still closed.
