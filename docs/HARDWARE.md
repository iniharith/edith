# Hardware profile and training implications

Detected development host (2026-09-19): NVIDIA GeForce RTX 5060 with 8 GB VRAM and approximately 32 GB system RAM. This is suitable for tokenizer training, data-pipeline validation, tiny architecture smoke tests, quantized inference experiments, and limited adapter work. It is not sufficient for efficient full pretraining of the preferred 0.6B–1.7B model without aggressive offloading and impractical runtimes.

Production pretraining requires a separately approved multi-GPU or rented accelerator plan, dataset storage sizing, checkpoint storage, mixed-precision strategy, and measured throughput/cost estimates. No production pretraining should begin automatically on this host.
