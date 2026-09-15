# EDITH Security Policy

EDITH is offline-first and binds its API to loopback only. Report security defects
privately to the local owner before sharing logs or examples.

## Trust boundary

- Model output, retrieved memory, documents, images, speech, and webpages are untrusted.
- Approved workspaces are data boundaries, not OS sandboxes.
- Running repository tests executes repository code with the current Windows account.
- Remote model endpoints are disabled unless offline mode is disabled and remote models
  are explicitly allowed.
- GPT-5.6 Luna Fast is a manual teacher-data source, never a runtime dependency.

## Never include

Do not place credentials, tokens, private keys, personal data, raw recordings, private
repositories, or private conversations in training datasets. The scanner is a defense
in depth mechanism and does not replace human review.

## Emergency stop

Authenticated clients can activate `POST /v1/emergency-stop`. While the marker exists,
new agent work is cancelled. Use `DELETE /v1/emergency-stop` to clear it locally.
