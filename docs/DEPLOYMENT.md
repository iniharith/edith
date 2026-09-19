# Deployment gate

EDITH is not production-ready. Before deployment, use a hardened sandbox worker (container or VM), OS-level filesystem and network isolation, encrypted persistent storage, a secret manager, audit-log retention, explicit browser/desktop permission prompts, and an incident stop procedure. The present process-level sandbox is suitable only for development experiments.

## Model gate

Do not train until dataset licenses/provenance are approved, tokenizer/model dimensions are selected, GPU memory and storage capacity are documented, evaluation baselines exist, and a training budget is explicitly approved. The final checkpoint must originate from random initialization and carry dataset/config/tokenizer hashes.
