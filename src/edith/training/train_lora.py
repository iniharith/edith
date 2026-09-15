"""Guarded entry point for the optional EDITH LoRA/QLoRA trainer.

The checked-in application does not bundle heavyweight training dependencies or model
weights. This command validates all gates first and refuses to run when the selected
student is only an Ollama alias.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from edith.training.action_data import action_conversation, mask_final_action
from edith.training.registry import ModelEntry, ModelRegistry, ModelRole


def reserve_training_output(output_dir: Path) -> None:
    """Never mix checkpoints or overwrite an evaluated adapter, even on a retry."""
    try:
        output_dir.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise ValueError(
            "Training output already exists. Choose a new adapter directory; "
            "existing adapters and interrupted runs are preserved."
        ) from exc


def _run_huggingface_training(
    base_dir: Path,
    dataset_dir: Path,
    output_dir: Path,
    method: str,
    model_loader: str,
    sequence_length: int,
    batch_size: int,
    gradient_accumulation: int,
    gradient_checkpointing: bool,
    epochs: int,
    learning_rate: float,
    seed: int = 1001,
) -> dict[str, object]:
    reserve_training_output(output_dir)
    started_at = datetime.now(UTC).isoformat()
    dataset_sha256 = hashlib.sha256((dataset_dir / "train.jsonl").read_bytes()).hexdigest()
    import random

    import numpy as np
    import torch
    from datasets import load_dataset  # type: ignore[import-untyped]
    from peft import LoraConfig, get_peft_model
    from transformers import (
        AutoProcessor,
        AutoTokenizer,
        DataCollatorForSeq2Seq,
        Trainer,
        TrainingArguments,
    )

    if model_loader == "multimodal":
        from transformers import AutoModelForMultimodalLM

        processor = AutoProcessor.from_pretrained(  # type: ignore[no-untyped-call]
            str(base_dir), local_files_only=True
        )
        tokenizer = processor.tokenizer
        model_class: Any = AutoModelForMultimodalLM
    else:
        tokenizer = AutoTokenizer.from_pretrained(str(base_dir), local_files_only=True)
        from transformers import AutoModelForCausalLM

        model_class = AutoModelForCausalLM
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    model_kwargs: dict[str, object] = {"local_files_only": True}
    if method == "qlora":
        from transformers import BitsAndBytesConfig

        model_kwargs["quantization_config"] = BitsAndBytesConfig(  # type: ignore[no-untyped-call]
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype="float16",
            llm_int8_enable_fp32_cpu_offload=True,
        )
        model_kwargs["device_map"] = "auto"
        model_kwargs["max_memory"] = {0: "3400MiB", "cpu": "12GiB"}
    if model_loader == "multimodal" and os.getenv("EDITH_GEMMA_DEVICE") == "hybrid":
        from edith.model import Gemma4LocalModelClient

        model, processor = Gemma4LocalModelClient(base_dir)._load()
        tokenizer = processor.tokenizer
    else:
        model = model_class.from_pretrained(str(base_dir), **model_kwargs)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    if gradient_checkpointing:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    target_modules: list[str] | str = ["q_proj", "k_proj", "v_proj", "o_proj"]
    if model_loader == "multimodal":
        # Restrict adapters to the language decoder; multimodal towers use custom layers.
        target_modules = r".*language_model\.layers\.\d+\.self_attn\.(q_proj|k_proj|v_proj|o_proj)$"
    model = get_peft_model(
        model,
        LoraConfig(
            r=8,
            lora_alpha=16,
            lora_dropout=0.05,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=target_modules,
        ),
    )
    if os.getenv("EDITH_GEMMA_DEVICE") == "hybrid":
        cast(Any, model).hf_device_map = {
            "": "cuda:0", "model.language_model.embed_tokens_per_layer": "cpu"
        }
    dataset = load_dataset(
        "json",
        data_files={"train": str(dataset_dir / "train.jsonl")},
        split="train",
    )

    def tokenize(example: dict[str, object]) -> dict[str, object]:
        messages = action_conversation(example)
        prompt_messages = messages[:-1]
        if model_loader == "multimodal":
            text = processor.apply_chat_template(messages, tokenize=False, enable_thinking=False)
            prompt_text = processor.apply_chat_template(
                prompt_messages,
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
        else:
            text = tokenizer.apply_chat_template(messages, tokenize=False)
            prompt_text = tokenizer.apply_chat_template(
                prompt_messages, tokenize=False, add_generation_prompt=True
            )
        encoded = tokenizer(
            text, truncation=True, max_length=sequence_length, add_special_tokens=False
        )
        prompt_ids = tokenizer(
            prompt_text, truncation=True, max_length=sequence_length, add_special_tokens=False
        )["input_ids"]
        encoded["labels"] = mask_final_action(list(encoded["input_ids"]), list(prompt_ids))
        return cast(dict[str, object], encoded)

    tokenized = dataset.map(tokenize, remove_columns=dataset.column_names)
    collator = DataCollatorForSeq2Seq(tokenizer, label_pad_token_id=-100)

    def collate_actions(features: list[dict[str, Any]]) -> dict[str, Any]:
        import torch

        batch = dict(collator(features))
        if model_loader == "multimodal":
            # Vocabulary logits for masked context waste VRAM. Keep only positions
            # that predict supervised action tokens; preserve the exact causal shift.
            labels = batch["labels"]
            positions = torch.where((labels[:, 1:] != -100).any(dim=0))[0]
            batch["logits_to_keep"] = positions
            batch["shift_labels"] = labels[:, positions + 1]
        return batch

    args = TrainingArguments(
        output_dir=str(output_dir),
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=gradient_accumulation,
        num_train_epochs=epochs,
        learning_rate=learning_rate,
        gradient_checkpointing=gradient_checkpointing,
        save_strategy="epoch",
        logging_steps=1,
        report_to=[],
        remove_unused_columns=False,
        optim="adamw_torch",
        seed=seed,
        data_seed=seed,
    )
    training_result = Trainer(
        model=model,
        args=args,
        train_dataset=tokenized,
        data_collator=collate_actions,
    ).train()
    output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(output_dir))
    tokenizer.save_pretrained(str(output_dir))
    receipt = {
        "schema_version": 1,
        "started_at": started_at,
        "finished_at": datetime.now(UTC).isoformat(),
        "base_path": str(base_dir.resolve()),
        "dataset_path": str(dataset_dir.resolve()),
        "dataset_sha256": dataset_sha256,
        "adapter_sha256": hashlib.sha256(
            (output_dir / "adapter_model.safetensors").read_bytes()
        ).hexdigest(),
        "optimizer_steps": training_result.global_step,
        "training_loss": training_result.training_loss,
        "metrics": training_result.metrics,
        "recipe": {
            "method": method,
            "sequence_length": sequence_length,
            "batch_size": batch_size,
            "gradient_accumulation": gradient_accumulation,
            "gradient_checkpointing": gradient_checkpointing,
            "epochs": epochs,
            "learning_rate": learning_rate,
            "seed": seed,
        },
        "evaluation_status": "not_evaluated",
    }
    (output_dir / "training-receipt.json").write_text(
        json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8"
    )
    return {"trained": True, "method": method, "base": str(base_dir), "adapter": str(output_dir)}


def _missing_dependencies(method: str) -> list[str]:
    required = ["torch", "transformers", "peft", "datasets"]
    if method == "qlora":
        required.append("bitsandbytes")
    return [name for name in required if importlib.util.find_spec(name) is None]


def validate_training_request(
    student_name: str, dataset_dir: Path, method: str, registry_path: Path
) -> tuple[ModelEntry, dict[str, object]]:
    registry = ModelRegistry.load(registry_path)
    student = registry.get(student_name)
    if student.role != ModelRole.STUDENT:
        raise ValueError("Only the registered EDITH student may be fine-tuned")
    if method not in {"lora", "qlora"}:
        raise ValueError("Training method must be lora or qlora")
    manifest_path = dataset_dir / "manifest.json"
    if not manifest_path.exists():
        raise ValueError("Dataset manifest is missing")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        not manifest.get("human_approval_required")
        or manifest.get("counts", {}).get("train", 0) < 1
    ):
        raise ValueError("Training requires human-approved training data")
    base_path = str(student.configuration.get("training_base_path", student.model_path))
    if not base_path:
        raise ValueError(
            "Student has no training_base_path/model_path; an Ollama alias cannot be "
            "trained directly"
        )
    base_dir = Path(base_path)
    if not base_dir.is_absolute():
        base_dir = registry_path.resolve().parents[1] / base_dir
    if not base_dir.is_dir() or not (base_dir / "config.json").exists():
        raise ValueError(f"Trainable base checkpoint is missing or incomplete: {base_dir}")
    missing = _missing_dependencies(method)
    if missing:
        raise ValueError("Missing training dependencies: " + ", ".join(missing))
    return student, manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Train an approved EDITH LoRA/QLoRA adapter")
    parser.add_argument("--student", required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--method", choices=("lora", "qlora"), default="qlora")
    parser.add_argument("--sequence-length", type=int, default=1024)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--gradient-accumulation", type=int, default=16)
    parser.add_argument("--gradient-checkpointing", action="store_true")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=1001)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument(
        "--registry",
        type=Path,
        default=Path(__file__).resolve().parents[3] / "models" / "registry.toml",
    )
    args = parser.parse_args()
    try:
        student, manifest = validate_training_request(
            args.student, args.dataset, args.method, args.registry
        )
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"trained": False, "error": str(exc)}, indent=2))
        return 2
    base_dir = Path(str(student.configuration.get("training_base_path", student.model_path)))
    if not base_dir.is_absolute():
        base_dir = args.registry.resolve().parents[1] / base_dir
    try:
        result = _run_huggingface_training(
            base_dir,
            args.dataset,
            args.output,
            args.method,
            str(student.configuration.get("model_loader", "causal_lm")),
            args.sequence_length,
            args.batch_size,
            args.gradient_accumulation,
            args.gradient_checkpointing,
            max(1, args.epochs),
            args.learning_rate,
            args.seed,
        )
    except (OSError, RuntimeError, ValueError, ImportError, KeyError) as exc:
        result = {"trained": False, "error": str(exc)}
    result.update({"adapter": args.adapter, "student": args.student, "dataset_manifest": manifest})
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("trained") else 2


if __name__ == "__main__":
    raise SystemExit(main())
