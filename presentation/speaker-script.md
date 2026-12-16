# Zen Glasses: speaker script and notes

> **In short.** A word-for-word script for the 22-slide deck, about 26 minutes, three speakers. Each slide has: who speaks, how long, which key to press, **what to say**, and **notes** (what to stress, what to answer if asked). Every number here is one the slide shows, taken from `results/`. Read it aloud twice before the talk; you do not need to learn it by heart.

## Before you start

| Speaker | Slides | Time |
|---|---|---|
| Data worker | 1–9: title to rung 1 | about 10 min |
| Team lead | 10–18: rungs 2 to 8, the ladder, Watch it learn | about 10 min |
| Screens worker | 19–22: the demo, evaluation, honesty, close | about 6.5 min |

**Keys:** → next beat · ← back · **S** presenter window (notes + timer) · **F** fullscreen · **L** live demo (slide 19) · **B** bright room · **R** replay slide.

**Three rules for everyone**

1. **Never say a number that is not on the screen.** If asked for one that isn't, say "we have not measured that yet."
2. **All scores are validation scores.** The test sets have not been opened. Each is opened once, at the very end. Say "validation" when you read a score.
3. **Always say what is pretrained and what we trained.** DINOv3, YOLO-World and the face models are pretrained. The last 2 blocks and the head are ours.

**Words you will use**

- **Recall@1**: show the model one photo; does the closest photo in memory belong to the same item? The share of times it does.
- **Catalogue score**: Recall@1 on Stanford Online Products (SOP) validation products, never seen in training.
- **Moved-item check**: an object taught in one CORe50 session and found in another session (a different place and light).
- **Fingerprint**: the 128 numbers the model makes from a photo.

---

## Act 1 · Why and how we trained (Data worker)

### 1. Zen Glasses · Data worker · 0:50

*Press nothing yet. Let the headset build: the phone drops into the box and the lenses light up.*

