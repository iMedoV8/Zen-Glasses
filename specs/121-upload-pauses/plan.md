# Implementation Plan: Uploads that survive a slow connection

**Branch**: `task/121-upload-pauses` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## In short

```text
before: every action: connect 10 s, read 30 s → a 15 s pause stops an upload, and the reason is hidden
after:  put-object and get-object: 300 s each → the pause is allowed. Failures get a short, safe reason
        all other actions: connect 10 s, read 30 s (unchanged)
```

## Decisions

- **Change only the two file transfers.** Quick checks should still fail quickly.
- **No automatic retry.** A failed upload still needs a new approval. Files that are already in S3 are kept, checked and skipped.
- **Fixed messages instead of AWS's text,** which can contain web addresses and account numbers.
- **The code package changes,** because the launcher is part of it. A new upload sends that small package again. The picture package stays the same.

## Constitution Check

- Tests first, with the fake AWS runner. The automated tests make no AWS calls. No new dependency.
- Privacy: "nothing personal or secret in git", and no private details in error messages. What is sent to AWS does not change. Experiments: none. Speed targets: none.
