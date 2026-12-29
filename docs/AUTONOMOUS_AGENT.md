# Autonomous Sensory Laptop Agent

## Purpose

This project explores a dedicated laptop agent that combines vision, language,
audio, body-state sensing, and bounded desktop actions. It is not a
self-directed unrestricted controller.

## Current capabilities

Implemented as research scaffolding:

- Screen capture and left-click demonstration recording
- A tiny screen + instruction -> click model
- Timed session arming and process allowlisting
- A foreground-action validation boundary
- Wikimedia Commons manifest discovery
- Default license and restriction filtering
- Immutable SHA-256 asset tracking

Not yet implemented:

- Reliable autonomous desktop control
- Audio or body-state experts
- JEPA/world-model pretraining
- Speech
- Autonomous goal setting
- Network or elevated-administrator access

## Intended architecture

Senses are routed to separate experts:

| Sense | Initial expert | Stage |
|---|---|---|
| Screen | Vision/patch model | Stage 1 |
| Typed text | Language/text model | Stage 1 |
| Microphone | Spectrogram/audio model | Stage 3 |
| Battery, temperature, CPU | Small body-state model | Stage 4 |

Active expert representations feed a shared core. Action heads map core output
to click, keyboard, scroll, and later speech actions.

The longer-term training targets are:

1. Cross-sense and action-conditioned prediction (JEPA/world model)
2. Next-token language prediction
3. Demonstration behavior cloning

These objectives should be evaluated together; language and representation
performance are not sufficient evidence of safe action competence.

## Safety and autonomy boundary

The repository's initial posture is:

- Burner or isolated Windows account
- No personal accounts, passwords, or sensitive files
- No network access unless separately approved
- No administrator or elevated access
- Process allowlist
- Timed sessions
- Immediate stop mechanism
- Screenshots/actions logged for steward review
- Snapshots before sessions
- Sandbox widening only after measured reliability

"Autonomy" means actions within an explicit, reviewed sandbox. It does not mean
credentials, money, system settings, external publication, or unrestricted
network access are available by default.

## Training plan

### Stage A: licensed visual corpus

Start with traceable, appropriately licensed public images and videos.
Wikimedia Commons is the initial source because API records include source,
artist/credit, license, and file metadata.

The pipeline produces a JSONL manifest without downloading. It is
manifest-first:

1. Query discovery.
2. Preserve source URL and license evidence.
3. Human-review the source file page.
4. Check faces, minors, private locations, credentials, and sensitive content.
5. Download only approved records.
6. Hash assets and preserve provenance.
7. Split by source/creator, never random frames within one source.

Never treat API metadata as final legal or policy approval.

### Stage B: desktop demonstrations

Most public media cannot teach synchronized desktop actions. Create local
demonstrations on a controlled burner machine:

- Screenshot at each action
- Goal text
- Normalized action target
- Result screenshot
- Action success/failure
- Application/process context

Start with synthetic and controlled “find and click” tasks, then expand to
short multi-step jobs.

### Stage C: tiny local baseline

Train a few-million-parameter vision/text/click toy model on local hardware.
Record at least 12 demonstrations across at least two separate recorder
sessions. The training script holds out whole sessions and compares against
random clicking; this is only an initial smoke evaluation, not an application-
or layout-generalization result. Only scale after local tooling, data quality,
and stronger evaluation are reliable.

### Stage D: larger runs (future)

Larger multimodal training is not implemented in this starter. Any future
compute beyond local experiments requires a separate steward decision about
hardware, data handling, and cost; no remote compute is provisioned here.

## Dataset status

The corpus is not yet ready for training. The repository should not claim
license suitability based on manifest defaults alone. Downloaded assets require
review and a source/creator split.

## Repository scope

This repository documents a research system under development. It does not
contain a trained, deployable autonomous agent.