**Say:**
> "A phone in a VR box becomes glasses that remember what you see, and know your things.
> This is Zen Glasses, our course project. We are [team lead's name], [data worker's name] and [screens worker's name].
> The hard part is not finding *a* bottle. Any detector can do that. The hard part is finding *your* bottle among bottles that look almost the same. That is the model we trained.
> First, what the glasses can do."

**Notes:** Open cold, no "hello, today we will…". Fill in the three names before the talk.

### 2. What it does · Data worker · 0:35

**Say:**
> "Ten things. The pink ones run on the model we trained: which one is mine, where did I leave it, teaching a new item, item reminders and video search.
> The white ones use ready-made models, simple rules, or the cloud when you ask. We will show them in the demo, so I'll keep this quick."

**Notes:** Point at the pink ones. Do not explain each feature; the demo does that.

### 3. The data · Data worker · 0:35

**Say:**
> "We use four kinds of data. Stanford Online Products teaches the model 'same product or a lookalike'. CORe50 has the same objects filmed in many places, so we can test an item after it moved. PODS is kept for the final test. And room photos are used as backgrounds in training.
> One rule matters more than any other: no picture is in two splits, and a test checks it."

**Notes:** Keep it short; the next slide has the details.

### 4. Data and splits · Data worker · 1:30

**Say:**
> "Here are the splits. Four datasets, one rule: nothing is shared between training and testing.
> SOP is split **by product**. About 10,000 products to train, 1,131 to check settings, and 11,316 for the test. No product is in two splits, so every validation product is one the model has never seen.
> CORe50 has the same 50 objects filmed in 11 sessions. So we split it **by session**: seven sessions to train, session 9 to check settings, and sessions 3, 7 and 10 for the test, never opened.
> PODS is only for the final test, and a test stops any config from reading it.
> For the room photos, we dropped every photo with a person or a face, then 20 more by hand.
> And we never choose anything by looking at test data. Choices use validation only."

**Notes:**
- If asked *"How do you know nothing leaks?"*: "Automatic tests read every split file and fail if any picture or product is on both sides."
- If asked *"Why are the same CORe50 objects in train and test?"*: "On purpose. The question is 'can you find the same object somewhere else', so the object repeats but no session or picture does."

### 5. Model architecture · Data worker · 2:00

*Press → for each of the five parts.*

**Say:**
> "Left to right.
> **One:** the photo is cut into small squares, like tiles.
> **Two:** each square becomes a list of 384 numbers, called a token. There is also one summary token.
> **Three:** 12 transformer blocks. In each block, every token looks at all the others, which is called attention, then a small network works on each token. The grey blocks come from Meta's DINOv3 and stay frozen. The last two, in pink, we retrain from rung 3 on.
> **Four:** our own head reads the summary token and turns 384 numbers into 128. That's the fingerprint.
> **Five:** the fingerprints sit on a sphere. Photos of the same item land close together, and to recognise something we just find the nearest one.
> In total we train about 17% of the numbers in the model."

**Notes (only if asked):**
- The 4 helper tokens are DINOv3's *register tokens*. Positions use rotary embeddings (RoPE). 6 attention heads.
- Each block also has LayerNorm, LayerScale and a skip connection.
- The head is Linear → BatchNorm → ReLU → Linear, then scaled to length 1. Distance is the straight line between two points on the sphere.
- *Why not a classifier?* "A classifier only knows the products it trained on. Fingerprints work for items it has never seen. That is what 'teach a new item' needs."

### 6. Training recipe · Data worker · 1:50

**Say:**
> "This is the recipe behind rungs 3 to 8.
> The loss is **triplet loss**: two photos of the same product are pulled together, and every other product is pushed at least a margin away.
> From rung 4 on we add **batch-hard mining**: each photo learns from its hardest lookalike in the batch.
> The optimiser is AdamW with **two learning rates**: the new head learns fast, the pretrained blocks learn slowly, so we don't erase what Meta taught them. The rate warms up for one epoch, then eases down to zero along a cosine curve.
> Each batch has several photos of each product, so every photo has a partner. Training stops when validation has not improved for 3 epochs, and we keep the best epoch.
> The strip at the bottom is how we choose settings **without cheating**. Optuna tries settings on 30% of the products for 3 epochs and stops weak tries early. The best one is checked on 3 folds, split by product, and repeated with 3 seeds, and we report the mean. The test set is opened once, for the final number.
> From rung 6 on we choose on the average of two scores: the catalogue and the moved-item check."

**Notes (only if asked):**
- Weight decay keeps the weights small. bf16 halves the size of the numbers on the GPU.
- Warm-up starts at 10% of the rate. Optuna's sampler is TPE; the pruner is the median rule.
- These are the rung 5 winner's settings; rung 4 used 32 products per batch.
- Folds are run only for winners. **Rung 7's folds job failed, so rung 7 has no folds yet. Say so plainly.**

### 7. The training ladder · the plan · Data worker · 0:25

**Say:**
> "The plan: nine rungs. Each rung changes one thing and is compared with the rung before, on the same products. Rungs 0 to 5 learn to tell catalogue products apart. Rungs 6 to 8 also learn to find an item after it moved. Let's climb."

### 8. Rung 0 · Start from nothing · Data worker · 1:10

**Say:**
> "Rung 0 is the baseline. A ResNet-18 that starts from random numbers and learns only from SOP, with triplet loss on random triplets.
> You can see it climbing, epoch by epoch, and it reaches **0.469**. But it never reaches rung 1, which, as you'll see next, trains nothing at all.
> Lesson one: start from a pretrained model."

**Notes:** If asked: one run, seed 0, default settings, no search, constant learning rate, trained on the Legion laptop. No confidence interval yet.

### 9. Rung 1 · Pretrained, as it is · Data worker · 1:10

**Say:**
> "Rung 1: DINOv3-small used exactly as it comes, nothing trained. Each photo becomes 384 numbers and the closest photo wins.
> It scores **0.762** on the catalogue: **0.293 better than rung 0**, without training anything.
> We also compared DINOv3 with the older DINOv2: DINOv3 is better by **0.059**, and the 95% interval on screen does not touch zero.
> The blue bar is the moved-item check: **0.818**. Remember that number; it comes back on rung 6.
> Now [team lead's name] will show how we trained on top of it."

**Notes:** Hand over cleanly. The 95% interval for DINOv3 vs DINOv2 is 0.051 to 0.068.

---

## Act 1, continued (Team lead)

### 10. Rung 2 · A simple classifier · Team lead · 1:10

**Say:**
> "Rung 2: keep the model frozen and train one layer on top to *name* the training products.
> It goes **down**, to **0.705**, which is 0.057 below rung 1. Why? Because every validation product is new. Learning names of the training products does not help with products you have never seen.
> We show this on purpose. We report every rung, including the steps back."

### 11. Rung 3 · Fine-tune the last 2 blocks · Team lead · 1:10

**Say:**
> "Rung 3: now we actually train. The top 2 of the 12 blocks, plus a new head, with triplet loss: a photo, another photo of the same product, and a different product.
> Two learning rates: fast for the new head, slow for the pretrained blocks.
> Notice the curve starts *below* rung 1, because the new head starts random. Then it climbs to **0.815**."

**Notes:** If asked: one run, seed 0, default settings.

### 12. Rung 4 · The hardest lookalikes · Team lead · 1:10

**Say:**
> "Rung 4 is the biggest jump on the ladder. Same triplet loss, but random triplets are mostly easy: the model already knows a shoe is not a lamp.
> So we use **batch-hard mining**. In every batch, each photo is paired with the *least* alike photo of its own product and the *most* alike photo of another product.
> The learning rate and weight decay were found by an Optuna search, shown on the left.
> The score is **0.914**, the mean of 3 seeds."

**Notes:** If asked: trained on AWS. The main rung 4 result is the AWS run; that was decided before its scores were opened.

### 13. Rung 5 · Five losses · Team lead · 1:10

**Say:**
> "Rung 5 asks: is triplet loss the right loss? We tried five: contrastive, triplet, multi-similarity, SupCon and ArcFace. Each had its own Optuna search and one full training run.
> Triplet and multi-similarity almost tie; ArcFace comes last.
> Triplet won with its margin tuned, and the rung score is its mean over 3 seeds: **0.916**.
> All of these are validation scores. No test set was opened."

**Notes (if asked for each loss):** single full runs, seed 0: triplet 0.912, multi-similarity 0.911, contrastive 0.895, SupCon 0.860, ArcFace 0.808. The rung's 0.916 is the 3-seed mean of the winner.

### 14. Rung 6 · Style, then blend · Team lead · 1:10

**Say:**
> "Rung 6 is where we found a problem. We tried different ways to fine-tune; each dot is one run.
> The runs that were best on catalogue photos were among the worst on moved items. Look at the blue bar: rung 1, with nothing trained, scored 0.818 on moved items. Fine-tuning on catalogue photos had made moved items *worse*.
> So we took the winner, the last 2 blocks, and blended it 50/50 with the original weights. This is called WiSE-FT. The pink path shows moved items going up while the catalogue goes down a little: catalogue **0.892**, moved items **0.596**.
> From here on, we choose on the average of both scores."

**Notes (if asked):**
- LLRD means each earlier block learns more slowly. LoRA trains small add-on layers instead of the blocks.
- Be honest if pressed: rung 6's moved-item score is still below rung 1's. That is exactly why rungs 7 and 8 exist.

### 15. Rung 7 · Photos like the glasses · Team lead · 1:10

**Say:**
> "Rung 7: the same model parts, but trained on photos changed to look like they came from the head camera: blur, low light, tilt, crops, JPEG noise, a room photo behind the product, and lamp colours. These four are real training pictures.
> Moved items go up a lot, to **0.761**. The catalogue dips a little, to **0.870**, and that is on purpose."

**Notes:**
- On the public online copy the four pictures are drawn stand-ins (SOP pictures are never shared publicly).
- If asked: 8 epochs, not 20, to fit the budget; trained on the team lead's laptop; **no folds yet** (the folds job failed).

### 16. Rung 8 · Second stage on real objects · Team lead · 1:10

**Say:**
> "Rung 8 is a second stage. We start from rung 7 and train on CORe50 objects filmed in 7 sessions, with much lower learning rates, found by a 20-try search. A matching pair is the same object in two different sessions.
> Session 9 chooses the settings; the test sessions are never used.
> Moved items reach the top of the ladder: **0.959**. The catalogue dips again, to **0.817**, but the average of the two still rises. This is the model the app uses."

### 17. The training ladder: what nine rungs taught us · Team lead · about 2:00 (short version 0:45)

*The bars grow from rung 0 at the bottom up to rung 8. Let them play while you speak, and point at each group as you reach it. Press → only when you are done.*

**On screen:** pink bars are the catalogue score (SOP), blue bars are the moved-item check (CORe50). The badges on the right are the change from the previous measured rung. Best catalogue: rung 5, 0.916. Best moved items: rung 8, 0.959.

**Say:**
> "Nine rungs, and each one taught us something. Here is what we learned, and what we would do differently.
>
> *[rungs 0 and 1]* **Lesson one: start from a good pretrained model.** From scratch we reached 0.469. The pretrained model, with no training at all, gave 0.293 more. The biggest single gain on the whole ladder came from choosing the starting point, not from training.
>
> *[rung 2]* **Lesson two: train for the question you will be asked.** The classifier went down, because it learned the *names* of training products, and every test product is new. We could have seen that coming: our task is to recognise items the model has never seen, so we needed fingerprints, not names. Next time we would check that before training.
>
> *[rungs 3 to 5]* **Lesson three: what the model practises on matters more than which loss you use.** Fine-tuning gave 0.110. Hard lookalikes gave 0.099. But five different losses gave only 0.002. Once the training examples were hard enough, the loss hardly mattered. Next time we would spend that time and compute on the next lesson instead.
>
> *[blue bars, rungs 6 to 8]* **Lesson four, the big one: measure what you really care about, from the start.** For rungs 2 to 5 we only scored the catalogue. When we finally checked moved items at rung 6, they had dropped to 0.596, below the pretrained 0.818. We had been making the model better at catalogue photos and worse at real rooms without seeing it. And because we never scored moved items on rungs 2 to 5, we can't even say which rung caused it. Next time, every rung gets both scores, and we choose on both from day one.
>
> **Lesson five: train on data that looks like the real use.** Photos made to look like the glasses camera lifted moved items to 0.761. Real objects filmed in many places lifted them to 0.959. The price was a small catalogue dip, and we took it on purpose.
>
> So, in one line: choose a strong start, train for the real question, and measure the real use on every step, not only at the end. And all of these are validation scores; the test sets are still closed."

**Short version (if you are behind on time):**
> "What nine rungs taught us. One: the pretrained start gave the biggest gain. Two: a classifier fails on new items, so train fingerprints. Three: hard lookalikes mattered far more than the choice of loss. Four, the big one: we only scored moved items again at rung 6, and found they had got worse. Next time, every rung gets both scores. Five: training on photos like the real use brought moved items to 0.959. All validation scores."

**Notes:**
- The "what we'd do differently" parts are plans, not results. Say "next time we would", never "this would have given…": we have no number for it.
- If asked *"Is 0.959 too good?"*: be honest. Rung 8 trains on the same 50 CORe50 objects in other sessions, so the moved-item check after rung 8 is on objects it has seen, in new places and light. No picture or session is shared. The real check on new objects is PODS, which is kept closed for the final test.
- If asked *"Why rung 8 and not rung 5?"*: "We chose on the average of the two scores, and rung 8's average is the highest. Moved items are what the glasses actually face."
- If asked *"What else would you change?"*: rung 7 trained 8 epochs, not 20, to fit the budget, and its folds job failed. Next time we'd plan compute for the last rungs first. Most rungs also still lack a 95% interval; we'd compute those as we go.
- Lesson four is a real finding, not a failure to hide. It's why rungs 6 to 8 exist.

### 18. Watch it learn · Team lead · about 1:00

*The slide opens on "Before · pretrained". Let the dots settle for a second, then press → once to move to "After · trained by us". The map slowly turns on its own; no need to touch it.*

**On screen:** 285 dots, one per photo: 57 photos each of 5 drink cans from CORe50. Pink is "your" can; white are the four lookalike cans. The photos come from CORe50 session 9, the check session, so none of these models trained on them. "Before" is the pretrained DINOv3-small; "after" is our rung 6 model (the 50/50 blend).

**Say:**
> "The ladder showed you scores. This slide shows what training actually does inside the model.
>
> Each dot is one photo. Pink is your can. The white dots are four other cans that look almost the same. These are real CORe50 photos the model never trained on.
>
> This is **before**: the pretrained model. Look at the pink dots: they're spread out and mixed in with the lookalikes. The model sees 'a can', not *your* can.
>
> *[Press →]* And this is **after**, our trained model. Watch the pink photos pull together and move away from the others. That's exactly what triplet loss asks for: photos of the same item close, lookalikes pushed away.
>
> This is why teaching a new item needs no retraining. A new item is just one more cluster of fingerprints.
>
> It's a modest change, not magic, and the scores you just saw are the real measure.
> Now [screens worker's name] will show it working on the glasses."

**Notes:**
- **No score is on this slide on purpose.** If asked for a number: the gap between same-item and different-item similarity grew from **0.108 to 0.138**. It is an average similarity gap within these five cans, not an accuracy, so it looks small. Don't oversell it.
- **Watch for this question:** *"On slide 17 you said rung 6 made moved items worse. Here it looks better. Which is it?"* Answer honestly: "Two different measures. This slide is one group of five cans, and an average gap. The ladder is Recall@1 over all 50 objects, taught in one session and found in another. Rung 6 got this group a little tighter, but on the full moved-item check it scored 0.596, below the pretrained 0.818. The ladder is the number to trust. That's also why we kept going to rungs 7 and 8."
- *"Why rung 6 and not rung 8?"* Rung 8 trained on these same 50 CORe50 objects, in other sessions. Showing it here wouldn't be a fair picture of an item the model has never trained on. Rung 6 never saw CORe50 at all.
- *"Why cans, if the last slide shows bottles?"* CORe50 has no bottles. Five lookalike cans are its closest lookalike group.
- *"How do you draw 384 or 128 numbers in 3-D?"* Each model's fingerprints are squeezed into 3-D. Each map is then only turned to line up with the pretrained one, never stretched, so shapes change only because the model changed. The pretrained fingerprint is 384 numbers; ours is 128.
- The small note on the slide says "The scores come next, on the training ladder", but the ladder now comes *before* this slide. Ignore it, and don't read it out.

---

## Act 2 · The demo (Screens worker)

### 19. A day with the glasses · Screens worker · about 3:40

*A replay, labelled "a scripted example, not live". Four moments; press → for each. The list on the left lights up the moment you're on. Press **L** only if the brain and headset are running; if live fails, press **L** again or click **Back to deck**.*

**On screen:** a headset view, a timeline of four moments on the left (Meet the TA · Teach a new item · Where are my keys? · Forget), and a small readout at the bottom (faces, known, heard, memory) that changes as the day goes on.

**Say (opening):**
> "The ladder showed what we trained. Now let's see it at work. This is one day with the glasses, in four moments. It's a replay of the app, not live."

> **1 · Meet the TA** *(readout: 2 faces, none known)*
> "Two people in view, and the glasses know neither of them. Both are 'unknown', and nothing is stored about them.
> The wearer says '**This is the TA**.' Only now is that one face learned. The other person stays 'unknown'.
> Then: 'Remind me to ask the TA about the report.' The reminder is saved on the laptop, and the next time the TA is seen, it pops up.
> The face models here are ready-made, not trained by us."

> **2 · Teach a new item** *[press →]*
> "Next: '**This is my water bottle.**' The glasses take about 10 pictures, and that's it. **No retraining.**
> This is the payoff of our training. The model learned to make fingerprints, so a new item is just one more saved fingerprint. From now on, it tells *your* bottle from bottles that look just like it. A classifier couldn't do this without training again. That's why we chose metric learning."

> **3 · Where are my keys?** *[press →]*
> "In the afternoon: '**Where are my keys?**' The answer comes from the sightings log on the laptop: last seen at 14:28, in the front door lock, with the snapshot.
> Listen to the wording: '**last seen**', never 'they are there now'. The keys may have moved since then. Saying 'it's there' when it isn't would be worse than saying nothing."

> **4 · Forget** *[press →]*
> "And at the end: '**Forget the TA.**' Deleting is serious, so it asks first: say 'yes' to delete everything about the TA.
> *[Press → after the question.]* The list on the right shows what's removed from the laptop: face fingerprints, sightings, snapshots, reminders, and the name itself.
> The TA is now '**unknown**' again, just like any stranger. And this isn't only a promise: an automated test checks that nothing about them is left."

**Notes:**
- This is the longest slide. Give each moment room, and don't rush moment 4; it's the privacy proof.
- **About the photo:** the two people are a stock photo from Unsplash (free licence), not anyone we know. The seated man plays "the TA". The photo is kept out of git because the repository never holds a face. If the file is missing, the slide shows drawn avatars instead.
- If asked *"Does it say yes to learning a face?"*: no. Naming someone is the consent; no "yes" is asked (Decision 18). Strangers are never learned.
- If asked *"What can't forget remove?"*: pictures where the app did *not* recognise the TA may still show them, and snapshots are deleted after 7 days anyway. The app says this before deleting.
- If asked about speed (not on screen, from `results/speed.csv`): the live view ran at about 12 pictures per second on the laptop (target 4), and a reminder appeared in about 1.1 seconds (target 1.5).

---

## Act 3 · Evaluation and honesty (Screens worker)

### 20. Evaluation · Screens worker · about 1:10

**On screen:** two rows, each with a white bar (pretrained, rung 1) and a pink bar (trained by us, rung 8), and the gap "from training". The label says these are **validation** scores; the test sets are not opened yet.

**Say:**
> "Now the honest scoreboard: the model we trained against the pretrained model we started from, on exactly the same questions.
> First, read the label: these are **validation** scores. Each test set is opened only once, after the last rung is chosen, so no choice we made could peek at it.
> **Top row, the catalogue:** products the model has never seen. Pretrained scores **0.762**; our rung 8 model scores **0.817**. Training adds **0.054**.
> **Bottom row, moved items:** an object taught in one place and found in another. Pretrained **0.818**; ours **0.959**. Training adds **0.141**.
> Two more sets, PODS and clips from the glasses, aren't on the chart, because we don't have a number for them yet. We only show what we measured."

**Notes:**
- Never call these "final" or "test" results.
- If asked *"Why not show test scores?"*: "Each test set is used once, at the very end, so it stays a fair final check. Opening it early would let it shape our choices."
- If asked *"Is 0.959 too good?"*: be honest. Rung 8 trained on the same 50 CORe50 objects, in other sessions. So this check is on objects the model has seen, in new places and light; no picture or session is shared. PODS, with objects it has never seen, is the real test, and it's still closed.
- If asked *"Why is rung 5 not here? It scored higher on the catalogue."*: "This slide shows the model the app uses, rung 8. It was chosen on the average of both scores."

### 21. What we trained, and where it fails · Screens worker · about 0:55

**On screen:** four columns: Trained by us · Pretrained, not ours · Cloud, only on request · Where it fails. Tag: "A wrong label is worse than no label".

**Say:**
> "We want to be plain about what's ours and what isn't.
> **Trained by us:** the fingerprint model. That's DINOv3-small, fine-tuned on Stanford Online Products, then on CORe50 objects in rung 8. Every rung's settings were searched on validation data only. And rung 0, trained from scratch, just to show what pretraining is worth.
> **Pretrained, not ours:** DINOv3-small, our starting point. YOLO-World, which finds the objects. And YuNet and SFace, which find and match faces.
> **Cloud, only when you ask:** speech to text for commands, a language model that picks the command, with simple rules as the backup, and a vision model that answers 'ask about what I see'.
> **Where it fails:** rung 2 scored below rung 1, because a classifier only knows its training products. Moved items are the hard case; that's why rungs 7 and 8 exist. When it isn't sure, it says '**not sure**' instead of guessing, because a wrong label is worse than no label. And 'last seen' is never 'it is there now'."

**Notes:**
- If asked *"How does it decide it's not sure?"*: there is a threshold on how close the nearest fingerprint is; below it, the answer is "not sure".
- If asked *"Does voice work offline?"*: yes. The laptop can turn speech into text offline, and typing always works.
- The privacy slide ("What leaves the laptop") is archived, so if asked *"What goes to the cloud?"*, answer from here: the live camera stream, face fingerprints and the memory database never leave the laptop. Only four things may go, and only when you speak or ask: the command audio, the command text, one picture per "ask" (at most 1024 pixels, metadata removed), and for a memory question only the matching sightings. One switch turns the cloud off, and everything we trained still works. The cloud is Groq first with Gemini as the backup (for "ask", Gemini is tried first), and speech is turned into text on the laptop.
- If asked *"Can a command make it do something dangerous?"*: no. Text from speech or a model can only pick one of a fixed set of commands, with checked details. Deleting asks for a yes. The vision model gets no tools.

### 22. It knows your things · Screens worker · about 0:40

*The bottle shelf appears, a pink outline locks onto one bottle with "yours", and the title fades in.*

**Say:**
> "We started with one question: in a shelf of bottles that look almost the same, which one is yours?
> A pretrained model knows they're all bottles. The model we trained knows which one is **yours**.
> Ask it anything. It remembers what you saw, and it knows your things.
> Thank you. We're happy to take your questions."

**Notes:** Pause after "yours" while the outline locks on. Then hand the questions to whoever the question is about: training to the team lead, data to the data worker, the app and privacy to the screens worker.

---

## Likely questions

| Question | Answer | Who |
|---|---|---|
| What are your test scores? | "We haven't opened the test sets yet. Each is opened once, at the end, so the final number is fair. Everything today is validation." | Team lead |
| Why metric learning and not a classifier? | "A classifier only knows its training products. Fingerprints work for new items, so teaching takes 10 pictures and no retraining. Rung 2 shows the classifier dropping on new products." | Team lead |
| Why only the last 2 blocks? | "Rung 6 tried more: full fine-tuning, LLRD and LoRA. Training more of the model helped the catalogue a bit but hurt moved items." | Team lead |
| How did you avoid overfitting to validation? | "Optuna on 30% of products, then 3 folds split by product and 3 seeds; the test set stays closed." | Data worker |
| Why does the catalogue score drop after rung 5? | "On purpose. From rung 6 we choose on the average with the moved-item check, which is what the glasses actually face." | Team lead |
| Where did training run? | "Laptop GPU and Amazon SageMaker for the bigger runs." | Team lead |
| What about strangers' faces? | "Only faces the wearer names are learned. Everyone else stays 'unknown', with nothing stored about them." | Screens worker |
| What's still missing? | "The one-time test scores, folds for rung 7, and some 95% intervals." | Team lead |

If you don't know: "We haven't measured that. Good question for the report."
