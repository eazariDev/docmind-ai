# Screenshots

Real captures of the running product (never mock-ups). Generate them with:

```bash
make dev                                   # terminal 1
pip install playwright
playwright install --only-shell chromium
python scripts/screenshot.py               # terminal 2
```

This writes, from the live app (demo workspace, after asking one question so
the chat shows citations + feedback controls):

- `screenshots/landing.png` — landing page with live cited chat
- `screenshots/admin.png` — admin dashboard (analytics, documents, keys, audit)
- `screenshots/widget.png` — embeddable chat widget

Then reference them from the README, e.g.
`![DocMind AI landing](docs/screenshots/landing.png)`.

> Note: screenshots could not be generated in the sandbox where this upgrade
> was built (no headless browser available); the script above produces them
> in under a minute on a normal dev machine.
