# 06 — Use Cases and User Stories

| Field | Value |
|---|---|
| Basis | UML use-case modelling; Cockburn "fully dressed" use-case format; user stories with Gherkin acceptance criteria |
| Requirements | [`04-software-requirements-specification.md`](04-software-requirements-specification.md) |

## 1. Actors

| Actor | Type | Description |
|---|---|---|
| Wearer | Primary | Wears the headset, owns the items |
| Presenter | Primary | Operates the audience view during the demo |
| Enrolled person | Secondary | Consenting person who is recognised |
| ML engineer | Primary | Runs data and training pipelines |
| Clock | Secondary | Triggers retention clean-up at start-up |
| Language model (Ollama) | Secondary system | Turns text into a tool call |

## 2. Use-case diagram

```mermaid
flowchart LR
    W((Wearer))
    P((Presenter))
    E((Enrolled person))
    ML((ML engineer))
    LLM[[Language model]]

    subgraph ZG[Zen Glasses]
        UC1([UC-01 Identify my item])
        UC2([UC-02 Ask where an item was last seen])
        UC3([UC-03 Teach a new item])
        UC4([UC-04 Enrol a person])
        UC5([UC-05 Create a reminder])
        UC6([UC-06 Receive a reminder])
        UC7([UC-07 Ask who I saw today])
        UC8([UC-08 Ask whether I did something today])
        UC9([UC-09 Forget a person or item])
        UC10([UC-10 Search a recorded video])
        UC11([UC-11 Switch trained / untrained model])
        UC12([UC-12 Give a voice command])
        UC13([UC-13 Prepare datasets])
        UC14([UC-14 Train and evaluate a ladder rung])
    end

    W --- UC1 & UC2 & UC3 & UC4 & UC5 & UC6 & UC7 & UC8 & UC9 & UC12
    P --- UC10 & UC11
    E --- UC4
    ML --- UC13 & UC14
    UC12 -. includes .-> LLM
    UC2 -. may use .-> UC12
    UC5 -. may use .-> UC12
    UC9 -. may use .-> UC12
```

## 3. Use-case summary

| ID | Name | Primary actor | Requirements | Priority |
|---|---|---|---|---|
| UC-01 | Identify my item | Wearer | FR-REC-001…007, FR-UI-003 | Must |
| UC-02 | Ask where an item was last seen | Wearer | FR-MEM-001…006 | Must |
| UC-03 | Teach a new item | Wearer | FR-ENR-001…007 | Must |
| UC-04 | Enrol a person | Wearer | FR-FAC-003, FR-ENR-001…004 | Must |
| UC-05 | Create a reminder | Wearer | FR-REM-001, FR-REM-002 | Must |
| UC-06 | Receive a reminder | Wearer | FR-REM-003…005, FR-REM-007 | Must |
| UC-07 | Ask who I saw today | Wearer | FR-FAC-005 | Must |
| UC-08 | Ask whether I did something today | Wearer | FR-DID-001…004 | Should |
| UC-09 | Forget a person or item | Wearer | FR-FGT-001…004, FR-VOI-007 | Must |
| UC-10 | Search a recorded video | Presenter | FR-VID-001…003 | Should |
| UC-11 | Switch trained / untrained model | Presenter | FR-REC-006, FR-UI-007 | Must |
| UC-12 | Give a voice command | Wearer | FR-VOI-001…009 | Must |
| UC-13 | Prepare datasets | ML engineer | FR-DATA-001…010 | Must |
| UC-14 | Train and evaluate a ladder rung | ML engineer | FR-ML-001…015 | Must |

## 4. Fully dressed use cases

### UC-01 Identify my item

| Field | Content |
|---|---|
| Goal | The wearer sees which of several lookalike items is theirs |
| Scope / level | Zen Glasses / user goal |
| Preconditions | Headset streaming; the item is enrolled or in the trained gallery |
| Success guarantee | Only the wearer's item carries its name; nothing is labelled below the threshold |
| Trigger | The wearer looks at a group of items |

