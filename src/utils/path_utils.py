import os
from pathlib import Path

def resolve_project_root() -> str:
    """
    Dynamically finds the project root by searching for common markers:
    - .git directory
    - src directory
    - config/strategy_config.yaml
    
    Starts from the current file's directory and traverses upward.
    """
    search_path = os.path.abspath(os.path.dirname(__file__))
    
    while search_path != os.path.dirname(search_path):  # Stop at filesystem root
        markers = [
            os.path.join(search_path, ".git"),
            os.path.join(search_path, "src"),
            os.path.join(search_path, "config", "strategy_config.yaml")
        ]
        
        if any(os.path.exists(marker) for marker in markers):
            return search_path
            
        search_path = os.path.dirname(search_path)
    
    # Fallback to current working directory if no markers are found
    return os.getcwd()
# Alias for backward compatibility
find_project_root = resolve_project_root


def setup_project_path() -> str:
    """Ensure the project root is on sys.path (for standalone run_*.py scripts).

    Uses resolve_project_root() to find the root via marker files (.git, src/,
    config/strategy_config.yaml) and prepends it to sys.path if not already there.

    Returns the project root path.
    """
    import sys
    root = resolve_project_root()
    if root not in sys.path:
        sys.path.insert(0, root)
    return root


def data_root() -> Path:
    """数据根（绝对路径）：DATA_ROOT > legacy BINARY_STAR_DATA_ROOT > system.yaml data.root > data。"""
    import os

    import yaml

    from src.utils.env_switch import env_data_root

    root = Path(resolve_project_root())
    rel = env_data_root()
    if not rel:
        try:
            cfg = yaml.safe_load((root / "config" / "system.yaml").read_text(encoding="utf-8")) or {}
            rel = (cfg.get("data") or {}).get("root") or "data"
        except Exception:
            rel = "data"
    path = Path(rel)
    return path if path.is_absolute() else root / path


def data_root_rel() -> str:
    """数据根相对项目根的路径（展示 / pipeline data_root 参数用）。"""
    root = Path(resolve_project_root()).resolve()
    target = Path(data_root()).resolve()
    try:
        return str(target.relative_to(root))
    except ValueError:
        return str(target)
