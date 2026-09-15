# Threat Model

## Protected assets

- Source repositories and documents
- Credentials and personal information
- Local memories and audit records
- Model and dataset provenance
- Integrity of task contracts, policies, tests, and evaluation reports

## Addressed in Phase 1

- Path traversal and symlink escape checks
- Sensitive filename and key-file denial
- Loopback-only default model and API endpoints
- Disabled environment proxy inheritance for model calls
- Exact one-use approval tokens
- Structured tool evidence and truthful exit codes
- Prompt-injection classification for imported teacher data
- Secret and private-home redaction in datasets and audits
- Emergency-stop marker
- Sequential model execution and result caching
- Human approval requirement before dataset acceptance

## Residual risks

- The Windows test evaluator is process-isolated in a temporary directory but is not an
  OS sandbox. Candidate Python can still access the host or network if malicious.
- Workspace build/test commands execute trusted project code with user permissions.
- Repository indexes, interaction history, voice transcripts, and audit files are local
  plaintext. Personal memory and the API token are protected with current-user Windows DPAPI.
- Secret and personal-data detection is heuristic and requires human review.
- API token ACL hardening and rotation are not complete.
- No remote clients, browser automation, microphone, webcam, or screenshot capture are
  enabled in Phase 1.
