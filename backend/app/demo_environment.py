"""Local, throw-away secrets for an isolated N3XORA demo stack."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

_REQUIRED_KEYS = {
    "DB_PASSWORD",
    "DATABASE_URL",
    "SECRET_KEY",
    "FLOWER_BASIC_AUTH",
    "DEMO_USER_PASSWORD",
}


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def ensure_demo_env_file(
    path: Path,
    *,
    db_user: str = "nexora",
    db_name: str = "nexora",
    demo_uid: int | None = None,
    demo_gid: int | None = None,
) -> bool:
    """Create a private local secrets file once; return True only when created.

    Existing credentials are deliberately preserved so subsequent demo runs can
    continue to log into the already-seeded demo account and PostgreSQL volume.
    An incomplete existing file is treated as an error rather than silently
    replaced, which could lock an existing local demo database out.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        values = _read_env(path)
        missing = _REQUIRED_KEYS.difference(values)
        if missing:
            raise ValueError(
                f"{path} exists but is missing required keys: {', '.join(sorted(missing))}. "
                "Back it up and regenerate it deliberately."
            )
        # Upgrade existing local files without rotating credentials or locking out the DB.
        additions = []
        if "DEMO_UID" not in values:
            additions.append(f"DEMO_UID={os.getuid() if demo_uid is None else demo_uid}\n")
        if "DEMO_GID" not in values:
            additions.append(f"DEMO_GID={os.getgid() if demo_gid is None else demo_gid}\n")
        if additions:
            with path.open("a", encoding="utf-8") as stream:
                stream.writelines(additions)
                stream.flush()
                os.fsync(stream.fileno())
        os.chmod(path, 0o600)
        return False

    db_password = "demo_nexora_" + secrets.token_hex(24)
    jwt_secret = "n3xora-demo-" + secrets.token_hex(32)
    flower_password = "demo:" + secrets.token_hex(18)
    demo_password = "N3XORA-Demo-" + secrets.token_urlsafe(18)
    database_url = f"postgresql://{db_user}:{db_password}@db:5432/{db_name}"
    resolved_uid = os.getuid() if demo_uid is None else demo_uid
    resolved_gid = os.getgid() if demo_gid is None else demo_gid

    payload = (
        "# Generated locally by backend/scripts/prepare_demo_env.py.\n"
        "# Contains throw-away demo credentials; never commit or deploy this file.\n"
        f"DB_PASSWORD={db_password}\n"
        f"DATABASE_URL={database_url}\n"
        f"SECRET_KEY={jwt_secret}\n"
        f"FLOWER_BASIC_AUTH=demo:{flower_password.split(':', 1)[1]}\n"
        f"DEMO_USER_PASSWORD={demo_password}\n"
        f"DEMO_UID={resolved_uid}\n"
        f"DEMO_GID={resolved_gid}\n"
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        try:
            path.unlink(missing_ok=True)
        finally:
            raise
    return True
