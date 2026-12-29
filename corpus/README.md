# Licensed media corpus

The default corpus target is Wikimedia Commons discovery, because records are
traceable and the API exposes license metadata. Google/YouTube result pages are
not a substitute for source/license evidence.

## First milestone

Discover a small manifest (nothing is downloaded):

```powershell
python -m sensory_agent.corpus discover "keyboard desktop" --media image --limit 100 --output data/corpus/manifest.jsonl
```

Review every record, especially `license_decision`, `license_url`, artist/credit,
and `allowed_default`. Download only after review:

```powershell
python -m sensory_agent.corpus download --manifest data/corpus/manifest.jsonl --assets data/corpus/assets
python -m sensory_agent.corpus probe --assets data/corpus/assets
```

The downloader is fail-soft and excludes default-license records that are
noncommercial, derivatives-prohibited, or do not match the default allowlist.
A license API value is evidence, not a substitute for reviewing the file page
and any current source terms.

The repository does not currently ship downloaded corpus assets or the
generated manifest. An expanded local manifest can contain 100+ records across
focused queries; deduplicate by Commons title and add `review_status` before
considering download or training.

## Review split

Create train/validation/test by source and creator, never by random frames from
the same source. Keep private faces, minors, credentials, and identifiable
personal locations out of the corpus. Record `review_status` explicitly before
training.

# Sensory Laptop Mind

A staged implementation of the "Sensory-expert laptop mind" design. The first
milestone is screen + instruction -> click on this Windows laptop.

## Local experimentation

This starter supports local recording and small experiments. Hardware needs
depend on the experiment; larger training runs are outside the current workflow.

## Safety model

This project intentionally does not grant unrestricted control. Model actions
remain disabled until the steward runs `arm-agent`, chooses an allowlist and
confirmed session duration, and each session uses a stop hotkey
(Control+Shift+Escape). Network and elevation are opt-in and not enabled by
this repository.

## Setup

Use Python 3.13 or, for better package compatibility, Python 3.12.

```powershell
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -e .
```

PyTorch CUDA support is separate from the package requirements:

```powershell
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
python -c "import torch; print(torch.__version__, torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)"
```

## First-stage workflow

1. `python -m sensory_agent.recorder --output data/demos --goal "open the target"`
2. Record several short sessions (screenshots are captured on click).
3. `python -m sensory_agent.train_stage1 --data data/demos --epochs 10`
4. Inspect held-out success in the generated report.

The recorder records only demonstrations initiated locally. The controller
module validates actions before an OS action is sent.
