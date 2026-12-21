# Polar Orca

[<img src="brand/mark.svg" alt="Polar Orca" width="64" height="64">](brand/demo.html)

**Measure what changed.** [Offline demo and usage](brand/demo.html) · `python polar_workflow.py --demo`

<p align="center"><img src="polar-orca-logo.png" alt="Polar Orca logo" width="360"/></p>

**Formerly IRA Dolphine** · **Built by Rajiv Buda** · Base model: **Qwen2.5-3B** (`unsloth/Qwen2.5-3B-Instruct-bnb-4bit`)

> I'm Polar Orca, built by Rajiv Buda to turn knowledge into opportunity, for everyone, everywhere.

## Vision

- **Opportunity for everyone:** make expert-level guidance on careers, business and tech free and easy to reach for anyone, not just people with connections.
- **Bridges between people:** help companies, cultures and teams understand each other, across languages and borders.
- **Honest and humble:** say what it knows, admit what it doesn't, and never make things up.
- **Always learning:** get a little better with every conversation and every training run.
- **Built by one person, for many:** show that one determined person with open tools can create AI that helps people around the world.

## About

A LoRA fine-tune of **Qwen2.5-3B-Instruct** for short, practical advice.

Trained on a free Google Colab T4 with Unsloth, published as a ~120 MB adapter, and written up with the limit in plain sight: one held-out prompt, not a benchmark.

- Case study: https://rajivbuda.com/projects/polar-orca/
- Weights: https://huggingface.co/maxrajiv-buda/polar-orca
- GGUF: https://huggingface.co/maxrajiv-buda/polar-orca-GGUF
- Author: [Rajiv Buda](https://rajivbuda.com)

## What was run

| | |
|---|---|
| Base | Qwen2.5-3B-Instruct (`unsloth/Qwen2.5-3B-Instruct-bnb-4bit`) |
| Method | LoRA via Unsloth, 4-bit NF4 |
| Hardware | Free Colab T4, ~15 GB VRAM |
| Train time | Under 1 minute |
| Compute cost | $0 |
| Weights trained | Under 1% of the base |
| Artifact | ~120 MB adapter, vs a ~2 GB full model |
| Data | A small instruction set, seeded and then reviewed by hand |

## Why these choices

- **Qwen2.5-3B** is small enough to quantize and train on a free T4, and still coherent on short strategic answers.
- **LoRA** keeps the base frozen. The thing you ship is the adapter.
- **Unsloth** is what made the run fit the free tier.
- **4-bit NF4** is a hardware decision so the model loads in 15 GB. It is not a quality claim.

## The check

Prompt, held out of training:

> Give strategic advice for a small fitness studio facing competition from a big gym chain.

The reloaded model answered on-domain: know the local market, offer coaching a chain will not copy, build community a chain cannot match.

That shows the adapter did not only recite the training set. It does **not** show that Polar Orca beats the base model. There is no scored test set and no win-rate. A one-minute LoRA can pick up a voice, and it can also overfit.

## Run one reply

In a CUDA environment with Unsloth installed, run the default held-out example or supply a prompt:

```sh
python polar_orca.py
python polar_orca.py --prompt "How can a small studio retain members?" --max-new-tokens 150
python polar_orca.py --prompt-file prompt.txt
```

The CLI prints only the answer, not the formatted conversation. It uses greedy generation and rejects a request whose prompt plus output budget exceeds the 2048-token context. To use an already downloaded adapter, pass `--local-model DIRECTORY`; the base model can still require download if it is not cached. Running the script does not train or publish anything.

Run the dependency-free interface checks with `python -m unittest discover -s tests -v`. Those use a fake model and are not model-quality or GPU benchmarks.

## What this is next to

[HireOnAI](https://hireonai.in) is the production product: live jobs, an explained match score, a skill-gap coach, and resume tailoring that does not invent experience. Polar Orca is the model-layer experiment beside it.
