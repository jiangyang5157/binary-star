"""Single source of truth for prompt module paths.

Prompt file locations live in ``config/global_config.yaml``:

    llm.agents.session.role_prompt:  config/prompts/classifier.md
    llm.agents.evolver.role_prompt:  config/prompts/evolver.md
    binary_star.system_instruction:  config/prompts/binary_star.md

Any code that needs to read or patch a prompt file must resolve it through this
module instead of hardcoding ``config/prompts/*.md``.
"""
from __future__ import annotations

from typing import Any

from src.utils.pipeline_utils import load_global_config

# module name -> path of keys into global_config.yaml
_MODULE_KEYS: dict[str, tuple[str, ...]] = {
    "classifier": ("llm", "agents", "session", "role_prompt"),
    "evolver": ("llm", "agents", "evolver", "role_prompt"),
    "binary_star": ("binary_star", "system_instruction"),
}


def _dig(cfg: dict[str, Any], keys: tuple[str, ...]) -> str | None:
    node: Any = cfg
    for key in keys:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node if isinstance(node, str) and node else None


def get_prompt_paths() -> dict[str, str]:
    """Return ``{module_name: relative_path}`` for every configured prompt."""
    cfg = load_global_config()
    return {
        module: path
        for module, keys in _MODULE_KEYS.items()
        if (path := _dig(cfg, keys)) is not None
    }


def get_prompt_path(module: str) -> str | None:
    """Return the relative path for one prompt module (or ``None``)."""
    return get_prompt_paths().get(module)