**Main success scenario**
1. The headset view sends a frame to the brain.
2. The brain detects objects using the prompts of enrolled item kinds.
3. The brain embeds each crop with the active object model and compares it with the gallery.
4. The brain assigns the item name to the best match above the threshold, at most once per lookalike group.
5. After 3 consecutive matching frames the brain sends the label.
6. The headset view draws a glass card on the item in both eye views.
7. The brain logs a sighting (UC-02 data), at most once per 10 s.

**Extensions**
- 4a. No match above the threshold: no name is sent (optionally "not sure"); no sighting.
- 4b. Two detections exceed the threshold for the same item: only the higher one is labelled.
- 1a. Connection lost: the view shows "reconnecting" and retries.

### UC-02 Ask where an item was last seen

| Field | Content |
|---|---|
| Preconditions | At least one entity enrolled |
| Success guarantee | The reply states "last seen" with time, nearby entities and snapshot, or that it was never seen |
| Trigger | The wearer asks "where is/are my <item>?" or types it |

**Main success scenario**
1. The wearer gives the command (UC-12).
2. The brain resolves the item name (exact, then fuzzy match).
3. The brain fetches the latest sighting.
4. The brain replies "Last seen <time> near <nearby>" and attaches the snapshot.
5. The headset shows the card and reads the reply aloud.

**Extensions**
- 2a. Name not found: "I don't know an item called <name>. Did you mean <closest>?"
- 3a. No sighting: "I haven't seen <name> yet."
- 2b. Several matches: the brain asks which one.

### UC-03 Teach a new item

| Field | Content |
|---|---|
| Preconditions | Headset streaming |
| Success guarantee | The new item is recognised from the next frame without retraining |
| Trigger | "This is my <name>" (voice/typed) or tapping a box and typing a name |

**Main success scenario**
1. The wearer gives the command.
2. The brain picks the target: tapped box, else the object nearest the centre.
3. The brain collects about 10 good crops in up to 10 s, discarding small or blurred ones.
4. The brain stores the examples and adds the item kind to the detector prompts.
5. The headset shows "Learned <name>".

**Extensions**
- 3a. Fewer than 5 good crops in 10 s: enrolment fails with "Hold it closer and try again."
- 1a. Name exists: ask "Add to <name> or choose another name?" (FR-ENR-006).

### UC-04 Enrol a person

Same as UC-03 with these differences: the target is the largest face; before collecting crops the brain asks "Does <name> agree to be recognised?" and continues only on "yes", storing a consent record (FR-FAC-003). On "no" or no answer in 10 s, nothing is stored.

### UC-05 Create a reminder

1. The wearer says or types "remind me to <text> when I see <name>".
2. The brain resolves <name> to an enrolled entity (person or item).
3. The brain stores a pending reminder and replies "I'll remind you when I see <name>."

Extensions: name unknown → ask to enrol first; text over 280 characters → ask to shorten.

### UC-06 Receive a reminder

1. A pending reminder's trigger is recognised confidently for 1 s.
2. The brain marks the reminder delivered and links the sighting.
3. The headset shows the reminder card and reads it aloud; the audience log shows it.

Extensions: repeating reminder → stays pending; recognition drops before 1 s → nothing fires.

### UC-07 Ask who I saw today

The brain lists enrolled people with sightings since local midnight, with first and last time, and replies "Today you saw Omar at 10:05 and Sara at 13:40." Extension: none seen → "I haven't seen anyone you've introduced today."

### UC-08 Ask whether I did something today

1. The wearer asks "did I take my medicine today?".
2. The brain maps "medicine" to the item and looks for up-close events since midnight.
3. Found → "I saw your medicine held up close at 08:14" + snapshot. Not found → "I didn't see your medicine held up close today."

The reply never states that the action was done (FR-DID-003).

### UC-09 Forget a person or item

