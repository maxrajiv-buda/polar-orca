#!/usr/bin/env python3
"""Run one local Polar Orca completion; never train or publish anything."""
import argparse
from pathlib import Path

DEFAULT_MODEL = "maxrajiv-buda/polar-orca"
CONTEXT_LIMIT = 2048
DEFAULT_PROMPT = "Give strategic advice for a small fitness studio facing competition from a big gym chain."


def complete(model, tokenizer, prompt, max_new_tokens):
    """Generate only a reply, bounded by the configured model context."""
    rendered = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}], tokenize=False, add_generation_prompt=True
    )
    # The chat template already supplies the model's special tokens.
    inputs = tokenizer(rendered, return_tensors="pt", add_special_tokens=False)
    prompt_tokens = inputs["input_ids"].shape[-1]
    if prompt_tokens + max_new_tokens > CONTEXT_LIMIT:
        raise ValueError(f"Prompt needs {prompt_tokens} tokens; shorten it or lower --max-new-tokens.")
    inputs = inputs.to(model.get_input_embeddings().weight.device)
    result = model.generate(**inputs, max_new_tokens=max_new_tokens, do_sample=False)
    return tokenizer.decode(result[0, prompt_tokens:], skip_special_tokens=True).strip()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--prompt", help="Prompt text (default: the model-card example)")
    source.add_argument("--prompt-file", type=Path, help="Read a UTF-8 prompt from a local file")
    parser.add_argument("--max-new-tokens", type=int, default=200)
    parser.add_argument("--local-model", type=Path, help="Use an existing local adapter directory")
    args = parser.parse_args(argv)
    if not 1 <= args.max_new_tokens < CONTEXT_LIMIT:
        parser.error(f"--max-new-tokens must be between 1 and {CONTEXT_LIMIT - 1}")
    if args.local_model is not None and not args.local_model.is_dir():
        parser.error("--local-model must be an existing directory")
    try:
        prompt = args.prompt_file.read_text(encoding="utf-8") if args.prompt_file is not None else args.prompt
    except (OSError, UnicodeError):
        parser.error("--prompt-file must be a readable UTF-8 file")
    prompt = DEFAULT_PROMPT if prompt is None else prompt.strip()
    if not prompt:
        parser.error("the prompt cannot be empty")

    try:
        from unsloth import FastLanguageModel
    except ImportError:
        parser.exit(2, "Unsloth is required. Use the CUDA setup described in the README.\n")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(args.local_model) if args.local_model is not None else DEFAULT_MODEL,
        max_seq_length=CONTEXT_LIMIT,
        load_in_4bit=True,
    )
    FastLanguageModel.for_inference(model)
    try:
        answer = complete(model, tokenizer, prompt, args.max_new_tokens)
    except ValueError as error:
        parser.exit(2, f"Cannot generate: {error}\n")
    print(answer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
