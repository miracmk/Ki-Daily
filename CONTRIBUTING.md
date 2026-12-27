# Contributing to Ki Business Daily

Thank you for contributing to **Ki Business Daily**, a non-profit open-source customizable news aggregator!

## Ways to Contribute
1. **Add or Fix RSS Sources (`pipeline/sources.py`)**
   - Entries must be `(Display Name, URL)` tuples in `FEEDS` or `TOPIC_FEEDS`.
   - Verify the feed returns HTTP 200 and valid RSS/Atom entries with `KiDailyBot/1.0`.
2. **Add Free / Open-Weight AI Providers (`pipeline/llm_router.py`)**
   - Prefer OpenAI-compatible endpoints or open-weight models.
   - Respect rate limits (`429 Retry-After`) and never log API keys.
3. **Improve Accessibility, UI/UX, or Tests**
   - Follow semantic HTML, WCAG 2.2 AA contrast, and CSS custom properties.
   - Add unit tests under `pipeline/tests/`.

## Running Tests Locally
```bash
python3 -m py_compile pipeline/*.py generator/*.py
python3 -m unittest discover -s pipeline/tests -v
```

## Pull Request Checklist
- No secrets, `.env` files, `.db` files, or personal IDs in the diff.
- Existing tests pass and new behavior is covered by tests.
- Changes adhere to [CODE_OF_CONDUCT.md](./CODE_OF_CONDUCT.md).
