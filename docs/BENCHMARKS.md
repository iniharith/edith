# EDITH local benchmark log

Hardware: NVIDIA GeForce RTX 5060, 8 GB VRAM; approximately 32 GB system RAM. Software: PyTorch 2.14.0 with CUDA 13.0 on Windows, Python 3.13.

## 2026-09-19 — EDITH 200M training smoke

Profile: 200,827,904 parameters, BF16, AdamW, batch size 1, random initialization.

| Sequence | Steps | Peak VRAM | Measured throughput | Loss |
|---:|---:|---:|---:|---:|
| 64 | 1 | 2.02 GiB | 118.7 tokens/s | 10.625 |
| 256 | 1 | 2.02 GiB | 635.5 tokens/s | 10.5625 |

These are startup-dominated smoke measurements, not sustained pretraining benchmarks. Longer runs with real tokenized data, gradient accumulation, checkpointing, and validation are required before estimating completion time.

## 2026-09-19 — end-to-end development pretraining

The repository documentation produced 13 cleaned, provenance-recorded development records. A custom BPE tokenizer was trained from that corpus, followed by two BF16 CUDA optimization steps at sequence length 128. The resulting random-initialized 200M checkpoint is approximately 402 MB and is stored locally under ignored `outputs/`. Losses were 10.5 and 10.625; this validates the pipeline only and is not evidence of learning from such a tiny run.

## 2026-09-19 — checkpoint resume validation

A full checkpoint containing model state, AdamW optimizer state, RNG state, completed step, and corpus/tokenizer hashes was saved after one step and loaded in a separate process. Training resumed successfully to step two. Validation loss changed from 10.375 to 9.875 and development-corpus perplexity from 32,048 to 19,438. The corpus is intentionally tiny, so these values verify mechanics rather than generalization.

## 2026-09-19 — memory-mapped token shards

The same development corpus was converted into deterministic `uint32` train and validation shards and consumed through NumPy memory maps. A complete 200M training and validation step succeeded without loading the corpus text or token array into Python memory. An initial unsigned-index incompatibility was detected and fixed by converting sampled batches to `torch.long`.

## 2026-09-19 — WikiText-2 development run

The Salesforce WikiText-2 raw dataset was downloaded from its maintained repository with CC BY-SA 3.0/GFDL provenance and per-source SHA-256 hashes. A new EDITH tokenizer produced 2,198,278 training tokens and 115,698 validation tokens. Ten 200M-model BF16 steps at sequence length 256 reduced sampled training loss from 10.6875 to 8.3125; validation loss was 8.6875 (perplexity 5,928). This short run demonstrates learning on real data but is not a trained release model.

Training resumed with sequence length 128 and memory-conservative AdamW/gradient clipping (`foreach=False`) to step 30. Validation loss reached 8.5625 (perplexity 5,232). Subsequent processes encountered Windows/WDDM CUDA allocation instability while many desktop GPU applications were active; the step-30 checkpoint remained intact. Long unattended runs should use WSL2/Linux or a dedicated session with GPU-heavy desktop applications closed.

Local generation was also validated. Because CUDA multinomial allocation failed under WDDM, model logits remain GPU-accelerated while top-k sampling runs on CPU. The 30-step model remains linguistically incoherent, as expected at this training stage.
