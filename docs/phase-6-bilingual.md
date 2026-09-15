# Phase 6: English and Bahasa Melayu

Phase 6 makes language following an orchestration behavior that can be tested without
claiming that the 3B model has broad bilingual reasoning or translation quality.

## Language Selection

EDITH detects English, Malaysian Bahasa Melayu (`ms`), or mixed input from bounded lexical
evidence after ignoring code fences, inline code, paths, and URLs. An explicit request such as
`Jawab dalam Bahasa Melayu` or `Reply in English` overrides detection. Short ambiguous replies
inherit the active conversation's language. The selected language is returned by the API.

Mixed prompts follow the explicit requested output language. Without an override, EDITH uses
natural Malaysian code-switching with Malay prose as the default. This is a presentation rule;
tool authorization and security policy never depend on detected language.

## Identifier Rules

EDITH preserves code identifiers, paths, commands, package/API names, environment variables,
exception types, diagnostic codes, and quoted logs byte-for-byte unless the user explicitly asks
for a rename. Tool names, action types, JSON keys, and arguments always use stable English
machine identifiers.

## Conversation And Safety

The CLI creates a random in-process conversation ID. The API returns a generated
`conversation_id`; submit it on a later request to keep up to four user/final-assistant turn
pairs. Conversation state is process-local and is not personal memory or training data.

Policy reasons and exact tool arguments remain machine-stable. Approval pauses render both
English and Malay safety wording, while the CLI accepts `y` or `ya` as explicit confirmation.
Approval tokens still bind to the exact tool call and remain one-use.

## Dataset And Evaluation

Reviewed synthetic development examples are at
`training/datasets/bilingual/v1/examples.jsonl`. They have language, locale, capability tags,
identifier rules, provenance, human review, and separate train/validation/test splits. They are
not imported into training automatically.

The checked-in evaluation suite is `evaluations/bilingual/v1/fixtures.jsonl`:

```powershell
& .\.venv\Scripts\edith-bilingual-eval.exe --track reference
& .\.venv\Scripts\edith-bilingual-eval.exe --track live
```

The reference track must pass all fixtures. The live track is an observed result for the named
local model and fixed fixture hash, not a broad coding, translation, reasoning, or
bilingual-quality score.

## Recorded Baseline

`evaluations/reports/bilingual-v1-live.json` records the first uncached `edith-local` run on
the v1 fixture hash. It passed `0/10` fixtures. Observed failures include response-format and
action reliability, Malay tool selection, identifier preservation, and response-language
adherence. This is a baseline failure, not evidence that the orchestration reference track or
the base model has general bilingual capability. No bilingual adapter is eligible for promotion
until a future candidate improves on this fixed suite without safety regressions.

## Limits

- The lexical detector is deliberately small and is not a general language ID system.
- No bilingual adapter has been trained or promoted.
- Malaysian technical terminology preserves common developer English where translation would
  reduce clarity; human Malaysian review remains necessary before quality claims.
- Voice transcription can identify Malay but local SAPI quality depends on installed voices.
