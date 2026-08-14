from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class ConfigNotFoundError(FileNotFoundError):
    """Raised when no config.yaml file is found on disk."""


@dataclass
class LLMConfig:
    """Settings for the optional OpenAI-compatible intent-classification model."""

    provider: str = ""
    model: str = ""
    api_key: str = ""
    base_url: str = ""

    def to_dict(self) -> dict[str, str]:
        """Return the fields as a plain dict."""
        return {
            "provider": self.provider,
            "model": self.model,
            "api_key": self.api_key,
            "base_url": self.base_url,
        }


@dataclass
class Config:
    """Application configuration loaded from config.yaml."""

    app_aliases: dict[str, str] = field(default_factory=dict)
    index_folders: list[str] = field(default_factory=list)
    llm: LLMConfig = field(default_factory=LLMConfig)
    hotkey: str = ""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Config":
        """Build a Config from a raw YAML mapping, applying defaults for gaps."""
        llm_data = data.get("llm") or {}
        return cls(
            app_aliases=data.get("app_aliases") or {},
            index_folders=data.get("index_folders") or [],
            llm=LLMConfig(**llm_data),
            hotkey=data.get("hotkey") or "",
        )


def load_config(path: str | Path | None = None) -> Config:
    """Load configuration from disk.

    When `path` is given it is used verbatim; otherwise the file is looked up
    in the current working directory and then the project root. Raises
    ConfigNotFoundError (pointing at config.example.yaml) if the file is
    missing. Returns a Config instance on success.
    """
    if path:
        config_path = Path(path)
    else:
        config_path = Path.cwd() / "config.yaml"
        if not config_path.is_file():
            config_path = PROJECT_ROOT / "config.yaml"
    if not config_path.is_file():
        raise ConfigNotFoundError(
            f"Missing config file: {config_path}.\n"
            "Copy config.example.yaml to config.yaml and fill in your settings."
        )
    with config_path.open("r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    return Config.from_dict(raw)