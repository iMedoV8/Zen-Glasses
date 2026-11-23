# Project Proposal — Zen Glasses

**Course:** CS366 Introduction to Artificial Intelligence
**Team:** Member 1 · Member 2 · Member 3
**Supporting documents:** full design and plans in [`README.md`](README.md)

## 1. Problem
People lose everyday items and mix up belongings that look almost the same: identical water bottles, chargers,
keys, medicine boxes. Off-the-shelf vision models can say "a bottle", but not "*your* bottle". We will train a model
that recognises a specific physical item among near-identical lookalikes, and use it to power wearable
"smart glasses" (a phone in a VR headset, styled like Apple Vision Pro) that remember where items were last seen,
learn new items on the spot, and show reminders when the wearer looks at an item or a person.

This is a **fine-grained, instance-level recognition** problem. We frame it as **deep metric learning**: learn an
embedding space where photos of the same item sit close together and lookalikes sit far apart. A new item can then
be added from a few photos, without retraining.

## 2. Datasets
| Dataset | Public / documented | Use |
|---|---|---|
| **Stanford Online Products** (Song et al., CVPR 2016): 120,053 images of 22,634 products, 12 categories; train and test classes are disjoint | Yes, standard benchmark | Main training set; test on classes never seen in training |
| **Zen Lookalikes** (collected by us): short phone videos of groups of lookalike objects, recorded in several rooms and lighting conditions | We will release it on Hugging Face with a datasheet | Second-stage training and real-world test |
| **Headset clips** (collected by us): first-person walk-throughs recorded through the headset | Released with the above | Test under head-mounted camera conditions |
| **LFW** (Huang et al., 2007) | Yes | Checking the pretrained face-recognition component |

## 3. Preprocessing plan
- **Stanford Online Products:** resize and normalise; class-balanced batches (P classes × K images); keep train/test
  classes disjoint; hold out a validation subset of training classes.
- **Our videos:** extract frames, crop the object with a pretrained open-vocabulary detector (YOLO-World), remove blurry
  frames (Laplacian variance) and near-duplicates (perceptual hashing), label each crop from its folder, and split by
  **recording session**, not by frame, to stop near-identical frames leaking between train and test.
- Analyse class balance, crop counts and image quality before training; document every problem we hit.

## 4. Model plan: a training ladder
Each rung adds one training technique, so its effect can be measured on its own:
0. ResNet-18 trained from scratch with triplet loss
1. Pretrained DINOv2-small, frozen, nearest neighbour (baseline)
2. Frozen features + logistic regression (baseline)
3. Fine-tuning the last transformer blocks with triplet loss
4. + batch-hard negative mining
5. Loss comparison: contrastive, triplet, multi-similarity, ArcFace, supervised contrastive
6. Fine-tuning style: last blocks vs full network vs LoRA, with layer-wise learning-rate decay
7. Augmentation that simulates a head-mounted camera (motion blur, low light, tilt)
8. Second-stage fine-tuning on our own lookalike data

Hyperparameters will be tuned with Optuna, using cross-validation over class folds (public data) and recording
sessions (our data).

## 5. Evaluation plan
Recall@1, Recall@5 and MAP@R for every rung on three test sets: unseen product classes, our lookalikes in an unseen
room, and headset footage, with confidence intervals. We also measure few-shot learning of new items, how often
reminders fire on the correct lookalike, and system speed. Pretrained components (detector, face model, speech) are
evaluated separately and clearly marked as not trained by us.

## 6. Application (demo)
A live demo with the headset: picking out the wearer's own bottle from four lookalikes (trained vs untrained model
side by side), "where did I leave my keys?", teaching a new item, object and people reminders, and a voice assistant.

## References
- Song, H. O., Xiang, Y., Jegelka, S., Savarese, S. Deep Metric Learning via Lifted Structured Feature Embedding. CVPR 2016.
- Oquab, M. et al. DINOv2: Learning Robust Visual Features without Supervision. 2023.
- Schroff, F., Kalenichenko, D., Philbin, J. FaceNet: A Unified Embedding for Face Recognition and Clustering. CVPR 2015.
- Hermans, A., Beyer, L., Leibe, B. In Defense of the Triplet Loss for Person Re-Identification. 2017.
- Wang, X. et al. Multi-Similarity Loss with General Pair Weighting for Deep Metric Learning. CVPR 2019.
- Deng, J. et al. ArcFace: Additive Angular Margin Loss for Deep Face Recognition. CVPR 2019.
- Khosla, P. et al. Supervised Contrastive Learning. NeurIPS 2020.
- Hu, E. J. et al. LoRA: Low-Rank Adaptation of Large Language Models. ICLR 2022.
- Cheng, T. et al. YOLO-World: Real-Time Open-Vocabulary Object Detection. CVPR 2024.
- Akiba, T. et al. Optuna: A Next-generation Hyperparameter Optimization Framework. KDD 2019.
- Huang, G. B. et al. Labeled Faces in the Wild. UMass Amherst Technical Report, 2007.
