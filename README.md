# EDITH V2

EDITH (Extended Distributed Intelligence and Tooling Hub) is a research project for a standalone AI system with:

- An original small language model trained from random initialization
- Web-first knowledge retrieval and source verification
- Persistent memory and experience records
- Coding, browser, and computer-control tools
- Vision, real-time voice, emotion, and personality layers
- A modular Matrix architecture with safety and verification

## Project status

Milestone A architecture scaffold is complete. The repository now contains shared task-state and cell contracts, named Matrix capability cells, tool and permission schemas, reviewed memory records, safety decisions, baseline configuration, and contract tests. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for assumptions and unfinished work.

The deterministic end-to-end prototype is available through `python scripts/edith.py` (or the `edith` project command after installation). It is not a trained language model and does not access external services unless an adapter is explicitly injected.

Run the dependency-free test suite with:

```text
python -m unittest discover -s tests -v
```

## Design principles

1. EDITH has no runtime dependency on another language model.
2. Knowledge is primarily retrieved from the web and verified before use.
3. Learning from experience is stored as reviewed memory and skills.
4. Risky computer actions require explicit permissions.
5. All capabilities are evaluated with reproducible tests.
