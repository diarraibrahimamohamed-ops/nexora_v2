#!/usr/bin/env python3
"""Prepare the private, ignored secrets file for the local demo stack."""

from pathlib import Path

from app.demo_environment import ensure_demo_env_file


def main() -> int:
    repo_root = Path(__file__).resolve().parents[2]
    target = repo_root / ".env.demo.local"
    created = ensure_demo_env_file(target)
    if created:
        print(f"Created private demo secrets file: {target}")
    else:
        print(f"Reusing existing private demo secrets file: {target}")
    print("Credentials are stored locally with mode 0600; no secret values were printed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
