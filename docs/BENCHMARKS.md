# EDITH local benchmark log

Hardware: NVIDIA GeForce RTX 5060, 8 GB VRAM; approximately 32 GB system RAM. Software: PyTorch 2.14.0 with CUDA 13.0 on Windows, Python 3.13.

## 2026-09-19 — EDITH 200M training smoke

Profile: 200,827,904 parameters, BF16, AdamW, batch size 1, random initialization.

| Sequence | Steps | Peak VRAM | Measured throughput | Loss |
|---:|---:|---:|---:|---:|
| 64 | 1 | 2.02 GiB | 118.7 tokens/s | 10.625 |
| 256 | 1 | 2.02 GiB | 635.5 tokens/s | 10.5625 |

These are startup-dominated smoke measurements, not sustained pretraining benchmarks. Longer runs with real tokenized data, gradient accumulation, checkpointing, and validation are required before estimating completion time.
