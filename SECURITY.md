# Security Policy

## Reporting a Vulnerability
If you discover a security vulnerability in Ki Business Daily, please report it responsibly by emailing **`daily@kibusiness.co`** with a clear description and reproduction steps. Please do not open a public GitHub issue for unpatched security vulnerabilities.

## Security Architecture Highlights
- **Zero-Secrets Policy:** No credentials, API keys, or `.env` files are stored in Git.
- **Parameterized SQL:** All SQLite queries use parameterized placeholders (`?`).
- **Headers & Framing:** `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Cache-Control: no-store` on authenticated API endpoints, and strict `frame-ancestors` / CORS rules.
- **AI Input Boundaries:** RSS summaries are treated as untrusted text and sanitized before HTML/JSON output.
