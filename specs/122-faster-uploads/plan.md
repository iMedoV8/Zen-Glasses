# Implementation Plan: Faster uploads with progress

**Branch**: `task/122-faster-uploads` | **Date**: 2026-11-30 | **Spec**: [spec.md](spec.md)

## In short

```text
before: code files → picture archives, one at a time → manifest
after:  code files → picture archives, up to 4 at once → manifest (only if all of them were uploaded)
        a failure → start no more files → wait for the files already being sent → say what happened
```

## Decisions

- **Four threads, only for picture archives.** Each one runs the AWS tool with the same checks as before. Code files are small, so they stay in order.
- **After a failure, wait for the files already being sent.** Stopping them would waste what they had sent. Files that finish are kept in S3, checked and skipped next time.
- **The first failure is the one reported,** because later ones often have the same cause.
- **The code package changes,** because the launcher is part of it. The picture package and its folder in S3 stay the same, so the 2 archives already uploaded are kept.

## Constitution Check

- Tests first, with the fake AWS runner or a fake upload function. The automated tests make no AWS calls. No new dependency.
- Privacy: "nothing personal or secret in git". What is sent to AWS does not change. Experiments: none. Speed targets: none.
