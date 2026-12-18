#!/usr/bin/env python3
"""Step 1 冻结入口：raw QA + dataset manifest（只读数据根；不写 raw）。

等价：``python3 -m src.pipeline.data_qa --root backtest --out docs/notes/data-v1-manifest.json``
"""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.pipeline.data_qa import _cli  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(_cli())
