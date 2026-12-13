#!/usr/bin/env python3
import os
import sys
import argparse
import logging

# Setup absolute project paths
PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.utils.json_utils import load_json
from src.utils.evolution_utils import ConfigPatcher, PromptDistiller, is_mutable_key
from src.utils.path_utils import resolve_project_root
from src.utils.logger_utils import setup_logger

def main():
    parser = argparse.ArgumentParser(description="BinaryStar Physical Evolution Synchronizer")
    parser.add_argument("--file", "-f", required=True, help="Path to the validated evolution proposal JSON")
    parser.add_argument("--symbol", type=str, help="Trading symbol for symbol-aware patching")

    args = parser.parse_args()

    # 1. Dynamically resolve project root for testing compatibility
    root = resolve_project_root()

    # 2. Initialize Logging
    setup_logger("PatchRunner")
    logger = logging.getLogger("PatchRunner")

    # 3. Hardcoded Physical Targets
    target_config = "config/strategy_config.yaml"
    config_abs_path = os.path.join(root, target_config)

    # Resolve symbol if provided
    symbol = None
    if args.symbol:
        from src.utils.symbol_utils import resolve_symbol
        symbol = resolve_symbol(args.symbol)

    if not os.path.exists(args.file):
        logger.error(f"proposal JSON not found | file={args.file}")
        sys.exit(1)

    proposal = load_json(args.file)
    logger.info(f"patching | file={os.path.basename(args.file)}")

    # 3. Synchronize Config Patches
    config_patches = proposal.get('config_patch', [])

    if config_patches:
        logger.info(f"patching | changes={len(config_patches)} | target={target_config}")
        for p in config_patches:
            key = p.get('target_key')
            val = p.get('replaced_with')
            t_path = p.get('target_path', "")

            # Safety: never write a key the Evolver is not allowed to touch.
            if not is_mutable_key(key):
                logger.error(f"patch REJECTED | key={key} not in mutable whitelist")
                continue

            if symbol:
                from src.config.symbol_resolver import patch_config
                updates = patch_config(symbol, t_path, key, val)
                if updates > 0:
                    logger.info(f"patch applied | key={key} | symbol={symbol}")
                else:
                    logger.warning(f"patch FAILED | key={key} | symbol={symbol}")
            else:
                updates = ConfigPatcher.apply_patch(config_abs_path, key, val, t_path)
                if updates > 0:
                    logger.info(f"patch applied | key={key} | config={target_config}")
                else:
                    logger.warning(f"patch FAILED | key={key} | config={target_config}")
                
    # 4. Synchronize Semantic Refinements (Prompt Patches)
    semantic_patches = proposal.get('semantic_refinement', [])
    from src.config.prompt_registry import get_prompt_paths
    PROMPT_MAP = {
        k: v for k, v in get_prompt_paths().items()
        if k in ("classifier", "binary_star")
    }
    
    if semantic_patches:
        logger.info(f"applying semantic refinements | count={len(semantic_patches)}")
        for p in semantic_patches:
            module = p.get('target_module', '').lower()
            anchor = p.get('anchor_text')
            logic = p.get('replaced_with')
            
            rel_path = PROMPT_MAP.get(module)
            if not rel_path:
                logger.error(f"patch FAILED | module={module} | reason=unknown")
                continue
                
            abs_path = os.path.join(root, rel_path)
            replacements = PromptDistiller.apply_distillation(abs_path, anchor, logic)
            
            if replacements > 0:
                logger.info(f"prompt patched | replacements={replacements} | path={rel_path}")
            else:
                logger.warning(f"prompt patch FAILED | reason=no_match | path={rel_path}")
                
    logger.info("sync complete")
    print(f"✅ Physical Sync Successful: {os.path.basename(args.file)} has been moved to production.")

if __name__ == "__main__":
    main()
