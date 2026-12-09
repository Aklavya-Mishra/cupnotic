"""Load KEY=value lines from the repo's .env into os.environ (local runs only).

Values already in the environment win, so GitHub Actions secrets are never overridden.
.env is gitignored: the repo is public. Copy .env.example to .env and fill it in.
"""
import os
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


def load_env(path=ENV_PATH):
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key, val = key.strip().removeprefix("export ").strip(), val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        if key and val and not os.environ.get(key):
            os.environ[key] = val
