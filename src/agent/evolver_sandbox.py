import logging
import os
import copy
from typing import Dict, Any, List, Optional
from src.agent.binary_star_orchestrator import BinaryStarOrchestrator
from src.analyzer.audit_controller import AuditController
from src.utils.evolution_utils import PromptDistiller
from src.utils.fitness_evaluator import FitnessEvaluator
from src.utils.pipeline_utils import read_prompt_template
from src.utils.path_utils import resolve_project_root

logger = logging.getLogger("EvolverSandbox")

class EvolverSandbox:
    """
    The 'Shadow Duelist' environment.
    Runs a parallel history recording against a proposed evolution patch.
    """
    def __init__(self, api_key: str, data_root: str, config_dict: Dict[str, Any]):
        self.api_key = api_key
        self.data_root = data_root
        self.config_dict = config_dict

        # Shared Darwinian fitness evaluator
        self.evaluator = FitnessEvaluator(config_dict=config_dict)

        # Initialize the official Audit Controller for high-fidelity replay analysis
        self.audit_controller = AuditController(
            config_dict=config_dict,
            data_root=data_root,
            logger=logger
        )

    def replay_audit_with_patch(
        self,
        audit_report: Dict[str, Any],
        config_patch: Optional[List[Dict[str, Any]]] = None,
        instruction_patch: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Replays a historical failure case with new logic.

        Args:
            audit_report: The original audit session report.
            config_patch: Potential strategy_config.yaml overrides.
            instruction_patch: Potential instruction text overrides.
        """
        observation = audit_report.get('session', {}).get('observation', {})
        symbol = observation.get('symbol', 'UNKNOWN')
        obs_ts = observation.get("observed_at", "")
        if not obs_ts:
            raise ValueError("Sandbox: observation is missing 'observed_at' timestamp.")
        session_id = f"{symbol}_{obs_ts}"

        logger.info(f"replaying session | id={session_id}")

        # 1. Prepare Proposed Configuration (Baseline + Patch) - DEEP COPY for In-Memory Isolation
        baseline_config = audit_report.get('session', {}).get('metadata', {}).get('config_snapshot', {}) or {}
        proposed_config = copy.deepcopy(baseline_config)

        if config_patch:
            # Apply patches if available
            for patch in config_patch:
                target = patch.get('target_key')
                value = patch.get('replaced_with')
                t_path = patch.get('target_path', '') # Standard Evolver schema: "path.to.parent"

                if target is not None:
                    # Traverse to the target dictionary if target_path is provided
                    curr = proposed_config
                    path_valid = True
                    if t_path:
                        keys = t_path.split('.')
                        for k in keys:
                            if k not in curr or not isinstance(curr[k], dict):
                                logger.warning(f"skipping patch — path node '{k}' not found in {t_path}")
                                path_valid = False
                                break
                            curr = curr[k]

                    if path_valid:
                        if target in curr:
                            # Direct match
                            curr[target] = value
                        else:
                            # Fallback: search one level into sub-groups
                            found = False
                            for child_key, child_val in curr.items():
                                if isinstance(child_val, dict) and target in child_val:
                                    child_val[target] = value
                                    found = True
                                    break
                            if not found:
                                # Truly new key — add at this level
                                curr[target] = value
                        logger.info(f"applied config patch | key={t_path + '.' if t_path else ''}{target} | value={value}")

        # 2. Prepare Proposed Instructions (Baseline + Patch) - IN-MEMORY ONLY
        instruction_overrides = {}
        if instruction_patch:
            logger.info("distilling instruction refinements in-memory")
            # We need to load the current templates to apply patches to them
            from src.config.prompt_registry import get_prompt_paths
            prompt_paths = {
                k: v for k, v in get_prompt_paths().items()
                if k in ("classifier", "binary_star")
            }

            for agent_name, rel_path in prompt_paths.items():
                abs_path = os.path.join(resolve_project_root(), rel_path)
                try:
                    baseline_text = read_prompt_template(abs_path)
                    # Filter refinements for this specific agent
                    agent_refinements = [p for p in instruction_patch if p.get('target_module', '').lower() == agent_name]

                    if agent_refinements:
                        patched_text = PromptDistiller.apply_batch_distillation(baseline_text, agent_refinements)
                        instruction_overrides[agent_name] = patched_text
                        logger.info(f"applied {len(agent_refinements)} refinements | agent={agent_name}")
                except Exception as e:
                    logger.warning(f"could not load baseline | agent={agent_name} | path={abs_path} | error={e}")

        # 3. Instantiate Orchestrator (Injected with Proposed Logic)
        orchestrator = BinaryStarOrchestrator(
            config_dict=proposed_config,
            api_key=self.api_key,
            data_root=self.data_root,
            symbol=symbol,
            instruction_overrides=instruction_overrides
        )

        # 4. Replay Decision Flow
        new_session = orchestrator.execute_flow(observation, symbol)

        # 5. Run Formal Audit Flow (High-Fidelity Replay Analysis)
        # Directly anchor to the historical T1 timestamp (Assume presence per protocol hardening)
        from datetime import datetime
        metadata = audit_report.get('metadata', {})
        audit_at = metadata.get("audit_at", "")
        if not audit_at:
            raise ValueError("Sandbox: audit report is missing 'metadata.audit_at' timestamp.")
        historical_t1 = datetime.fromisoformat(audit_at.replace('Z', '+00:00'))
        logger.info(f"anchoring audit to historical T1: {historical_t1.isoformat()}")

        # We use force=True to bypass maturity since we are replaying a historical session
        audit_bundle = self.audit_controller.audit_session_data(
            session=new_session,
            force=True,
            end_time=historical_t1
        )

        # Return the standardized Audit Bundle (Directly following schema)
        return audit_bundle

    def run_batch_validation(
        self,
        audit_reports: List[Dict[str, Any]],
        config_patch: Optional[List[Dict[str, Any]]] = None,
        instruction_patch: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Executes a regression sweep across ALL provided audit reports.
        Uses the shared FitnessEvaluator for Darwinian comparison.
        """
        accepted_cases = []
        rejected_cases = []
        unknown_cases = []
        consecutive_failures = 0  # Track new-strategy SL_HIT/NEITHER streaks
        old_consecutive_failures = 0  # Track original-strategy streaks (symmetric)
        total = len(audit_reports)

        logger.info(f"batch validation | total={total} cases")

        for idx, report in enumerate(audit_reports):
            observation = report.get('session', {}).get('observation', {})
            symbol = observation.get('symbol', 'UNKNOWN')
            obs_ts = observation.get("observed_at", "N/A")
            session_id = f"{symbol}_{obs_ts}"

            logger.info(f"case {idx+1}/{total} | session={session_id}")

            try:
                # 1. Execute Shadow Replay
                new_audit_report = self.replay_audit_with_patch(report, config_patch, instruction_patch)

                # 2. Forensic Comparison (Delegated to shared evaluator)
                old_outcome = report.get('market_outcome', {})
                new_outcome = new_audit_report.get('market_outcome', {})

                # Pass consecutive failures for sequence-dependent penalty (symmetric)
                if self.evaluator.is_superior(old_outcome, new_outcome,
                                               consecutive_failures=consecutive_failures,
                                               old_consecutive_failures=old_consecutive_failures):
                    accepted_cases.append(new_audit_report)
                else:
                    rejected_cases.append(new_audit_report)

                # Update consecutive failure counters for next iteration
                new_res = str(new_outcome.get('tp_sl_result', 'N/A')).upper()
                if new_res in ("SL_HIT", "NEITHER"):
                    consecutive_failures += 1
                elif new_res == "TP_HIT":
                    consecutive_failures = 0
                # NEUTRAL and N/A leave the counter unchanged

                old_res = str(old_outcome.get('tp_sl_result', 'N/A')).upper()
                if old_res in ("SL_HIT", "NEITHER"):
                    old_consecutive_failures += 1
                elif old_res == "TP_HIT":
                    old_consecutive_failures = 0

            except Exception as e:
                logger.error(f"fatal error validating case | session={session_id} | error={e}", exc_info=True)
                # Keep track of failed replays as stubs to maintain schema consistency
                unknown_cases.append({
                    "session": report.get('session'),
                    "market_outcome": None,
                    "metadata": None
                })

        # Simple Majority Rule: New DNA must improve more cases than it breaks
        is_accepted = len(accepted_cases) > len(rejected_cases)

        return {
            "is_accepted": is_accepted,
            "accepted_cases": accepted_cases,
            "rejected_cases": rejected_cases,
            "unknown_cases": unknown_cases
        }
