window.ZEN_NUMBERS = {
  "configs": {
    "configs/rung0.yaml": {
      "backbone": {
        "name": "resnet18",
        "pretrained": false
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": "all"
      },
      "run_name": "rung0",
      "rung": 0,
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "lr": {
          "backbone": 0.001,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "random",
        "patience": 3,
        "schedule": {
          "kind": "constant"
        },
        "seed": 0,
        "weight_decay": 0.05
      }
    },
    "configs/rung1.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "frozen_knn",
      "run_name": "rung1",
      "rung": 1,
      "splits": {
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      }
    },
    "configs/rung2.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "linear_probe",
      "probe": {
        "batch_size": 1024,
        "epochs": 30,
        "lr": 0.001,
        "seed": 0,
        "weight_decay": 0.0001
      },
      "run_name": "rung2",
      "rung": 2,
      "splits": {
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      }
    },
    "configs/rung3.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung3",
      "rung": 3,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "lr": {
          "backbone": 1e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "random",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.05
      }
    },
    "configs/rung4_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung4_tuned",
      "rung": 4,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "lr": {
          "backbone": 8.136691985241503e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.07921365240365517
      }
    },
    "configs/rung5/arcface_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung5_arcface_tuned",
      "rung": 5,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "loss_params.margin": {
            "high": 40,
            "low": 10,
            "type": "float"
          },
          "loss_params.scale": {
            "high": 64,
            "low": 16,
            "type": "float"
          },
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "arcface",
        "loss_params": {
          "margin": 36.35179469903619,
          "scale": 17.039157162108655
        },
        "lr": {
          "backbone": 1.3950326349628431e-05,
          "head": 0.001,
          "loss": 0.01
        },
        "margin": 0.2,
        "miner": "none",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.0704594303790968
      }
    },
    "configs/rung5/contrastive_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung5_contrastive_tuned",
      "rung": 5,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "loss_params.neg_margin": {
            "high": 1.5,
            "low": 0.3,
            "type": "float"
          },
          "loss_params.pos_margin": {
            "high": 0.5,
            "low": 0.0,
            "type": "float"
          },
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 64
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "contrastive",
        "loss_params": {
          "neg_margin": 1.1883685885671147,
          "pos_margin": 0.17279279598390104
        },
        "lr": {
          "backbone": 4.365732481596164e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "none",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.01014615515085384
      }
    },
    "configs/rung5/multi_similarity_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung5_multi_similarity_tuned",
      "rung": 5,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "loss_params.alpha": {
            "high": 5,
            "low": 1,
            "type": "float"
          },
          "loss_params.base": {
            "high": 0.7,
            "low": 0.3,
            "type": "float"
          },
          "loss_params.beta": {
            "high": 60,
            "low": 20,
            "type": "float"
          },
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 16
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "multi_similarity",
        "loss_params": {
          "alpha": 3.153637002096385,
          "base": 0.32294995528952886,
          "beta": 42.86914059017915,
          "epsilon": 0.1
        },
        "lr": {
          "backbone": 9.913112451751016e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "none",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08668882340806203
      }
    },
    "configs/rung5/supcon_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung5_supcon_tuned",
      "rung": 5,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "loss_params.temperature": {
            "high": 0.3,
            "low": 0.03,
            "type": "float"
          },
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "supcon",
        "loss_params": {
          "temperature": 0.20259167847675252
        },
        "lr": {
          "backbone": 9.071181703664767e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "none",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08675068814283467
      }
    },
    "configs/rung5/triplet_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung5_triplet_tuned",
      "rung": 5,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "loss_params.margin": {
            "high": 0.5,
            "low": 0.05,
            "type": "float"
          },
          "lr.backbone": {
            "high": 0.0001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 20
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 64
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 7.924411597077271e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.0387898911622969
      }
    },
    "configs/rung6/full_llrd_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": "all"
      },
      "run_name": "rung6_full_llrd_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.llrd": {
            "high": 0.9,
            "low": 0.65,
            "type": "float"
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "llrd": 0.6822315744137133,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.00012384930898256405,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.015420292446634285
      }
    },
    "configs/rung6/full_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": "all"
      },
      "run_name": "rung6_full_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 7.126995609048586e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.06508861504501794
      }
    },
    "configs/rung6/last2_llrd_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung6_last2_llrd_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.llrd": {
            "high": 0.9,
            "low": 0.65,
            "type": "float"
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "llrd": 0.6822315744137133,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.00012384930898256405,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.015420292446634285
      }
    },
    "configs/rung6/last2_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung6_last2_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.0008626905220714901,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08192427077950512
      }
    },
    "configs/rung6/lora_r16_llrd_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "lora": {
          "alpha": 32,
          "rank": 16
        },
        "unfreeze_blocks": 0
      },
      "run_name": "rung6_lora_r16_llrd_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.llrd": {
            "high": 0.9,
            "low": 0.65,
            "type": "float"
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 16
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "llrd": 0.8451322940716139,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.00021600820741402046,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08830109334221373
      }
    },
    "configs/rung6/lora_r16_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "lora": {
          "alpha": 32,
          "rank": 16
        },
        "unfreeze_blocks": 0
      },
      "run_name": "rung6_lora_r16_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.0008626905220714901,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08192427077950512
      }
    },
    "configs/rung6/lora_r4_llrd_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "lora": {
          "alpha": 8,
          "rank": 4
        },
        "unfreeze_blocks": 0
      },
      "run_name": "rung6_lora_r4_llrd_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.llrd": {
            "high": 0.9,
            "low": 0.65,
            "type": "float"
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 16
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "llrd": 0.8451322940716139,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.00021600820741402046,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08830109334221373
      }
    },
    "configs/rung6/lora_r4_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "lora": {
          "alpha": 8,
          "rank": 4
        },
        "unfreeze_blocks": 0
      },
      "run_name": "rung6_lora_r4_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.0008626905220714901,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08192427077950512
      }
    },
    "configs/rung6/lora_r8_llrd_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "lora": {
          "alpha": 16,
          "rank": 8
        },
        "unfreeze_blocks": 0
      },
      "run_name": "rung6_lora_r8_llrd_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.llrd": {
            "high": 0.9,
            "low": 0.65,
            "type": "float"
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 16
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "llrd": 0.8451322940716139,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.00021600820741402046,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08830109334221373
      }
    },
    "configs/rung6/lora_r8_tuned.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "lora": {
          "alpha": 16,
          "rank": 8
        },
        "unfreeze_blocks": 0
      },
      "run_name": "rung6_lora_r8_tuned",
      "rung": 6,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "standard",
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 20,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 0.0008626905220714901,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.08192427077950512
      }
    },
    "configs/rung7.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/sop",
      "eval_protocol": "leave_one_out",
      "extra_val": {
        "data_dir": "datasets/core50/core50_128x128",
        "eval_protocol": "gallery",
        "label_rule": "core50_object",
        "name": "core50_moved",
        "splits": {
          "train": "splits/core50_v1/teach.txt",
          "val": "splits/core50_v1/check.txt"
        }
      },
      "image_size": 224,
      "label_rule": "sop_product",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung7",
      "rung": 7,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 0.001,
            "low": 1e-06,
            "type": "log_float"
          },
          "training.batch.p": {
            "type": "choice",
            "values": [
              16,
              32,
              64
            ]
          },
          "training.weight_decay": {
            "high": 0.1,
            "low": 0.01,
            "type": "float"
          }
        },
        "split": "val",
        "subset": 0.3,
        "trials": 10
      },
      "selection": "mean",
      "splits": {
        "test": "splits/sop_v1/test.txt",
        "train": "splits/sop_v1/train.txt",
        "val": "splits/sop_v1/val.txt"
      },
      "training": {
        "augment": "head_camera",
        "augment_params": {
          "background_border": 0.9,
          "background_p": 0.5,
          "background_white": 240,
          "backgrounds": {
            "data_dir": "datasets/backgrounds",
            "list": "splits/backgrounds_v1/kept.txt"
          },
          "blur_kernel": [
            3,
            15
          ],
          "blur_p": 0.5,
          "brightness_drop": 0.4,
          "crop_ratio": [
            0.75,
            1.33
          ],
          "crop_scale": [
            0.4,
            1.0
          ],
          "gamma": [
            1.2,
            2.5
          ],
          "jpeg_p": 0.5,
          "jpeg_quality": [
            40,
            90
          ],
          "lamp_kelvin": [
            2700,
            6500
          ],
          "lamp_p": 0.5,
          "low_light_p": 0.5,
          "noise_p": 0.5,
          "noise_sigma": 0.05,
          "rotation": 25,
          "rotation_p": 0.5
        },
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 8,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 8.663279761354558e-05,
          "head": 0.001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.04938284901364233
      }
    },
    "configs/rung8.yaml": {
      "backbone": {
        "name": "dinov3_small",
        "pretrained": true
      },
      "data_dir": "datasets/core50/core50_128x128",
      "eval_protocol": "gallery",
      "extra_val": {
        "data_dir": "datasets/sop",
        "eval_protocol": "leave_one_out",
        "label_rule": "sop_product",
        "name": "sop_val",
        "splits": {
          "val": "splits/sop_v1/val.txt"
        }
      },
      "image_size": 224,
      "init_from": "runs/rung7",
      "label_rule": "core50_object",
      "method": "fine_tune",
      "model": {
        "embed_dim": 128,
        "unfreeze_blocks": 2
      },
      "run_name": "rung8",
      "rung": 8,
      "search": {
        "epochs": 3,
        "seed": 0,
        "space": {
          "lr.backbone": {
            "high": 1e-05,
            "low": 1e-07,
            "type": "log_float"
          },
          "lr.head": {
            "high": 0.001,
            "low": 1e-05,
            "type": "log_float"
          }
        },
        "split": "val",
        "subset": 1.0,
        "trials": 20
      },
      "selection": "mean",
      "splits": {
        "gallery": "splits/core50_v1/teach.txt",
        "test": "splits/core50_v1/test.txt",
        "train": "splits/core50_v1/train.txt",
        "val": "splits/core50_v1/check.txt"
      },
      "training": {
        "augment": "head_camera",
        "augment_params": {
          "background_border": 0.9,
          "background_p": 0.5,
          "background_white": 240,
          "backgrounds": {
            "data_dir": "datasets/backgrounds",
            "list": "splits/backgrounds_v1/kept.txt"
          },
          "blur_kernel": [
            3,
            15
          ],
          "blur_p": 0.5,
          "brightness_drop": 0.4,
          "crop_ratio": [
            0.75,
            1.33
          ],
          "crop_scale": [
            0.4,
            1.0
          ],
          "gamma": [
            1.2,
            2.5
          ],
          "jpeg_p": 0.5,
          "jpeg_quality": [
            40,
            90
          ],
          "lamp_kelvin": [
            2700,
            6500
          ],
          "lamp_p": 0.5,
          "low_light_p": 0.5,
          "noise_p": 0.5,
          "noise_sigma": 0.05,
          "rotation": 25,
          "rotation_p": 0.5
        },
        "batch": {
          "k": 4,
          "p": 32
        },
        "batches_per_epoch": null,
        "epochs": 10,
        "loss": "triplet",
        "loss_params": {
          "margin": 0.24667013909124585
        },
        "lr": {
          "backbone": 8.663279761354558e-06,
          "head": 0.0001
        },
        "margin": 0.2,
        "miner": "batch_hard",
        "mixed_precision": "bf16",
        "patience": 3,
        "schedule": {
          "kind": "cosine",
          "warmup_epochs": 1
        },
        "seed": 0,
        "weight_decay": 0.05
      }
    }
  },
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
  "recipes": {
    "0": "configs/rung0.yaml",
    "1": "configs/rung1.yaml",
    "2": "configs/rung2.yaml",
    "3": "configs/rung3.yaml",
    "4": "configs/rung4_tuned.yaml",
    "5": "configs/rung5/triplet_tuned.yaml",
    "6": "configs/rung6/last2_tuned.yaml",
    "7": "configs/rung7.yaml",
    "8": "configs/rung8.yaml"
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
  "runs": {
    "0:sop_v1/val": {
      "commit": "3bfedd8",
      "config": "configs/rung0.yaml",
      "device": "cuda",
      "row": 6,
      "run": "runs/rung0",
      "source": "results/ladder_validation.csv"
    },
    "1:core50_v1/moved": {
      "commit": "576e9f9",
      "config": "configs/rung1.yaml",
      "device": "cpu",
      "row": 3,
      "run": "runs/rung1_core50",
      "source": "results/ladder_validation.csv"
    },
    "1:sop_v1/val": {
      "commit": "85cae35",
      "config": "configs/rung1.yaml",
      "device": "mps",
      "row": 2,
      "run": "runs/rung1",
      "source": "results/ladder_validation.csv"
    },
    "2:sop_v1/val": {
      "commit": "eea35e2",
      "config": "configs/rung2.yaml",
      "device": "mps",
      "row": 5,
      "run": "runs/rung2",
      "source": "results/ladder_validation.csv"
    },
    "3:sop_v1/val": {
      "commit": "86f2edb",
      "config": "configs/rung3.yaml",
      "device": "cuda",
      "row": 7,
      "run": "runs/rung3",
      "source": "results/ladder_validation.csv"
    },
    "4:sop_v1/val": {
      "commit": "5436404",
      "config": "configs/rung4_tuned.yaml",
      "device": "cuda (AWS ml.g6.2xlarge)",
      "row": 8,
      "run": "zen-rung4-check-seeds/runs/rung4_tuned-seeds",
      "source": "results/ladder_validation.csv"
    },
    "5:sop_v1/val": {
      "commit": "e836563",
      "config": "configs/rung5/triplet_tuned.yaml",
      "device": "cuda (AWS ml.g6.4xlarge)",
      "row": 9,
      "run": "zen-rung5-c2-triplet-seeds-seeds/runs/rung5_triplet_tuned-seeds",
      "source": "results/ladder_validation.csv"
    },
    "6:core50_v1/moved": {
      "commit": "aeba432",
      "config": "configs/rung6/last2_tuned.yaml",
      "device": "mps",
      "row": 11,
      "run": "eval-rung6/rung6_last2_tuned_wise050 (+ seed1, seed2)",
      "source": "results/ladder_validation.csv"
    },
    "6:sop_v1/val": {
      "commit": "aeba432",
      "config": "configs/rung6/last2_tuned.yaml",
      "device": "mps",
      "row": 10,
      "run": "eval-rung6/rung6_last2_tuned_wise050 (+ seed1, seed2)",
      "source": "results/ladder_validation.csv"
    },
    "7:core50_v1/moved": {
      "commit": "1119902",
      "config": "configs/rung7.yaml",
      "device": "cuda (Legion, RTX 3060 Laptop)",
      "row": 13,
      "run": "eval-rung7/rung7-seed0 (+ seed1, seed2)",
      "source": "results/ladder_validation.csv"
    },
    "7:sop_v1/val": {
      "commit": "1119902",
      "config": "configs/rung7.yaml",
      "device": "cuda (Legion, RTX 3060 Laptop)",
      "row": 12,
      "run": "eval-rung7/rung7-seed0 (+ seed1, seed2)",
      "source": "results/ladder_validation.csv"
    },
    "8:core50_v1/moved": {
      "commit": "05cdbda",
      "config": "configs/rung8.yaml",
      "device": "cuda (Legion, RTX 3060 Laptop)",
      "row": 15,
      "run": "eval-rung8/rung8-seed0 (+ seed1, seed2)",
      "source": "results/ladder_validation.csv"
    },
    "8:sop_v1/val": {
      "commit": "05cdbda",
      "config": "configs/rung8.yaml",
      "device": "cuda (Legion, RTX 3060 Laptop)",
      "row": 14,
      "run": "eval-rung8/rung8-seed0 (+ seed1, seed2)",
      "source": "results/ladder_validation.csv"
    }
  },
  "sources": [
    "results/ladder_summary.csv",
    "results/ladder_validation.csv",
    "results/rung0_log.csv",
    "results/rung3_log.csv",
    "results/rung5_losses.csv",
    "results/rung6_styles.csv",
    "results/speed.csv"
  ],
  "splits": {
    "splits/backgrounds_v1/counts.json": {
      "dropped_face": 33,
      "dropped_failed": 0,
      "dropped_person": 223,
      "kept": 1862,
      "kept_by_filter": 1882,
      "removed_by_hand": 20,
      "seen": 2138
    },
    "splits/backgrounds_v1/kept.txt": {
      "pictures": 1862
    },
    "splits/core50_v1/check.txt": {
      "objects": 50,
      "pictures": 2965,
      "sessions": [
        "s9"
      ]
    },
    "splits/core50_v1/teach.txt": {
      "objects": 50,
      "pictures": 500,
      "sessions": [
        "s11"
      ]
    },
    "splits/core50_v1/test.txt": {
      "objects": 50,
      "pictures": 8062,
      "sessions": [
        "s3",
        "s7",
        "s10"
      ]
    },
    "splits/core50_v1/train.txt": {
      "objects": 50,
      "pictures": 19860,
      "sessions": [
        "s1",
        "s2",
        "s4",
        "s5",
        "s6",
        "s8",
        "s11"
      ]
    },
    "splits/pods_v1/distractors.txt": {
      "pictures": 2425
    },
    "splits/pods_v1/in_distribution.txt": {
      "pictures": 1911
    },
    "splits/pods_v1/objects.txt": {
      "pictures": 70
    },
    "splits/pods_v1/pose.txt": {
      "pictures": 1786
    },
    "splits/pods_v1/pose_and_distractors.txt": {
      "pictures": 1425
    },
    "splits/pods_v1/teach.txt": {
      "pictures": 210
    },
    "splits/sop_v1/test.txt": {
      "pictures": 60502,
      "products": 11316
    },
    "splits/sop_v1/train.txt": {
      "pictures": 53655,
      "products": 10187
    },
    "splits/sop_v1/val.txt": {
      "pictures": 5896,
      "products": 1131
    }
  }
};
