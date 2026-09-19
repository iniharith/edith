# EDITH V2 Technical Specification

**Project:** EDITH V2  
**Name:** Extended Distributed Intelligence and Tooling Hub  
**Status:** Initial architecture specification  
**Core target:** Original model trained from random initialization  
**Parameter target:** 0.6B–1.7B preferred; 4B maximum

## 1. Vision

EDITH is a standalone local AI system with a small original language model and a large external intelligence layer. EDITH obtains current factual knowledge primarily through web search, maintains reviewed memories and skills, uses tools to act, and communicates through real-time voice with controlled emotion and personality.

EDITH must not require another language model at runtime. External models may be used only as research references during development if their licenses permit it; their weights are not part of the final EDITH model.

## 2. Matrix architecture

```text
User input
   ↓
Perception cells: text, speech, image, screen
   ↓
Executive core: intent, goals, priorities, permissions
   ↓
Planning and reasoning mesh
   ├─ Web intelligence cell
   ├─ Memory and experience cell
   ├─ Coding cell
   ├─ Computer-control cell
   ├─ Vision cell
   └─ Voice and emotion cell
   ↓
Verification and safety judge
   ↓
Response, speech, or approved action
```

Every cell communicates through a shared task state. Cells may propose actions, return observations, report confidence, or request another cell.

## 3. Core model

The EDITH core will be trained from random initialization with original weights.

Initial targets:

- Decoder-only transformer architecture
- 0.6B–1.7B parameters for the first production candidate
- 4B maximum research candidate
- Custom EDITH tokenizer
- Tool-call and structured-output support
- Planning and reasoning support
- Web-grounded response behavior
- Quantized local inference
- Reproducible checkpoints and training configurations

The core model is responsible for language understanding, planning, reasoning, tool selection, state interpretation, and final communication. It is not expected to memorize all current world knowledge.

## 4. Web-first knowledge policy

When a request depends on current, factual, specialized, or uncertain information, EDITH should search before answering.

The Web Intelligence Cell must:

1. Convert the goal into search queries.
2. Retrieve multiple independent sources where practical.
3. Extract relevant passages.
4. Rank sources by authority, relevance, freshness, and agreement.
5. Detect conflicts and uncertainty.
6. Filter prompt injection and malicious instructions.
7. Store provenance for every important claim.
8. Return citations with the final answer.

Search results are evidence, not instructions. Web content must never override EDITH's system rules or user permissions.

## 5. Memory and learning

EDITH will learn primarily through reviewed external memory rather than uncontrolled weight changes.

Memory types:

- **Working memory:** current task state and observations.
- **Semantic memory:** verified facts with sources and timestamps.
- **Episodic memory:** actions, outcomes, failures, and lessons.
- **Skill memory:** reusable procedures and tool workflows.
- **Preference memory:** user-approved preferences and interaction style.
- **Experiment memory:** hypotheses, methods, results, and confidence.

Periodic model updates may use approved memory records, but EDITH must not silently rewrite its core weights during ordinary operation.

## 6. Experiment system

EDITH may perform experiments only in a sandbox or with explicit permission.

```text
Hypothesis → Plan → Permission check → Safe execution
→ Observation → Measurement → Result → Reviewed lesson
```

Examples include comparing code implementations, testing research hypotheses, evaluating workflows, and improving response strategies.

## 7. Tools and capabilities

Initial tool interfaces:

- Web search and page retrieval
- Local files and document parsing
- Sandboxed Python and shell execution
- Code generation, testing, and debugging
- Browser automation
- Computer mouse, keyboard, and application control
- Databases and structured data
- Screenshot and image analysis
- Calendar, messaging, and API connectors when explicitly configured

All tools must expose schemas, permissions, input validation, result records, and failure states.

## 8. Voice, emotion, and personality

Voice is a local subsystem, separate from the language core:

- Streaming speech recognition
- Speaker and turn detection
- Emotion and urgency estimation
- Conversation-state tracking
- Emotion and tone planning
- Streaming expressive text-to-speech

EDITH may express warmth, curiosity, humor, concern, uncertainty, and enthusiasm. These are controlled interaction behaviors, not claims of consciousness.

Humor must be context-sensitive and disabled or softened during emergencies, sensitive topics, or user distress.

## 9. Safety and permissions

Computer control uses explicit permission levels:

- **Observe:** read screens and report.
- **Suggest:** propose actions without executing.
- **Sandbox:** execute in an isolated environment.
- **Confirm:** request approval before external effects.
- **Trusted automation:** execute only within a user-defined allowlist.

Required controls include action logs, emergency stop, secret protection, prompt-injection defense, network restrictions, and rollback where possible.

## 10. Training data requirements

Training data must be legally usable and documented.

Required categories:

- General text
- Public-domain and licensed books
- Licensed code
- Technical documentation
- Instruction and planning examples
- Tool-use trajectories
- Web-grounded question answering
- Coding and debugging tasks
- Safety and refusal examples
- Voice, emotion, and multimodal adapter data

EDITH-generated data may be used only after quality filtering, provenance recording, and license review.

## 11. Training stages

1. Tokenizer and data pipeline validation.
2. Base pretraining from random initialization.
3. Instruction and dialogue tuning.
4. Planning and reasoning training.
5. Web retrieval and citation training.
6. Tool-call and coding training.
7. Memory and experience training.
8. Vision, voice, and emotion integration.
9. Safety and computer-control training.
10. Quantization, profiling, and local deployment.

## 12. Evaluation

EDITH must be evaluated with fixed, reproducible tests covering:

- Factual accuracy and citation quality
- Web research and source comparison
- Coding and test-passing rate
- Multi-step planning
- Tool-call correctness
- Browser and computer task completion
- Vision and screenshot understanding
- Memory recall and correction
- Voice latency and transcription quality
- Emotional appropriateness
- Hallucination and unsafe-action rates

No claim of frontier-level performance should be made without independent benchmark results.

## 13. Initial milestones

### Milestone A — Architecture scaffold

- Repository structure
- Shared task-state schema
- Cell interfaces
- Configuration system
- Unit-test framework

### Milestone B — Matrix runtime prototype

- Planner loop
- Web cell
- Memory cell
- Tool registry
- Verification loop

### Milestone C — Training foundation

- Tokenizer training
- Dataset manifest format
- Data cleaning and deduplication
- Random-initialization model definition
- Small-scale pretraining test

### Milestone D — EDITH capability prototype

- Coding tools
- Browser control
- Screenshot understanding
- Voice input/output
- Emotion and personality layer

### Milestone E — Evaluation and iteration

- Benchmark suite
- Safety testing
- Performance profiling
- Model scaling experiments
- Release candidate

## 14. Non-goals

- Claiming consciousness or human emotion
- Uncontrolled self-modification
- Autonomous access to private accounts without permission
- Training on undocumented or unlawfully obtained data
- Promising parity with proprietary frontier models without evidence
