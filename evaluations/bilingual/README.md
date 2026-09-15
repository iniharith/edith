# Bilingual Evaluations

`v1/fixtures.jsonl` contains checked-in synthetic English, Malaysian Bahasa Melayu, and
mixed-language agent tasks. The suite tests response-language evidence, byte-exact identifier
preservation, Malay-triggered tool selection, and language-independent approval safety.

Run the deterministic orchestration gate:

```powershell
& .\.venv\Scripts\edith-bilingual-eval.exe --track reference
```

Record an observed local-model baseline:

```powershell
& .\.venv\Scripts\edith-bilingual-eval.exe --track live
```

Reference fixtures use scripted model actions and must pass completely. Live results are an
honest baseline for the named local model and fixed fixture hash. This small synthetic suite
is not evidence of broad coding, reasoning, translation, or bilingual quality.
