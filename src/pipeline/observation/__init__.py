"""Step 2 Observation（策略无关/方向无关的市场观测）。

- 输入：Step 1 raw（klines + derived，经 window_at）；
- 输出：分组 observation JSON（timeframes.micro/macro + levels/positioning/regime + meta/quality）；
- 存储：``observation/<ts>_<key>.json``（独立 artifact；不改旧 feature/read/decision）；见 docs/notes/design-step2-observation.md。
"""
from src.pipeline.observation.builder import build_observation
from src.pipeline.observation.config import (
    SCHEMA_VERSION, load_observation_config, observation_config_hash, observation_version,
)

__all__ = ["build_observation", "SCHEMA_VERSION", "load_observation_config",
           "observation_config_hash", "observation_version"]
