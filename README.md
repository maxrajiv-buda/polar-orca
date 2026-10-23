# Polar Orca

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

This repo was renamed from `maxrajiv-buda/polar-orca`; old links redirect here.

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

## Reproduce

```python
from unsloth import FastLanguageModel

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="maxrajiv-buda/polar-orca",
    max_seq_length=2048,
    load_in_4bit=True,
)
FastLanguageModel.for_inference(model)

messages = [{
    "role": "user",
    "content": "Give strategic advice for a small fitness studio facing competition from a big gym chain.",
}]
text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
inputs = tokenizer(text, return_tensors="pt").to("cuda")
out = model.generate(**inputs, max_new_tokens=200)
print(tokenizer.decode(out[0], skip_special_tokens=True))
```

## What this is next to

[HireOnAI](https://hireonai.in) is the production product: live jobs, an explained match score, a skill-gap coach, and resume tailoring that does not invent experience. Polar Orca is the model-layer experiment beside it.
