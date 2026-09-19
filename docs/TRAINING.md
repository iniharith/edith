# Training plan

Training is deferred until the deterministic Matrix prototype and evaluation baselines are stable. Planned stages are manifest/license review, cleaning, deduplication, custom tokenizer training, random-initialized base pretraining, instruction/planning/tool/coding/safety tuning, adapter integration, checkpoint verification, quantization, and local deployment.

Every dataset must have a source URL, license, content hash, and completed review. Every checkpoint must declare random initialization and hashes for configuration, data manifest, and tokenizer. No external model weights or runtime language-model APIs are permitted.

Hardware requirements are intentionally not finalized: they depend on sequence length, vocabulary, dataset size, precision, batch strategy, and the selected 0.6B–1.7B target. The 4B limit is a hard ceiling, not a current training commitment.

`model.smoke.RandomInitSmokeModel` only validates seeded random initialization and reproducibility with 16 toy weights. It is not EDITH's production model and must not be described as one.

The first real profile is `edith-200m`: 12 layers, hidden size 1024, 16 query heads, 4 key/value heads, and SwiGLU width 2816. Use `python -m scripts.benchmark_training --profile edith-200m --steps 1 --sequence-length 64` for a bounded CUDA smoke benchmark. This command does not start corpus pretraining.

Development pipeline:

```powershell
python -m scripts.prepare_local_corpus
python -m scripts.train_edith_tokenizer outputs/dev-corpus.txt --output outputs/edith-tokenizer.json
python -m scripts.build_token_shards --corpus outputs/dev-corpus.txt --tokenizer outputs/edith-tokenizer.json
python -m scripts.pretrain --shards outputs/shards/shards.json --steps 2 --sequence-length 128
python -m scripts.pretrain --shards outputs/shards/shards.json --steps 2 --sequence-length 128 --resume
```

The repository documentation corpus is only a pipeline validation dataset; it is far too small for useful language pretraining.

For the first external development corpus, run `python -m scripts.fetch_wikitext2`. WikiText-2 is recorded as CC BY-SA with source URL, archive SHA-256, and an attribution/share-alike review note. It is useful for pipeline validation but remains far too small to fully train the 200M model.

Generate locally from a checkpoint with `python -m scripts.generate --checkpoint outputs/wikitext2-200m.pt --tokenizer outputs/wikitext2-tokenizer.json --prompt "EDITH"`. Early checkpoints will produce incoherent text; generation is a mechanical validation until training loss and independent evaluations improve substantially.
