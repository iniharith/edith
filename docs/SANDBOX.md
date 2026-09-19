# Sandbox boundary

`edith.tools.sandbox` is a conservative process-level boundary for development. It uses `shell=False`, an executable allowlist, a dedicated working directory, a scrubbed environment, and a timeout. It does not provide OS-level isolation, network namespace isolation, filesystem ACLs, or a security guarantee. Production coding/computer tools must run inside a separate container, VM, or equivalent hardened worker before untrusted code is enabled.
