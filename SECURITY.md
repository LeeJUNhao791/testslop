# Security policy

The preview is a local static source reader. It does not import scanned tests, load plugins, call an LLM, send source to a service, execute tests, or rewrite files. Git commands disable external diff and textconv; Git optional locks are disabled so status does not refresh the index. Symlinks and source files over 1 MiB are outside the supported scope and return unable.

Reports include source snippets and paths. Treat reports with the same care as the input source. Source reads are not an atomic filesystem snapshot; reported hashes identify the bytes read.

Report a vulnerability privately through the repository's Security reporting option if available. If it is unavailable, open a minimal issue asking for a private contact without publishing exploit details or sensitive source. No support response time is promised for this preview.
