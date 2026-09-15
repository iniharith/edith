from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import Any, cast

from edith.model.client import LocalModelClient, ModelError
from edith.model.lease import ModelLease


class Gemma4LocalModelClient(LocalModelClient):
    """Offline Gemma 4 E2B client with an optional local PEFT adapter."""

    def __init__(self, base_path: Path, adapter_path: Path | None = None) -> None:
        super().__init__(
            "",
            "edith",
            api_key="",
            temperature=0.0,
            max_tokens=max(32, int(os.getenv("EDITH_GEMMA_MAX_TOKENS", "256"))),
        )
        self.base_path = base_path.resolve()
        self.adapter_path = adapter_path.resolve() if adapter_path else None
        self.device_mode = os.getenv("EDITH_GEMMA_DEVICE", "cpu")
        if self.device_mode not in {"cpu", "auto", "hybrid"}:
            raise ValueError("EDITH_GEMMA_DEVICE must be cpu, auto, or hybrid")
        self._model: Any = None
        self._processor: Any = None
        self._inference_lock = threading.Lock()
        self.runtime_phase = "idle"

    def warm(self) -> None:
        """Load weights before the first user turn, without generating text."""
        with self._inference_lock:
            if self._model is None:
                self.runtime_phase = "loading"
                self._load()
            self.runtime_phase = "idle"

    def _load(self) -> tuple[Any, Any]:
        if self._model is not None and self._processor is not None:
            return self._model, self._processor
        if not (self.base_path / "config.json").is_file():
            raise ModelError(f"Gemma 4 checkpoint is missing: {self.base_path}")
        lease = ModelLease(self.base_path)
        lease.acquire()
        try:
            import torch
            from peft import PeftModel
            from safetensors import safe_open
            from transformers import (
                AutoConfig,
                AutoModelForMultimodalLM,
                AutoProcessor,
                BitsAndBytesConfig,
                Gemma4ForConditionalGeneration,
                GenerationConfig,
            )

            processor = AutoProcessor.from_pretrained(  # type: ignore[no-untyped-call]
                str(self.base_path), local_files_only=True
            )
            device_map: Any = {"": "cpu"}
            if self.device_mode == "auto":
                device_map = "auto"
            elif self.device_mode == "hybrid":
                # Keep the large per-layer lookup table on CPU without meta offload:
                # Gemma also accesses embedding weights directly outside forward hooks.
                device_map = {"": 0, "model.language_model.embed_tokens_per_layer": "cpu"}
            with ExitStack() as stack:
                weight_args: dict[str, Any] = {}
                if os.name == "nt":
                    # Windows torch mmap storage slicing can crash natively. pread
                    # materializes one tensor at a time without mapping the 10 GB file.
                    weights = stack.enter_context(
                        safe_open(
                            str(self.base_path / "model.safetensors"),
                            framework="pt",
                            device="cpu",
                            backend="pread",
                        )
                    )
                    weight_args = {
                        "config": AutoConfig.from_pretrained(
                            str(self.base_path), local_files_only=True
                        ),
                        "state_dict": {key: weights.get_slice(key) for key in weights.keys()},  # noqa: SIM118
                    }
                model_class: Any = (
                    Gemma4ForConditionalGeneration if weight_args else AutoModelForMultimodalLM
                )
                model = model_class.from_pretrained(
                    None if weight_args else str(self.base_path),
                    **weight_args,
                    local_files_only=True,
                    quantization_config=BitsAndBytesConfig(  # type: ignore[no-untyped-call]
                        load_in_4bit=True,
                        bnb_4bit_quant_type="nf4",
                        bnb_4bit_compute_dtype=(
                            torch.float16 if self.device_mode != "cpu" else torch.float32
                        ),
                        llm_int8_enable_fp32_cpu_offload=self.device_mode != "cpu",
                    ),
                    device_map=device_map,
                    **(
                        {"max_memory": {0: "3000MiB", "cpu": "7GiB"}, "dtype": torch.float16}
                        if self.device_mode != "cpu"
                        else {}
                    ),
                )
            if self.device_mode == "hybrid":
                from accelerate.hooks import remove_hook_from_module  # type: ignore[import-untyped]

                if not torch.cuda.is_available():
                    raise ModelError("Hybrid placement requires CUDA")
                lookup = model.model.language_model.embed_tokens_per_layer
                # Accelerate remembers the pre-dispatch device as CUDA. Detaching
                # normally restores the huge table there. Restore it directly to CPU.
                hook = getattr(lookup, "_hf_hook", None)
                for item in getattr(hook, "hooks", (hook,)):
                    if item is not None and hasattr(item, "original_devices"):
                        item.original_devices = {
                            name: torch.device("cpu") for name in item.original_devices
                        }
                remove_hook_from_module(lookup)
                lookup.to("cpu")
                lookup.register_forward_pre_hook(lambda module, args: (args[0].to("cpu"),))
                lookup.register_forward_hook(lambda module, args, output: output.to("cuda:0"))
                # Placement is explicit; PEFT must not redispatch the CPU lookup table.
                if hasattr(model, "hf_device_map"):
                    del model.hf_device_map
            model.generation_config = GenerationConfig.from_pretrained(
                str(self.base_path), local_files_only=True
            )
            if self.adapter_path is not None:
                if not (self.adapter_path / "adapter_config.json").is_file():
                    raise ModelError(f"Gemma 4 adapter is missing: {self.adapter_path}")
                model = PeftModel.from_pretrained(
                    model, str(self.adapter_path), local_files_only=True
                )
            model.eval()
            model._edith_memory_lease = lease
            self._model = model
            self._processor = processor
            return model, processor
        except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
            raise ModelError(f"Gemma 4 checkpoint could not be loaded: {exc}") from exc
        finally:
            if self._model is None:
                lease.close()

    @staticmethod
    def _messages(messages: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        normalized: list[dict[str, Any]] = []
        for message in messages:
            content = message.get("content", "")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            elif isinstance(content, list):
                content = [
                    {"type": "image", "url": item["image_url"]["url"]}
                    if item.get("type") == "image_url"
                    else item
                    for item in content
                ]
            normalized.append({"role": message.get("role", "user"), "content": content})
        return normalized

    async def complete(self, messages: Sequence[dict[str, Any]]) -> str:
        return await asyncio.to_thread(self._complete_locked, messages)

    def _complete_locked(self, messages: Sequence[dict[str, Any]]) -> str:
        with self._inference_lock:
            self.runtime_phase = "loading" if self._model is None else "thinking"
            try:
                result = self._complete_sync(messages)
                self.runtime_phase = "idle"
                return result
            except Exception:
                self.runtime_phase = "error"
                raise

    def _complete_sync(self, messages: Sequence[dict[str, Any]]) -> str:
        try:
            import torch

            model, processor = self._load()
            self.runtime_phase = "thinking"
            inputs = processor.apply_chat_template(
                self._messages(messages),
                tokenize=True,
                return_dict=True,
                return_tensors="pt",
                add_generation_prompt=True,
                enable_thinking=False,
            ).to("cpu" if model.device.type == "meta" else model.device)
            with torch.no_grad():
                outputs = model.generate(**inputs, max_new_tokens=self.max_tokens, do_sample=False)
            input_length = inputs["input_ids"].shape[-1]
            response = cast(
                str, processor.decode(outputs[0][input_length:], skip_special_tokens=True)
            )
            if len(response) > 200_000:
                raise ModelError("Gemma 4 response exceeded the 200 KB limit")
            return response
        except ModelError:
            raise
        except (ImportError, OSError, RuntimeError, ValueError, KeyError) as exc:
            raise ModelError(f"Gemma 4 inference failed: {exc}") from exc

    async def health(self) -> bool:
        return (self.base_path / "config.json").is_file() and (
            self.adapter_path is None or (self.adapter_path / "adapter_config.json").is_file()
        )
