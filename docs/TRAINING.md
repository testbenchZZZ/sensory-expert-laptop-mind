# Training data and evaluation

## Minimum data sources

### 1. Public/appropriately licensed visual media

Initial source:

- Wikimedia Commons images
- Wikimedia Commons videos
- Public-domain and clearly permissive collections

Discovery metadata should include:

- Source URL and page URL
- Creator/artist
- Credit
- License name and URL
- Download URL
- MIME/type and dimensions
- Query provenance
- Asset SHA-256
- Review status

Google image/Photos result pages are discovery aids, not licenses or provenance.
YouTube should not be scraped as a first corpus step. A future YouTube workflow
must use approved sources, preserve provenance, and respect platform/API terms.

### 2. Desktop demonstrations

Public media is not enough for an agent that acts on a desktop. Controlled
burner-machine demonstrations are necessary:

- A short goal
- A start screenshot
- One or more actions
- An outcome screenshot
- Success label
- Sanitized process/window context

Record only content created for this project or explicitly permitted for use.

## Initial corpus targets

These are milestones, not minimum guarantees:

| Phase | Target |
|---|---|
| Provenance smoke test | 100–500 reviewed sources |
| Visual pretraining pilot | 10k–50k assets |
| Temporal pilot | 5k–20k short licensed clips |
| Desktop stage 1 | 1k–5k synthetic/controlled demonstrations |
| Multi-step pilot | 500–2k demonstrations |

Dataset quality and source diversity are more important than raw asset count.

## Split policy

- Split by source/creator/video before frame-level split
- Keep near-duplicates across split boundaries
- Use distinct recording sessions for desktop held-out tests
- Use distinct applications/screens for stronger desktop generalization tests
- Do not report random frame splits as generalization evidence

The recorder assigns each run a `session_id`. Training requires this field and
holds out complete sessions; older manifests without it must be re-recorded
rather than silently falling back to a sample-level split.

## Evaluation gates

Stage 1 should not advance unless:

- Held-out-screen performance clearly exceeds random
- Performance is reported across new layouts/applications
- Private/sensitive content checks pass
- Action logging is complete
- Stop and session-expiry behavior are validated
- The steward reviews failure cases

## Action model

The current `TinyScreenClickModel` is only a local toy baseline. Stage 1
training groups demonstrations by recorder session so samples from one session
cannot be split between training and evaluation. Use several sessions and
different applications/layouts for a stronger evaluation; a session holdout
alone is not evidence of capability, safety, or generalization.
