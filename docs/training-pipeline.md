# Multi-Model Training Pipeline

## Teacher import

GPT-5.6 Luna Fast is configured as `gpt-5.6-luna-fast-manual` with provider `manual_import`.
Create a JSON document matching `ManualTeacherOutput` and place only authorized,
observable behavior under `training/datasets/manual/`. Hidden chain-of-thought is not
part of the schema and unknown fields are rejected.

Gemma and Qwen are optional offline teacher candidates. The configured Qwen teacher
(`qwen2.5-coder-3b-teacher`) points at the installed local Ollama model but is never
the deployed student. The Gemma teacher entry is disabled until its provider, model,
license, and checksum are explicitly configured. Neither teacher is required by
normal EDITH runtime.

Teacher output remains candidate data. The pipeline executes patches and tests,
performs deterministic secret, injection, and tool checks, requests critic and judge
reviews, and requires human approval before an accepted record can enter a dataset.
Disagreement is marked `uncertain` and sent to the human review queue. Only the
registered student may receive a LoRA or QLoRA adapter.

## Pipeline commands

```powershell
edith-pipeline registry
edith-pipeline demo --approve-synthetic --version v0.1.0
edith-pipeline train-dry-run --version v0.1.0 --adapter coding-v0.1.0
  edith-pipeline evaluate --student edith --task clamp
```

`--approve-synthetic` applies only to the bundled CC0 synthetic fixtures. Normal
imports remain unapproved and enter `data/human-review.jsonl` when model decisions are
otherwise positive.

`edith.training.train_lora` is the guarded execution entry point. It requires an
explicit trainable `training_base_path` or `model_path`, an approved dataset, and
the optional PyTorch/Transformers/PEFT training stack. It refuses to train an Ollama
alias directly. Adapter promotion is separate and requires measurable held-out
improvement and passes every fixture in the evaluated suite (10/10); the previous
adapter remains available for rollback.

EDITH Zero is a separate from-scratch experiment under `src/edith/zero/`. It does
not load Gemma, Qwen, or any other base model. Its initial configuration is a
small 6-layer, 384-hidden-size causal transformer intended for experimentation,
not production assistant quality. Its corpus builder accepts only approved,
observable JSONL records and writes a checksummed manifest.

Local teacher candidates can be generated explicitly, but remain unapproved:

```powershell
edith-pipeline generate-candidates --task subtract --teacher qwen2.5-coder-3b-teacher --output data/teacher-candidates/subtract-qwen.json
```

The first Qwen candidate generated for this workflow was rejected because it did
not provide exact tool arguments or executable test evidence. It was not added to
the EDITH dataset and was not used for training.
