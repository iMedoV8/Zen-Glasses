# Implementation Plan: Load pictures faster without changing training

**Branch**: `task/123-picture-loading` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## In short

```text
before: open → choose and apply edits → convert (one picture at a time) → train → next batch
after:  open (threads) → choose edits (in order, one thread) → apply edits (threads) → convert the whole batch
        the next batch is loaded like this while the GPU trains on the current one
```

## What was measured first (M5 MacBook Air, 256 real training pictures)

| | Today | New loading, 8 threads |
|---|---|---|
| One view | 330 ms | 107 ms |
| Two views (SupCon) | 449 ms | 187 ms |

The finished code took 118 ms (one view) and 213 ms (two views), against 346 ms and 459 ms for the old code in the same run (medians of 10 batches). Preparing 2,048 validation pictures for a tiny pretend model took 0.8 s, against 2.3 s. With a pretend GPU step as long as the G6's (a plain wait), loading ahead took 313 ms for a triplet batch (with a 292 ms step) and 619 ms for a SupCon batch (with a 588 ms step).

The table shows the prototype, with the median of 6 batches. The batches and the random-number state were identical in every run. Choosing the edits took 5 ms (one view) or 9 ms (two views). **This is not the AWS speed.** Loading ahead has not been timed with a GPU. On the laptop, a training step used no shared random numbers in any of 17 configs (all of rungs 5 and 6, rung 3 and tuned rung 4; DINOv3's layout with untrained weights).

## Decisions

- **Threads, not processes.** Pillow and PyTorch do much of this work without holding Python's lock. Processes would need more code, would start slowly on Windows and macOS, and need shared memory, which can be small in cloud containers.
- **Convert the whole batch at once.** It does the same arithmetic as `ToTensor` and `Normalize` and gives the same bits, and more threads no longer make it slower.
- **Load only one batch ahead.** This is enough to keep the GPU busy when loading is faster than training. It needs memory for one more batch on the computer, not on the GPU.
- **Close before passing an error on.** `train` uses `contextlib.closing`, which waits for the batch that is loading.
- **The paid test stays the same.** It still times loading and the training step separately, using the new loading. Real runs already record each epoch's time.

## Constitution Check

- Tests first, with fake pictures on the CPU. No network and no new dependency.
- Privacy: none (nothing new leaves the computer). Experiments: "repeatable runs" and "fair comparisons" (exact matches). Speed targets: "One ladder rung trains in under 3 hours". Loading times are measured before and after. Whole rungs are not.