1. The wearer says "forget <name>" or presses Forget in the memory view.
2. The brain asks "Delete everything about <name>? This cannot be undone."
3. The wearer confirms.
4. The brain deletes all records in one transaction, then the files, and drops the entity from the galleries.
5. The brain replies with the counts deleted.

Extensions: no confirmation within 10 s → cancelled; name unknown → as UC-02 2a.

### UC-10 Search a recorded video

1. The presenter uploads a video in the memory view.
2. The brain processes it at 4 frames per second into a video session.
3. The presenter asks for an item; the brain returns the timestamp and frame of its last confident appearance.

### UC-11 Switch trained / untrained model

The presenter flips the switch; the brain swaps the object model, gallery and threshold; the audience view shows which model is active; labels change from the next frame.

### UC-12 Give a voice command

1. The wearer holds the talk button and speaks (≤ 15 s).
2. The phone sends the audio; the brain transcribes it locally and deletes the audio.
3. The brain asks the language model for a tool call from the fixed set.
4. The brain validates the call and runs it.
5. The reply is shown and spoken.

Extensions: 3a. Model unavailable, slow (> 5 s) or invalid → fallback parser; 3b. no command recognised → "Sorry, I can do: name, remind, where, who, did I, list reminders, forget."; 4a. destructive command → confirmation (UC-09).

### UC-13 Prepare datasets

1. The ML engineer runs the data command with a config.
2. The pipeline downloads/verifies SOP and creates the splits; for our videos it extracts frames, crops, filters and splits by session.
3. The pipeline writes the preprocessing report and split ID files.

### UC-14 Train and evaluate a ladder rung

1. The ML engineer runs the training command with a rung config.
2. The pipeline runs the Optuna search on validation folds (if configured), trains the final configuration, calibrates the threshold, saves weights and logs.
3. The ML engineer runs the evaluation command; results with CIs are written to `results/`.

## 5. User stories

Format: *As a <role>, I want <goal>, so that <benefit>.* Acceptance criteria in Gherkin. Each story names its requirements.

### US-01 Which one is mine (FR-REC-003, FR-REC-005)
As a wearer, I want only my bottle labelled among lookalikes, so that I take the right one.

```gherkin
Scenario: Only my item is labelled
  Given "Sara's bottle" is enrolled and three lookalike bottles are on the table
  When the wearer looks at the table for 2 seconds
  Then exactly one glass card reads "Sara's bottle"
  And it is on Sara's bottle

Scenario: Unsure match is not labelled
  Given the best similarity for every bottle is below the threshold
  When the frame is processed
  Then no bottle is labelled with a name
  And no sighting is stored
```

### US-02 Where did I leave it (FR-MEM-004, FR-MEM-005)
As a wearer, I want to ask where my keys were last seen, so that I find them fast.

```gherkin
Scenario: Item was seen
  Given "keys" were last seen at 08:12 near "laptop"
  When the wearer asks "where are my keys?"
  Then the reply is "Last seen at 08:12 near the laptop"
  And the snapshot from 08:12 is shown

Scenario: Item never seen
  Given "passport" is enrolled but has no sighting
  When the wearer asks "where is my passport?"
  Then the reply is "I haven't seen your passport yet."
```

### US-03 Teach a new item (FR-ENR-001…004)
As a wearer, I want to teach the glasses a new item in seconds, so that I don't need retraining.

```gherkin
Scenario: Item learned from the view
  Given a charger is in the centre of the view
  When the wearer says "this is my charger"
  Then within 10 seconds the reply is "Learned charger"
  And the next processed frame labels the charger
```

### US-04 Enrol a person with consent (FR-FAC-003, FR-FAC-004)
As a wearer, I want to introduce a friend who agrees, so that the glasses can remind me about them.

```gherkin
Scenario: Consent given
  When the wearer says "this is Omar"
  And answers "yes" to "Does Omar agree to be recognised?"
  Then Omar is enrolled with a consent record dated today

Scenario: No consent
  When the wearer says "this is Omar"
  And answers "no"
  Then nothing about Omar is stored
```

