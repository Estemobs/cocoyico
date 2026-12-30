# Contributing

Thank you for helping with Cocoyico!

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python cocoyico.py
```

## Checks before a PR

```bash
pytest -q
python -m compileall -q .
```

## Pull requests

1. Describe the problem you solved and test the bot in a Discord test server.
2. Keep the PR small and focused.
3. Reference the related issue in the description.

## License

This project is under the MIT license.
