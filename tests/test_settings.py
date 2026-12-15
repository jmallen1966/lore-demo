"""The settings list is true in both directions: every name app/shared/config.py reads is documented in the app section
of .env.example, and nothing documented there is unread. The prototype's section is its own."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read_in_config() -> set[str]:
    return set(re.findall(r'"(LORE_[A-Z0-9_]+)"', (ROOT / "app/shared/config.py").read_text()))


def _documented_for_the_app() -> set[str]:
    text = (ROOT / ".env.example").read_text()
    app_section = text.split("===== The app =====", 1)[1].split("===== The prototype", 1)[0]
    return set(re.findall(r"^(LORE_[A-Z0-9_]+)=", app_section, re.M))


def test_every_setting_the_app_reads_is_documented_and_nothing_documented_is_unread():
    read, documented = _read_in_config(), _documented_for_the_app()
    assert read - documented == set(), f"read by the app, not in .env.example: {sorted(read - documented)}"
    assert documented - read == set(), f"in .env.example's app section, read by nothing: {sorted(documented - read)}"


def test_the_environment_defaults_to_production():
    import importlib
    import os
    saved = os.environ.pop("LORE_ENV", None)
    try:
        from app.shared import config
        importlib.reload(config)
        assert config.environment() == "production"
    finally:
        if saved is not None:
            os.environ["LORE_ENV"] = saved
        importlib.reload(config)
