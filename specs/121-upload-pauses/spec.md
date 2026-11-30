# Feature Specification: Uploads that survive a slow connection

**Feature Branch**: `task/121-upload-pauses` · **Feature folder**: `specs/121-upload-pauses` · **Created**: 2026-11-30 · **Status**: Draft

**Input**: On 2026-11-30 the team lead approved the first upload (task 119). It stopped at the first 50 MB picture file. The code package had already been uploaded. The launcher only said: "AWS returned an error without a recognized response code."

## In short

The AWS tool's 10-second connection limit also applies while it sends a file, so a longer pause stops the upload. Uploads and downloads now allow much longer pauses. If one still fails, the launcher says what kind of failure it was and how much was uploaded.

**What we know and do not know:** the pause problem was reproduced with the real AWS tool 2.42.7 and a fake server on this computer. With the 10-second limit, a 5-second pause worked, and 15 and 40-second pauses failed after about 10 seconds. With 60 seconds, a 40-second pause worked. **Nobody can prove that this stopped the real upload,** because the launcher did not keep the error. A large download was also running on the same connection, which may have slowed the upload.

## User Scenarios & Testing *(mandatory)*

1. **Pause.** Given a connection that pauses for up to 5 minutes while a file is sent or received, the transfer can continue. Each file still has at most an hour. Other AWS actions keep their short limits.
2. **Clear failure.** When a transfer fails, the launcher shows AWS's short error code, or says that it could not connect, that the connection closed, or that AWS did not answer in time. It never shows AWS's message, a web address or an account number.
3. **Upload progress.** When an upload stops, it names the file and says how many of the new files were uploaded. It says that the approval has been used.
4. **Still safe.** An unrecognised error still means that nobody knows whether the action happened. Nothing is retried automatically. Approvals, checks and limits do not change.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| Safe uploads and one-time approvals | [task 119](../119-sagemaker-training/spec.md), FR-001a and FR-004 | Scenarios 1, 3 and 4 |
| Nothing personal or secret in git or logs | [RULES.md §2](../../RULES.md) | Scenario 2 |

- **FR-001**: `put-object` and `get-object` use a connection limit and a read limit of 300 seconds each. All other actions keep 10 and 30 seconds.
- **FR-002**: Connection failures use fixed messages. An unknown AWS error code is shown only if it is a short word of letters and digits that starts with a letter. Both stay uncertain.

## Success Criteria *(mandatory)*

- **SC-001**: Tests for scenarios 1 to 4 fail before the change and pass after it. No existing test is weakened.
- **SC-002**: With the real AWS tool and a fake server on this computer, an upload through the launcher's own code survives a 40-second pause. It failed before the change.
- **SC-003**: `make check`, `make smoke` and `make security` pass.

## Out of scope

Automatic retries, sending one file in several parts, and starting another upload. A new upload needs a new plan and the team lead's approval.
