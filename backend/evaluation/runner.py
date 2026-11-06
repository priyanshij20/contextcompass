from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from app.models import AppState, ContextItem, ContextStatus, Dependency, DriftEvent
from app.sessions import engine_metadata
from app.storage import timestamp
from .schema import DATASET, load_scenarios
from .scoring import score, summarize


def predict(scenario, intelligence) -> dict:
    result = {"id": scenario.id, "errors": [], "stages": {}, "extraction": [], "drift": [], "dependencies": []}

    def stage(name, callback):
        started = perf_counter()
        try:
            return callback()
        except Exception as exc:
            result["errors"].append({"stage": name, "type": type(exc).__name__})
            return None
        finally:
            result["stages"][name] = {"duration_ms": (perf_counter() - started) * 1000}

    extracted = stage("extraction", lambda: intelligence.extractor.extract(
        scenario.source, scenario.history, scenario.context))
    if extracted is not None:
        result["extraction"] = extracted.model_dump(mode="json")["items"]
        detected = stage("drift", lambda: intelligence.drift_detector.detect(
            scenario.source, extracted.items, scenario.context))
        if detected is not None:
            result["drift"] = [p.context_id for p in detected.proposals]
            result["drift_analysis"] = detected.model_dump(mode="json")
    else:
        result["errors"].append({"stage": "drift", "type": "SkippedAfterExtractionFailure"})
    state = AppState(messages=scenario.history, context=scenario.context, dependencies=scenario.dependencies)
    traced = stage("dependencies", lambda: intelligence.dependency_tracer.trace(scenario.trace_target, state))
    if traced is not None:
        result["dependencies"] = [d.context_id for d in traced]
        result["dependency_analysis"] = [d.model_dump(mode="json") for d in traced]
    if scenario.repair:
        # Isolate repair quality using an accepted GOLD update. This is not an
        # end-to-end claim that the model detected the right change itself.
        state = state.model_copy(deep=True)
        old = next(c for c in state.context if c.id == scenario.expected_drift[0])
        old.status = ContextStatus.superseded
        state.messages.append(scenario.source)
        state.context.append(ContextItem(id="gold_revision", kind=old.kind,
            statement=scenario.repair.updated_statement, source_turn=scenario.source.turn,
            origin=old.origin))
        state.drift_events.append(DriftEvent(id="gold_change", context_id=old.id,
            old_statement=old.statement, proposed_statement=scenario.repair.updated_statement,
            trigger_turn=scenario.source.turn, trigger_text=scenario.source.text, status="accepted"))
        selected = Dependency(id="gold_selected", context_id=old.id, message_id=scenario.trace_target.id,
                              label="Selected synthetic output", rationale="Uses the changed premise.")
        text = stage("repair", lambda: intelligence.assistant.repair(state, selected))
        result["repair"] = text or ""
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate, replay, or explicitly run the synthetic benchmark.")
    parser.add_argument("--mode", choices=["validate", "replay", "live"], default="validate")
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--allow-network", action="store_true")
    parser.add_argument("--scenario", action="append", help="Limit a run to selected scenario IDs")
    args = parser.parse_args(argv)
    cases = load_scenarios(args.dataset)
    if args.scenario:
        unknown = set(args.scenario) - {s.id for s in cases}
        if unknown:
            parser.error("Unknown scenario IDs: " + ", ".join(sorted(unknown)))
        cases = [s for s in cases if s.id in args.scenario]
    digest = hashlib.sha256(args.dataset.read_bytes()).hexdigest()
    if args.mode == "validate":
        report = {"format_version": 1, "mode": "validate", "scenarios": len(cases), "dataset_sha256": digest,
                  "domains": sorted({s.domain for s in cases}), "network_used": False}
    else:
        metadata = {}
        if args.mode == "live":
            if not args.allow_network:
                parser.error("Live inference requires --allow-network; validate and replay never call a provider.")
            if args.env_file:
                from dotenv import load_dotenv
                load_dotenv(args.env_file, override=True)
            from app.config import create_engine
            engine = create_engine()
            if engine.intelligence is None:
                parser.error("Live evaluation requires CONTEXTCOMPASS_ENGINE=llm")
            metadata = engine_metadata(engine)
            try:
                predictions = []
                for index, case in enumerate(cases, start=1):
                    print(f"[{index}/{len(cases)}] {case.id}", flush=True)
                    predictions.append(predict(case, engine.intelligence))
            finally:
                engine.intelligence.extractor.llm.client.close()
        else:
            if args.predictions is None:
                parser.error("Replay requires --predictions with saved predictions")
            saved = json.loads(args.predictions.read_text())
            if saved.get("dataset_sha256") != digest:
                parser.error("Prediction report belongs to a different dataset version")
            predictions = saved["predictions"]
            metadata = saved.get("metadata", {})
        by_id = {p["id"]: p for p in predictions}
        if len(by_id) != len(predictions) or not {s.id for s in cases} <= by_id.keys():
            parser.error("Predictions have duplicate IDs or are missing selected scenarios")
        results = [score(case, by_id[case.id]) for case in cases]
        report = {"format_version": 1, "mode": args.mode, "created_at": timestamp(), "dataset_sha256": digest,
                  "metadata": metadata, "summary": summarize(results), "results": results,
                  "predictions": [by_id[s.id] for s in cases],
                  "rubric": "Lexical concept matching and ID-based component scoring; manual semantic review required."}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report.get("summary", report), indent=2))
    return report
