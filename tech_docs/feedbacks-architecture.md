# Feedbacks architecture and transitions

This document describes how ingeniamotion models the feedback selectors of an axis
and how it orders their writes so the drive's sensor limit is never exceeded.

## Feedback slots and encoders

An axis has five feedback selector registers, called slots:

- commutation (`COMMU_ANGLE_SENSOR`)
- reference (`COMMU_ANGLE_REF_SENSOR`)
- velocity (`CL_VEL_FBK_SENSOR`)
- position (`CL_POS_FBK_SENSOR`)
- auxiliary (`CL_AUX_FBK_SENSOR`)

Each slot is a `FeedbackSlot`. A slot holds a sensor type, and the corresponding
`Encoder` subclass (for example `Abs1Encoder` or `QeiEncoder`) provides the metadata
and resolution for that sensor. `AxisFeedbacks` owns the slots and caches one encoder
per sensor type.

A `FeedbacksConfiguration` is an immutable mapping from every slot to an encoder.
It is hashable, so the transition search can use it as a state.

## Drive limit

The drive accepts at most `MAX_SIMULTANEOUS_FEEDBACKS` (4) distinct sensor types
across its five selectors. Writing a fifth distinct sensor is rejected.

`FeedbacksConfiguration.can_execute_transition` mirrors this rule for a single write:
the write is allowed when fewer than four sensor types are active or when the new
encoder's sensor type is already active. The drive's check is conservative, so this
can reject a write that would leave four types active.

## Transition flow

`AxisFeedbacks.set_configuration` moves the axis from its current configuration to a
target configuration:

1. Read the current configuration, unless the caller passes one.
2. Call `transition_order`, which runs `_find_feedback_order`.
3. Write each `(slot, encoder)` pair in the returned order with `FeedbackSlot.set_encoder`.

`_find_feedback_order` is an A* search over full configurations. Each node is a
configuration and each edge is one write the drive accepts.

### Search heuristic

The heuristic is the number of slots whose encoder differs from the target. It is used
by the A* search in `_find_feedback_order`, and it decides which state the search
expands next. Each state's cost is:

$$\text{cost} = \text{writes made} + \text{mismatched slots}$$

The search always expands the state with the lowest cost first.

One write fixes at most one mismatch, so the count never overestimates the remaining
work. The first target reached therefore uses the fewest writes.

The count ignores the sensor limit. Parking writes fix no mismatch, so the search uses
them only when no cheaper path exists.

### Search tree example

This example uses two slots, A and B, and the target A=enc2, B=enc3. Numbers show the
expansion order. Each node shows its cost.

```mermaid
graph TD
    S["1. Start<br/>A=enc1, B=enc2<br/>cost 2"]:::start
    N1["2. A=enc2, B=enc2<br/>cost 2"]:::expanded
    N2["3. A=enc1, B=enc3<br/>cost 2"]:::expanded
    T["4. Target<br/>A=enc2, B=enc3<br/>cost 2"]:::target
    N3["A=enc3, B=enc2<br/>cost 3<br/>queued, never expanded"]:::pending
    P["A=enc1, B=enc2<br/>cost 4<br/>dead end: already seen"]:::pruned

    S -->|"write A=enc2"| N1
    S -->|"write B=enc3"| N2
    S -->|"write A=enc3"| N3
    N1 -->|"write B=enc3"| T
    N2 -->|"write A=enc2"| T
    N2 -->|"write B=enc2"| P

    classDef start fill:#cfe8ff,stroke:#2b6cb0,color:#1a202c
    classDef expanded fill:#d4f8d4,stroke:#2f855a,color:#1a202c
    classDef target fill:#fff3b0,stroke:#b7791f,color:#1a202c
    classDef pending fill:#e2e8f0,stroke:#718096,stroke-dasharray: 3 3,color:#1a202c
    classDef pruned fill:#fed7d7,stroke:#c53030,stroke-dasharray: 5 5,color:#1a202c
```

Blue is the start, green is expanded, yellow is the target, grey is queued but never
expanded, and red is a dead end skipped because the state was already seen.

### Search rules

- Candidate encoders are the encoders active in the current or target configuration.
  Other sensors are never needed.
- Candidates keep first-seen order, so the search is deterministic.
- A write is expanded only when the drive accepts it. Temporary parking writes, which
  assign an already-active encoder to a slot to free a sensor entry, are found by the
  same search.

If no sequence exists, `transition_order` raises `ValueError` with the current and
target configurations.

`AxisFeedbacks.update_configuration` applies a partial set of slot changes using one
read of the current configuration.

## Search flow

```mermaid
flowchart TD
    A[Start config] --> B{Equal to target?}
    B -- yes --> Z[No writes needed]
    B -- no --> C[Push start to priority queue]
    C --> D{Queue empty?}
    D -- yes --> X[Unreachable]
    D -- no --> E[Pop lowest cost + heuristic]
    E --> P{Popped state equals target?}
    P -- yes --> R[Return recorded write path]
    P -- no --> F[Try each slot and encoder]
    F --> G{Drive accepts write?}
    G -- no --> F
    G -- yes --> H{State unseen or reached with more writes?}
    H -- no --> F
    H -- yes --> I[Record path and push state with cost + heuristic]
    I --> F
```
