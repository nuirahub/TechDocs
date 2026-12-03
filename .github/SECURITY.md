# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in TechDocs (code, Docker image, or CI workflows):

1. **Do not** open a public GitHub issue.
2. Report it privately via [GitHub Security Advisories](https://github.com/nuirahub/TechDocs/security/advisories/new) or contact the maintainer ([@nuirahub](https://github.com/nuirahub)) privately.
3. Include steps to reproduce and the affected component, and allow time for a fix before public disclosure.

## Security Model

### Public demo (`techdocs demo`)
- **Read-only:** `POST /api/documents` is refused with `403`. No user-supplied files are accepted or written to disk.
- **No API keys or outbound LLM calls:** Answers are replayed from `recordings/`; no credentials are present in the container and no model calls are made at run time.
- **No local paths exposed:** File paths on disk are excluded from API responses and OpenAPI/MCP schemas; failing status checks report only the error type.
- **Container hardening:** The Docker image runs as a non-root system user (`techdocs`), prepares all data at build time, and binds to `127.0.0.1` by default in `docker-compose.yml`.

### Full version (local / self-hosted)
- **Upload checks:** `POST /api/documents` enforces a 20 MB limit (`413`), verifies the `%PDF-` header (`415`), and strips client directory components from filenames before writing under `data/uploads/`.
- **Secrets:** Only `GEMINI_API_KEY` is used, and only when explicitly running with `--llm gemini`. Keep it in a local `.env` file (ignored by git; see `.env.example`) and never commit credentials.
- **No built-in authentication:** The full HTTP API is intended for local or trusted-network use. Place it behind authentication, TLS, and rate limiting if exposed beyond localhost.

### CI workflows (`.github/workflows/ci.yml`)
- Runs with minimal token permissions (`contents: read`).
- Uses **no repository secrets**: Python tests, offline evaluations, web lint/tests/build, and the Docker smoke test all run without API keys or external LLM calls.
