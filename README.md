# Sensory Laptop Mind

A staged implementation of the "Sensory-expert laptop mind" design. The first
milestone is screen + instruction -> click on this Windows laptop.

## Local experimentation

This starter supports local recording and small experiments. Hardware needs
depend on the experiment; larger training runs are outside the current workflow.

## Safety model

Model actions remain disabled until the steward arms a timed, allowlisted
session and every widening of the sandbox is explicitly approved.

## Setup

Use Python 3.13 or, for better package compatibility, Python 3.12.

```powershell
python -m pip install -e .
```

Install the optional training dependency for local CPU experiments:

```powershell
python -m pip install -e ".[training]"
```

For CUDA training, install a PyTorch build matching the installed NVIDIA driver
and CUDA runtime using the official PyTorch instructions. The example below is
for CUDA 12.8:

```powershell
python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

## Workflows

- Desktop recorder: `python -m sensory_agent.recorder --output data/demos --goal "open the target"`
- Stage 1 training: `python -m sensory_agent.train_stage1 --data data/demos --epochs 10 --checkpoint artifacts/stage1_tiny.pt`
- Safety arming: `python -m sensory_agent.safety --minutes 15 --allowlist notepad.exe`
- Licensed corpus: see [corpus/README.md](corpus/README.md).

The recorder and controller are research scaffolds, not trained autonomous
agents. Record at least 12 demonstrations across two or more recorder sessions
before training; the held-out evaluation separates sessions but does not prove
generalization to new applications or layouts. Training saves a checkpoint and
prints metrics; it does not produce a separate report. The corpus workflow is
manifest-first and excludes default licenses that prohibit noncommercial use
or derivatives.

Run the local tests with `python -m unittest discover -s tests -v`.

## VideoCUA import

Install the optional video and Hugging Face dependencies, then import selected
application archives:

```powershell
python -m pip install -e ".[video]"
python -m sensory_agent.videocua --apps 7-Zip draw.io --output data/videocua --max-tasks 50
python -m sensory_agent.train_stage1 --data data/videocua --epochs 10
```

VideoCUA is the [ServiceNow VideoCUA dataset](https://huggingface.co/datasets/ServiceNow/VideoCUA)
and is released under the MIT license. The importer treats action timestamps as
seconds; a sample click at 5.748 seconds falls within its 18.7667-second
metadata duration (30 fps). It validates video duration against metadata and
skips clicks outside the video. Downloaded archives, extracted tasks, frames,
and manifests are kept under the ignored `data/` directory.
