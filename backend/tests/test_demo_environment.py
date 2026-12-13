import stat

import pytest

from app.demo_environment import ensure_demo_env_file


def _parse_env(path):
    values = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def test_demo_env_generation_is_private_marked_and_idempotent(tmp_path):
    path = tmp_path / ".env.demo.local"

    assert ensure_demo_env_file(path) is True
    first = path.read_text(encoding="utf-8")
    values = _parse_env(path)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert values["SECRET_KEY"].startswith("n3xora-demo-")
    assert values["DB_PASSWORD"].startswith("demo_nexora_")
    assert values["DATABASE_URL"] == (
        "postgresql://nexora:" + values["DB_PASSWORD"] + "@db:5432/nexora"
    )
    assert values["FLOWER_BASIC_AUTH"].startswith("demo:")
    assert values["DEMO_USER_PASSWORD"].startswith("N3XORA-Demo-")
    assert values["DEMO_UID"].isdigit()
    assert values["DEMO_GID"].isdigit()

    assert ensure_demo_env_file(path) is False
    assert path.read_text(encoding="utf-8") == first


def test_existing_incomplete_demo_env_is_not_silently_overwritten(tmp_path):
    path = tmp_path / ".env.demo.local"
    path.write_text("SECRET_KEY=only-one-key\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required keys"):
        ensure_demo_env_file(path)

    assert path.read_text(encoding="utf-8") == "SECRET_KEY=only-one-key\n"