### US-05 Object reminder (FR-REM-001, FR-REM-003, FR-REM-004)
As a wearer, I want to be reminded to pack my charger when I see my bag, so that I don't forget it.

```gherkin
Scenario: Reminder fires on sight
  Given a pending reminder "pack the charger" on "bag"
  When "bag" is recognised confidently for 1 second
  Then the headset shows "pack the charger"
  And reads it aloud
  And the reminder becomes "delivered"
```

### US-06 People reminder (FR-REM-002)
As a wearer, I want a reminder when I see Omar, so that I ask him about the deadline.

```gherkin
Scenario: People reminder fires
  Given Omar is enrolled and a reminder "ask about the deadline" is tied to Omar
  When Omar's face is recognised for 1 second
  Then the reminder card appears and is read aloud
```

### US-07 Who did I see (FR-FAC-005)
As a wearer, I want to know who I saw today, so that I remember my day.

```gherkin
Scenario: Two people seen
  Given Omar was seen at 10:05 and Sara at 13:40 today
  When the wearer asks "who did I see today?"
  Then the reply lists Omar at 10:05 and Sara at 13:40
```

### US-08 Did I do it today (FR-DID-001…004)
As a wearer, I want to ask whether I took my medicine, so that I don't take it twice.

```gherkin
Scenario: Held up close
  Given the medicine box covered 20% of the frame for 3 seconds at 08:14
  When the wearer asks "did I take my medicine today?"
  Then the reply is "I saw your medicine held up close at 08:14"
  And the snapshot is shown

Scenario: Only a glance
  Given the medicine box was in view for 1 second
  When the wearer asks "did I take my medicine today?"
  Then the reply is "I didn't see your medicine held up close today."
```

### US-09 Forget (FR-FGT-001…004)
As an enrolled person, I want to be forgotten on request, so that my face is not kept.

```gherkin
Scenario: Forget after confirmation
  Given Omar has 12 examples, 30 sightings and 1 reminder
  When the wearer says "forget Omar" and confirms
  Then all of Omar's records and files are deleted
  And the reply reports the counts
  And Omar is not labelled in the next frame
```

### US-10 Voice command with fallback (FR-VOI-003, FR-VOI-004)
As a wearer, I want commands to work even if the language model fails, so that the demo never stalls.

```gherkin
Scenario: Language model down
  Given the language model is not running
  When the wearer says "where are my keys?"
  Then the fallback parser handles it
  And the reply arrives within 1.5 seconds
```

### US-11 Trained vs untrained (FR-REC-006, FR-UI-007)
As a presenter, I want to switch to the untrained model, so that the audience sees what training adds.

```gherkin
Scenario: Switch models
  Given the trained model is active
  When the presenter selects "untrained"
  Then the audience view shows "frozen DINOv2 (pretrained)"
  And labels come from the frozen model from the next frame
```

### US-12 Reproducible rung (FR-ML-011, NFR-REPRO-001)
As the instructor, I want every number to be reproducible, so that I can trust the results.

```gherkin
Scenario: Rerun a rung
  Given results/rung4.csv was produced from configs/rung4.yaml with seed 0
  When the rung is rerun with the same config and seed on the same machine
  Then Recall@1 matches within 0.5 percentage points
```

### US-13 No leakage (FR-DATA-006, NFR-REPRO-003)
As the ML engineer, I want the pipeline to refuse leaky splits, so that results are honest.

```gherkin
Scenario: Session appears in two splits
  Given session s4 is listed in both train and test
  When the split check runs
  Then it fails and names s4
```

### US-14 Video search (FR-VID-001…003)
As a presenter, I want to upload a walk-through video and ask where my keys were, so that the audience sees memory without a live walk.

```gherkin
Scenario: Item found in video
  Given a 90-second video where the keys appear last at 01:12
  When the presenter asks for "keys"
  Then the reply is "Last seen at 01:12 in the video" with the frame
```
