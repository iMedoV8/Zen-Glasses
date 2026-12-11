window.ZEN_NUMBERS = {
  "details": {
    "curves": {
      "0": {
        "points": [
          [
            0,
            0.2096
          ],
          [
            1,
            0.2944
          ],
          [
            2,
            0.3309
          ],
          [
            3,
            0.3474
          ],
          [
            4,
            0.3574
          ],
          [
            5,
            0.3641
          ],
          [
            6,
            0.3957
          ],
          [
            7,
            0.397
          ],
          [
            8,
            0.4147
          ],
          [
            9,
            0.4128
          ],
          [
            10,
            0.4294
          ],
          [
            11,
            0.4322
          ],
          [
            12,
            0.4483
          ],
          [
            13,
            0.4513
          ],
          [
            14,
            0.4646
          ],
          [
            15,
            0.469
          ],
          [
            16,
            0.4449
          ],
          [
            17,
            0.4486
          ],
          [
            18,
            0.4518
          ]
        ],
        "source": "results/rung0_log.csv"
      },
      "3": {
        "points": [
          [
            0,
            0.6932
          ],
          [
            1,
            0.7156
          ],
          [
            2,
            0.723
          ],
          [
            3,
            0.7285
          ],
          [
            4,
            0.7488
          ],
          [
            5,
            0.7449
          ],
          [
            6,
            0.7602
          ],
          [
            7,
            0.7658
          ],
          [
            8,
            0.7671
          ],
          [
            9,
            0.7804
          ],
          [
            10,
            0.779
          ],
          [
            11,
            0.7815
          ],
          [
            12,
            0.7863
          ],
          [
            13,
            0.7948
          ],
          [
            14,
            0.8016
          ],
          [
            15,
            0.8036
          ],
          [
            16,
            0.8092
          ],
          [
            17,
            0.81
          ],
          [
            18,
            0.8122
          ],
          [
            19,
            0.8122
          ],
          [
            20,
            0.8151
          ]
        ],
        "source": "results/rung3_log.csv"
      }
    },
    "rung5": [
      {
        "best_epoch": 11,
        "kind": "loss",
        "moved_recall_at_1": null,
        "note": "one full run (seed 0) with the loss's tuned settings; SOP validation; best epoch chosen on SOP validation; the winner's 3-seed mean is in ladder_validation.csv",
        "row": 2,
        "run": "rung5_contrastive_tuned",
        "seed": 0,
        "source": "results/rung5_losses.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.8947,
        "version": "contrastive"
      },
      {
        "best_epoch": 8,
        "kind": "loss",
        "moved_recall_at_1": null,
        "note": "one full run (seed 0) with the loss's tuned settings; SOP validation; best epoch chosen on SOP validation; the winner's 3-seed mean is in ladder_validation.csv",
        "row": 3,
        "run": "rung5_triplet_tuned",
        "seed": 0,
        "source": "results/rung5_losses.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.9118,
        "version": "triplet"
      },
      {
        "best_epoch": 20,
        "kind": "loss",
        "moved_recall_at_1": null,
        "note": "one full run (seed 0) with the loss's tuned settings; SOP validation; best epoch chosen on SOP validation; the winner's 3-seed mean is in ladder_validation.csv",
        "row": 4,
        "run": "rung5_multi_similarity_tuned",
        "seed": 0,
        "source": "results/rung5_losses.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.9111,
        "version": "multi-similarity"
      },
      {
        "best_epoch": 19,
        "kind": "loss",
        "moved_recall_at_1": null,
        "note": "one full run (seed 0) with the loss's tuned settings; SOP validation; best epoch chosen on SOP validation; the winner's 3-seed mean is in ladder_validation.csv",
        "row": 5,
        "run": "rung5_arcface_tuned",
        "seed": 0,
        "source": "results/rung5_losses.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.8078,
        "version": "ArcFace"
      },
      {
        "best_epoch": 5,
        "kind": "loss",
        "moved_recall_at_1": null,
        "note": "one full run (seed 0) with the loss's tuned settings; SOP validation; best epoch chosen on SOP validation; the winner's 3-seed mean is in ladder_validation.csv",
        "row": 6,
        "run": "rung5_supcon_tuned",
        "seed": 0,
        "source": "results/rung5_losses.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.8597,
        "version": "SupCon"
      }
    ],
    "rung6": [
      {
        "best_epoch": 18,
        "kind": "style",
        "moved_recall_at_1": 0.454637,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 2,
        "run": "rung6_full_llrd_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; all blocks + head trained by us",
        "val_recall_at_1": 0.928765,
        "version": "full + LLRD"
      },
      {
        "best_epoch": 16,
        "kind": "style",
        "moved_recall_at_1": 0.493761,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 3,
        "run": "rung6_full_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; all blocks + head trained by us",
        "val_recall_at_1": 0.92249,
        "version": "full"
      },
      {
        "best_epoch": 17,
        "kind": "style",
        "moved_recall_at_1": 0.498482,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 4,
        "run": "rung6_last2_llrd_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.916384,
        "version": "last 2 + LLRD"
      },
      {
        "best_epoch": 20,
        "kind": "style",
        "moved_recall_at_1": 0.526138,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 5,
        "run": "rung6_last2_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.913331,
        "version": "last 2 blocks"
      },
      {
        "best_epoch": 20,
        "kind": "style",
        "moved_recall_at_1": 0.428668,
        "note": "one full run (seed 1); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 6,
        "run": "rung6_last2_tuned-seed1",
        "seed": 1,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.908243,
        "version": "last 2 blocks"
      },
      {
        "best_epoch": null,
        "kind": "blend",
        "moved_recall_at_1": 0.589545,
        "note": "seed 1 model's backbone mixed 0.50 trained / 0.50 original DINOv3 weights; no extra training; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 7,
        "run": "rung6_last2_tuned-seed1_wise050",
        "seed": 1,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us, blended with pretrained",
        "val_recall_at_1": 0.894505,
        "version": "last 2 blocks, blend a = 0.5"
      },
      {
        "best_epoch": 12,
        "kind": "style",
        "moved_recall_at_1": 0.456998,
        "note": "one full run (seed 2); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 8,
        "run": "rung6_last2_tuned-seed2",
        "seed": 2,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
        "val_recall_at_1": 0.90536,
        "version": "last 2 blocks"
      },
      {
        "best_epoch": null,
        "kind": "blend",
        "moved_recall_at_1": 0.586847,
        "note": "seed 2 model's backbone mixed 0.50 trained / 0.50 original DINOv3 weights; no extra training; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 9,
        "run": "rung6_last2_tuned-seed2_wise050",
        "seed": 2,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us, blended with pretrained",
        "val_recall_at_1": 0.888908,
        "version": "last 2 blocks, blend a = 0.5"
      },
      {
        "best_epoch": null,
        "kind": "blend",
        "moved_recall_at_1": 0.634739,
        "note": "seed 0 model's backbone mixed 0.25 trained / 0.75 original DINOv3 weights; no extra training; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 10,
        "run": "rung6_last2_tuned_wise025",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us, blended with pretrained",
        "val_recall_at_1": 0.852442,
        "version": "last 2 blocks, blend a = 0.25"
      },
      {
        "best_epoch": null,
        "kind": "blend",
        "moved_recall_at_1": 0.610793,
        "note": "seed 0 model's backbone mixed 0.50 trained / 0.50 original DINOv3 weights; no extra training; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 11,
        "run": "rung6_last2_tuned_wise050",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us, blended with pretrained",
        "val_recall_at_1": 0.893826,
        "version": "last 2 blocks, blend a = 0.5"
      },
      {
        "best_epoch": null,
        "kind": "blend",
        "moved_recall_at_1": 0.579089,
        "note": "seed 0 model's backbone mixed 0.75 trained / 0.25 original DINOv3 weights; no extra training; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 12,
        "run": "rung6_last2_tuned_wise075",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; last 2 blocks + head trained by us, blended with pretrained",
        "val_recall_at_1": 0.90943,
        "version": "last 2 blocks, blend a = 0.75"
      },
      {
        "best_epoch": 19,
        "kind": "style",
        "moved_recall_at_1": 0.433727,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 13,
        "run": "rung6_lora_r16_llrd_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; LoRA add-ons + head trained by us",
        "val_recall_at_1": 0.916214,
        "version": "LoRA r16 + LLRD"
      },
      {
        "best_epoch": 16,
        "kind": "style",
        "moved_recall_at_1": 0.445194,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 14,
        "run": "rung6_lora_r16_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; LoRA add-ons + head trained by us",
        "val_recall_at_1": 0.924186,
        "version": "LoRA r16"
      },
      {
        "best_epoch": 20,
        "kind": "style",
        "moved_recall_at_1": 0.33086,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 15,
        "run": "rung6_lora_r4_llrd_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; LoRA add-ons + head trained by us",
        "val_recall_at_1": 0.908582,
        "version": "LoRA r4 + LLRD"
      },
      {
        "best_epoch": 18,
        "kind": "style",
        "moved_recall_at_1": 0.470152,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 16,
        "run": "rung6_lora_r4_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; LoRA add-ons + head trained by us",
        "val_recall_at_1": 0.926221,
        "version": "LoRA r4"
      },
      {
        "best_epoch": 16,
        "kind": "style",
        "moved_recall_at_1": 0.369983,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 17,
        "run": "rung6_lora_r8_llrd_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; LoRA add-ons + head trained by us",
        "val_recall_at_1": 0.908582,
        "version": "LoRA r8 + LLRD"
      },
      {
        "best_epoch": 20,
        "kind": "style",
        "moved_recall_at_1": 0.461383,
        "note": "one full run (seed 0); best epoch chosen on SOP validation; SOP validation score recomputed on the laptop; moved = CORe50 moved-item check (validation sessions, no test session)",
        "row": 18,
        "run": "rung6_lora_r8_tuned",
        "seed": 0,
        "source": "results/rung6_styles.csv",
        "trained_by": "pretrained backbone; LoRA add-ons + head trained by us",
        "val_recall_at_1": 0.926221,
        "version": "LoRA r8"
      }
    ]
  },
  "rungs": {
    "0": {
      "differences": {},
      "measured": true,
      "scores": {
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "default settings (no search); one run with seed 0; best epoch chosen on this validation split; no confidence interval yet; RTX 3060 Laptop (Legion); full precision; per-epoch log in results/rung0_log.csv",
            "queries": 5896,
            "row": 6,
            "run": "runs/rung0",
            "source": "results/ladder_validation.csv",
            "value": 0.469
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "default settings (no search); one run with seed 0; best epoch chosen on this validation split; no confidence interval yet; RTX 3060 Laptop (Legion); full precision; per-epoch log in results/rung0_log.csv",
            "queries": 5896,
            "row": 6,
            "run": "runs/rung0",
            "source": "results/ladder_validation.csv",
            "value": 0.6155
          }
        }
      },
      "trained_by": "trained by us from random weights (no pretraining)"
    },
    "1": {
      "differences": {
        "sop_v1/val": {
          "recall_at_1_difference": {
            "ci_high": 0.067561,
            "ci_low": 0.050414,
            "queries": 5896,
            "row": 5,
            "run": "rung1 vs rung1-dinov2",
            "source": "results/ladder_summary.csv",
            "value": 0.059023
          }
        }
      },
      "measured": true,
      "scores": {
        "core50_v1/moved": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "500 teaching pictures; no test session used; no confidence interval yet",
            "queries": 2965,
            "row": 3,
            "run": "runs/rung1_core50",
            "source": "results/ladder_validation.csv",
            "value": 0.8175
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "500 teaching pictures; no test session used; no confidence interval yet",
            "queries": 2965,
            "row": 3,
            "run": "runs/rung1_core50",
            "source": "results/ladder_validation.csv",
            "value": 0.9774
          }
        },
        "sop_v1/val": {
          "map_at_r": {
            "ci_high": 0.489496,
            "ci_low": 0.454392,
            "queries": 5896,
            "row": 2,
            "run": "rung1",
            "source": "results/ladder_summary.csv",
            "value": 0.471742
          },
          "recall_at_1": {
            "ci_high": 0.77738,
            "ci_low": 0.74582,
            "queries": 5896,
            "row": 3,
            "run": "rung1",
            "source": "results/ladder_summary.csv",
            "value": 0.762042
          },
          "recall_at_5": {
            "ci_high": 0.87093,
            "ci_low": 0.847517,
            "queries": 5896,
            "row": 4,
            "run": "rung1",
            "source": "results/ladder_summary.csv",
            "value": 0.859735
          }
        }
      },
      "trained_by": "pretrained"
    },
    "2": {
      "differences": {
        "sop_v1/val": {
          "recall_at_1_difference": {
            "ci_high": -0.048582,
            "ci_low": -0.064436,
            "queries": 5896,
            "row": 12,
            "run": "rung2 vs rung1",
            "source": "results/ladder_summary.csv",
            "value": -0.056818
          }
        }
      },
      "measured": true,
      "scores": {
        "sop_v1/val": {
          "map_at_r": {
            "ci_high": 0.426788,
            "ci_low": 0.392773,
            "queries": 5896,
            "row": 9,
            "run": "rung2",
            "source": "results/ladder_summary.csv",
            "value": 0.409937
          },
          "recall_at_1": {
            "ci_high": 0.721855,
            "ci_low": 0.686594,
            "queries": 5896,
            "row": 10,
            "run": "rung2",
            "source": "results/ladder_summary.csv",
            "value": 0.705224
          },
          "recall_at_5": {
            "ci_high": 0.826507,
            "ci_low": 0.800166,
            "queries": 5896,
            "row": 11,
            "run": "rung2",
            "source": "results/ladder_summary.csv",
            "value": 0.814111
          }
        }
      },
      "trained_by": "us (from pretrained weights)"
    },
    "3": {
      "differences": {},
      "measured": true,
      "scores": {
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "default settings (no search); one run with seed 0; no confidence interval yet; per-epoch log in results/rung3_log.csv",
            "queries": 5896,
            "row": 7,
            "run": "runs/rung3",
            "source": "results/ladder_validation.csv",
            "value": 0.8151
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "default settings (no search); one run with seed 0; no confidence interval yet; per-epoch log in results/rung3_log.csv",
            "queries": 5896,
            "row": 7,
            "run": "runs/rung3",
            "source": "results/ladder_validation.csv",
            "value": 0.9116
          }
        }
      },
      "trained_by": "pretrained backbone; last 2 blocks + head trained by us"
    },
    "4": {
      "differences": {},
      "measured": true,
      "scores": {
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.9150, 0.9147, 0.9125); the main rung 4 set (decided 2026-12-01 before scores were opened); best epoch chosen on this validation split; no confidence interval yet",
            "queries": 5896,
            "row": 8,
            "run": "zen-rung4-check-seeds/runs/rung4_tuned-seeds",
            "source": "results/ladder_validation.csv",
            "value": 0.9141
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.9150, 0.9147, 0.9125); the main rung 4 set (decided 2026-12-01 before scores were opened); best epoch chosen on this validation split; no confidence interval yet",
            "queries": 5896,
            "row": 8,
            "run": "zen-rung4-check-seeds/runs/rung4_tuned-seeds",
            "source": "results/ladder_validation.csv",
            "value": 0.9621
          }
        }
      },
      "trained_by": "pretrained backbone; last 2 blocks + head trained by us"
    },
    "5": {
      "differences": {},
      "measured": true,
      "scores": {
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "winner chosen on validation; mean of seeds 0, 1, 2 (Recall@1 0.9118, 0.9154, 0.9201); best epoch chosen on this validation split; no confidence interval yet",
            "queries": 5896,
            "row": 9,
            "run": "zen-rung5-c2-triplet-seeds-seeds/runs/rung5_triplet_tuned-seeds",
            "source": "results/ladder_validation.csv",
            "value": 0.9158
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "winner chosen on validation; mean of seeds 0, 1, 2 (Recall@1 0.9118, 0.9154, 0.9201); best epoch chosen on this validation split; no confidence interval yet",
            "queries": 5896,
            "row": 9,
            "run": "zen-rung5-c2-triplet-seeds-seeds/runs/rung5_triplet_tuned-seeds",
            "source": "results/ladder_validation.csv",
            "value": 0.9617
          }
        }
      },
      "trained_by": "pretrained backbone; last 2 blocks + head trained by us"
    },
    "6": {
      "differences": {},
      "measured": true,
      "scores": {
        "core50_v1/moved": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.6108, 0.5895, 0.5868); 500 teaching pictures; no test session used; no confidence interval for the mean yet (per seed 95% intervals over objects in moved_item.json)",
            "queries": 2965,
            "row": 11,
            "run": "eval-rung6/rung6_last2_tuned_wise050 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.5957
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.6108, 0.5895, 0.5868); 500 teaching pictures; no test session used; no confidence interval for the mean yet (per seed 95% intervals over objects in moved_item.json)",
            "queries": 2965,
            "row": 11,
            "run": "eval-rung6/rung6_last2_tuned_wise050 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.9141
          }
        },
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "winner chosen on the average with the moved-item check; mean of seeds 0, 1, 2 (Recall@1 0.8938, 0.8945, 0.8889; recomputed on the laptop); Recall@5 not recorded; no confidence interval yet",
            "queries": 5896,
            "row": 10,
            "run": "eval-rung6/rung6_last2_tuned_wise050 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.8924
          }
        }
      },
      "trained_by": "pretrained backbone; last 2 blocks + head trained by us, blended with pretrained"
    },
    "7": {
      "differences": {},
      "measured": true,
      "scores": {
        "core50_v1/moved": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.8047, 0.7238, 0.7551); 500 teaching pictures; no test session used; no confidence interval for the mean yet",
            "queries": 2965,
            "row": 13,
            "run": "eval-rung7/rung7-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.7612
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.8047, 0.7238, 0.7551); 500 teaching pictures; no test session used; no confidence interval for the mean yet",
            "queries": 2965,
            "row": 13,
            "run": "eval-rung7/rung7-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.9628
          }
        },
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "settings and best epoch chosen on the average with the moved-item check; mean of seeds 0, 1, 2 (Recall@1 0.8757, 0.8777, 0.8557; recomputed on the laptop); not blended: the 50% blend did not raise seed 0's average (0.839 vs 0.840); 8 epochs, not 20, to fit the budget; no folds (the folds job failed); no confidence interval yet",
            "queries": 5896,
            "row": 12,
            "run": "eval-rung7/rung7-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.8697
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "settings and best epoch chosen on the average with the moved-item check; mean of seeds 0, 1, 2 (Recall@1 0.8757, 0.8777, 0.8557; recomputed on the laptop); not blended: the 50% blend did not raise seed 0's average (0.839 vs 0.840); 8 epochs, not 20, to fit the budget; no folds (the folds job failed); no confidence interval yet",
            "queries": 5896,
            "row": 12,
            "run": "eval-rung7/rung7-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.937
          }
        }
      },
      "trained_by": "pretrained backbone; last 2 blocks + head trained by us"
    },
    "8": {
      "differences": {},
      "measured": true,
      "scores": {
        "core50_v1/moved": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.9632, 0.9683, 0.9450; Recall@5 0.9966, 0.9970, 0.9963); 500 teaching pictures; no test session used; no confidence interval for the mean yet (per seed 95% intervals over objects in moved_item.json)",
            "queries": 2965,
            "row": 15,
            "run": "eval-rung8/rung8-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.9589
          },
          "recall_at_5": {
            "ci_high": null,
            "ci_low": null,
            "note": "mean of seeds 0, 1, 2 (Recall@1 0.9632, 0.9683, 0.9450; Recall@5 0.9966, 0.9970, 0.9963); 500 teaching pictures; no test session used; no confidence interval for the mean yet (per seed 95% intervals over objects in moved_item.json)",
            "queries": 2965,
            "row": 15,
            "run": "eval-rung8/rung8-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.9966
          }
        },
        "sop_v1/val": {
          "recall_at_1": {
            "ci_high": null,
            "ci_low": null,
            "note": "settings and best epoch chosen on the average with the moved-item check; mean of seeds 0, 1, 2 (Recall@1 0.8119, 0.8073, 0.8304; recomputed on the laptop; before stage 2: 0.8757); Recall@5 not recorded; no confidence interval yet",
            "queries": 5896,
            "row": 14,
            "run": "eval-rung8/rung8-seed0 (+ seed1, seed2)",
            "source": "results/ladder_validation.csv",
            "value": 0.8165
          }
        }
      },
      "trained_by": "pretrained backbone; last 2 blocks + head trained by us"
    }
  },
  "sources": [
    "results/ladder_summary.csv",
    "results/ladder_validation.csv",
    "results/rung0_log.csv",
    "results/rung3_log.csv",
    "results/rung5_losses.csv",
    "results/rung6_styles.csv"
  ]
};
