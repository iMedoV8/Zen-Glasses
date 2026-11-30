# Feature Specification: Faster uploads with progress

**Feature Branch**: `task/122-faster-uploads` · **Feature folder**: `specs/122-faster-uploads` · **Created**: 2026-11-30 · **Status**: Draft

**Input**: The second approved upload stopped on 2026-11-30 because the laptop's lid was closed, 13 minutes after it started. By then, only 2 of the 34 picture archives had finished. The team lead asked to continue.

## In short

The launcher sent one file at a time. Now it sends up to 4 picture archives at once and prints each file that finishes. Everything else stays in order, and the picture package's manifest (its list of files) still goes last.

**What we know and do not know:** about 100 to 150 MB were sent in 13 minutes, or about 1.0 to 1.5 Mbit/s. A speed test on the same laptop gave about 16 Mbit/s. Connecting to S3 in `us-east-1` took about 190 ms. A long delay can slow a single connection, so several at once may help. **This has not been measured on the real connection.**

## User Scenarios & Testing *(mandatory)*

1. **Several at once.** Given missing picture archives, when an approved upload starts, then up to 4 are sent at the same time. Code files are still sent one at a time, before the pictures. The picture manifest is sent only after every archive has been uploaded.
2. **Failure.** When a file fails, no waiting file starts. Files that are already being sent may finish. Then the launcher names the file that failed, counts every new file that was uploaded, and says that the approval has been used. Stopping the launcher with Ctrl+C also stops waiting files from starting.
3. **Progress.** As each new file finishes, the launcher prints its name and how many of the new files are done.
4. **Still safe.** Each file keeps its own checks and limits, nothing is overwritten, and nothing is retried automatically. Approvals and costs do not change.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| Safe uploads and one-time approvals | [task 119](../119-sagemaker-training/spec.md), FR-001a and FR-004 | Scenarios 1, 2 and 4 |

- **FR-001**: At most 4 uploads at once, and only for picture archives.
- **FR-002**: The picture manifest is never sent after a failure.

## Success Criteria *(mandatory)*

- **SC-001**: Tests for scenarios 1 to 3 fail before the change and pass after it. They use events, not sleeps. Existing tests do not change.
- **SC-002**: With the real AWS tool and a fake server on this computer that limits the speed of each connection, 4 at once is clearly faster than 1. A failed upload never sends the manifest.
- **SC-003**: `make check`, `make smoke` and `make security` pass.

## Out of scope

Sending one file in several parts, automatic retries, another Region, keeping the laptop awake with its lid closed, and starting another upload.
