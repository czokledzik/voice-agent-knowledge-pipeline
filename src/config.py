"""Loads config.yaml + .env and exposes prompt templating helpers."""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = ROOT / "prompts"


def _load_env():
    """Populate os.environ from a local .env file (no external dependency)."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


def load_config() -> dict:
    _load_env()
    config_file = ROOT / "config.yaml"
    if not config_file.exists():
        raise SystemExit(
            "config.yaml not found. Copy config.example.yaml to config.yaml "
            "and adjust it for your company."
        )
    return yaml.safe_load(config_file.read_text(encoding="utf-8"))


def resolve_path(cfg: dict, key: str) -> Path:
    return ROOT / cfg["paths"][key]


def load_handbook(cfg: dict) -> str:
    path = resolve_path(cfg, "handbook")
    if not path.exists():
        raise SystemExit(f"Handbook not found at {path}. See config.example.yaml.")
    return path.read_text(encoding="utf-8")


def load_prompt(name: str, **placeholders) -> str:
    """Load prompts/<name>.md and fill {placeholder} slots.

    Prompts live as plain markdown files so they can be edited without
    touching any code. Only known placeholders are substituted — literal
    braces (e.g. JSON examples inside prompts) are left untouched.
    """
    template = (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")
    for key, value in placeholders.items():
        template = template.replace("{" + key + "}", str(value))
    return template


def prompt_context(cfg: dict) -> dict:
    """Placeholders shared by most prompts."""
    return {
        "company_name": cfg["company"]["name"],
        "domain_description": cfg["company"]["domain_description"].strip(),
        "language_name": cfg["language"]["name"],
        "handbook": load_handbook(cfg),
    }
