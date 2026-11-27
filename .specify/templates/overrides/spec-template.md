# Feature Specification: [FEATURE NAME]

**Feature Branch**: `task/[task-id]-[short-name]`

**Feature folder**: `specs/[NNN]-[task-id]-[name]`

**Created**: [DATE]

**Status**: Draft

**Input**: User description: "$ARGUMENTS"

## In short

<!--
  Two or three plain sentences a teammate new to this area can follow: what this task builds,
  why, and what done looks like. Then a "Words used here" list explaining every technical term
  this spec uses that is not already in the word list of docs/README.md. No bare codes (constitution VI).
-->

[What this task builds, why, and what done looks like]

**Words used here**: [term — plain meaning; or "none beyond the word list"]

## User Scenarios & Testing *(mandatory)*

<!--
  IMPORTANT: User stories should be PRIORITIZED as user journeys ordered by importance.
  Each user story/journey must be INDEPENDENTLY TESTABLE - meaning if you implement just ONE of them,
  you should still have a viable MVP (Minimum Viable Product) that delivers value.

  Assign priorities (P1, P2, P3, etc.) to each story, where P1 is the most critical.
  Think of each story as a standalone slice of functionality that can be:
  - Developed independently
  - Tested independently
  - Deployed independently
  - Demonstrated to users independently
-->

### User Story 1 - [Brief Title] (Priority: P1)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently - e.g., "Can be fully tested by [specific action] and delivers [specific value]"]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]
2. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

### User Story 2 - [Brief Title] (Priority: P2)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

### User Story 3 - [Brief Title] (Priority: P3)

[Describe this user journey in plain language]

**Why this priority**: [Explain the value and why it has this priority level]

**Independent Test**: [Describe how this can be tested independently]

**Acceptance Scenarios**:

1. **Given** [initial state], **When** [action], **Then** [expected outcome]

---

[Add more user stories as needed, each with an assigned priority]

### Edge Cases

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right edge cases.
-->

- What happens when [boundary condition]?
- How does system handle [error scenario]?

## Requirements *(mandatory)*

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right functional requirements.
-->

### Requirements covered

<!--
  Link the requirement tags this task covers (for example `ask-one-picture`), from
  docs/requirements.md. Do NOT invent new requirement tags here and do NOT
  restate or reword a requirement: the documents stay the source of truth
  (constitution, principle I). One line per tag: the tag, a link to where it is
  defined, and how this feature will show it is met.
-->

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| [tag, e.g. `ask-one-picture`] | [docs/requirements.md section, e.g. §7 Ask about what I see] | [acceptance scenario or test] |

**Decisions relied on**: [decisions in docs/design.md or an issue, each with one line on why it matters here]

**Build-order step**: [phase in docs/implementation-plan.md] — milestone: [the next milestone it serves]

### Gaps found

<!--
  If the task needs behaviour that no existing requirement covers, or two documents
  disagree, list it here as NEEDS CLARIFICATION and stop for the team lead's decision.
  Do not write a new requirement in this file.
-->

- [NEEDS CLARIFICATION: what is missing or contradictory, and where]

### Key Entities *(include if feature involves data)*

- **[Entity 1]**: [What it represents, key attributes without implementation]
- **[Entity 2]**: [What it represents, relationships to other entities]

## Success Criteria *(mandatory)*

<!--
  ACTION REQUIRED: Define measurable success criteria.
  These must be technology-agnostic and measurable.
-->

### Measurable Outcomes

- **SC-001**: [Measurable metric, e.g., "Users can complete account creation in under 2 minutes"]
- **SC-002**: [Measurable metric, e.g., "System handles 1000 concurrent users without degradation"]
- **SC-003**: [User satisfaction metric, e.g., "90% of users successfully complete primary task on first attempt"]
- **SC-004**: [Business metric, e.g., "Reduce support tickets related to [X] by 50%"]

## Assumptions

<!--
  ACTION REQUIRED: The content in this section represents placeholders.
  Fill them out with the right assumptions based on reasonable defaults
  chosen when the feature description did not specify certain details.
-->

- [Assumption about target users, e.g., "Users have stable internet connectivity"]
- [Assumption about scope boundaries, e.g., "Mobile support is out of scope for v1"]
- [Assumption about data/environment, e.g., "Existing authentication system will be reused"]
- [Dependency on existing system/service, e.g., "Requires access to the existing user profile API"]
