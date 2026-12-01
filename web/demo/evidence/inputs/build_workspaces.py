#!/usr/bin/env python3
"""Publish the measured evidence as three fresh, independently stored demos."""

from datetime import datetime, timezone
import hashlib
import json
import shutil
import sqlite3
from pathlib import Path
import zipfile


WORK = Path(__file__).resolve().parent
MASTER = WORK.parents[1]
EVIDENCE = WORK / "evidence"
PUBLIC = MASTER / "web" / "demo" / "evidence"
PREFIX = "/demo/evidence/"


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def read(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def path_for(name):
    return str(EVIDENCE / name)


def url(name):
    return PREFIX + name


def attachment(name, mime, title=None):
    artifact = EVIDENCE / name
    return {"id": name.replace("/", "-").replace(".", "-"), "name": title or artifact.name,
            "mime": mime, "size": artifact.stat().st_size, "url": url(name)}


def metric(label, value, unit="", direction="up"):
    return {"label": label, "value": value, "unit": unit, "direction": direction, "trend": []}


def accuracy_metric(label, value):
    return metric(label, round(value * 100, 2), "%")


def field(kind, label, value):
    return {"kind": kind, "label": label, "value": value}


def card(card_id, role, title, body, x, y, observed_at, artifact=None, **extra):
    node = {
        "id": card_id, "type": "card", "role": role, "title": title, "body": body,
        "change_summary": body,
        "x": x, "y": y, "width": 340, "height": 270, "size": "compact",
        "status": "complete", "revision": 1, "group_id": None, "host_id": "local-mac",
        "presentation": "summary", "metrics": [], "fields": [], "attachments": [], "links": [],
        "comments": [], "tags": [], "paths": [], "observed_at": observed_at,
        "agent_activity": {"state": "idle", "observed_at": observed_at},
    }
    if artifact:
        node["paths"] = [{"label": "Stored on this Mac", "value": path_for(artifact)}]
    node.update(extra)
    return node


def edge(source, target, label, relation="input", source_side="right", target_side="left"):
    return {"id": source + "--" + target, "source": source, "target": target,
            "label": label, "relation": relation, "proposed": False,
            "source_anchor": {"side": source_side, "offset": 0.5},
            "target_anchor": {"side": target_side, "offset": 0.5}}


def table(columns, rows, source):
    return {"columns": [{"key": key, "label": label, "kind": kind} for key, label, kind in columns],
            "rows": rows, "source_path": path_for(source), "source_url": url(source)}


def local_resource():
    host = read("host-observation.json")
    return {
        "id": "local-mac", "name": "This Mac", "kind": "Measured CPU execution",
        "connection": "connected", "address": "127.0.0.1", "location": "This Mac",
        "cpu_percent": host["cpu_percent"], "cpu_logical": host["cpu_logical"],
        "memory_used_gb": round(host["memory_used_gb"], 3),
        "memory_total_gb": host["memory_total_gb"],
        "observed_at": host["observed_at"],
        "allocation": "CPU execution with one numerical worker",
        "observation_scope": "System CPU and RAM sampled after the evidence computation",
        "source_url": url("host-observation.json"),
    }


def project(project_id, name, kind, description):
    return {
        "id": project_id, "name": name, "kind": kind, "description": description,
        "demo": True, "demo_revision": 3,
        "settings": {"language": "English", "reduce_motion": False},
        "viewport": {"x": 35, "y": 55, "zoom": 0.86},
        "nodes": [], "edges": [], "groups": [], "questions": [], "resources": [local_resource()],
        "revision": 1, "updated_at": now(), "initial_events": [],
        "evidence": {"source_url": url("provenance.json"), "path": path_for("provenance.json"),
                     "execution": "Completed local measurements", "playback": "Recorded frames only"},
    }


def image_card(card_id, title, body, x, y, observed_at, filename, **extra):
    image = attachment(filename, "image/png")
    return card(card_id, "figure", title, body, x, y, observed_at, filename,
                width=720, height=550, presentation="image", attachments=[image],
                primary_attachment_id=image["id"], preview_url=image["url"], **extra)


def finalize(state):
    for node in state["nodes"]:
        state["initial_events"].append({
            "entity_id": node["id"], "kind": "node.update", "actor": "agent",
            "summary": node["title"], "created_at": node["observed_at"],
            "payload": {"node_ids": [node["id"]], "data": {
                "id": node["id"], "status": node["status"], "body": node["body"],
                "change_summary": node["change_summary"],
                "metrics": node["metrics"], "observed_at": node["observed_at"],
            }},
        })
    for question in state["questions"]:
        question["created_at"] = now()
        question["status"] = "open"
        question["answer"] = None
        state["initial_events"].append({
            "entity_id": question["id"], "kind": "question.create", "actor": "agent",
            "summary": "Asked about " + question["topic"].lower(), "created_at": question["created_at"],
            "payload": {"node_ids": [question["node_id"]], "data": question.copy()},
        })
    state["initial_events"].sort(key=lambda item: item["created_at"])
    state["last_agent_update"] = state["updated_at"]
    return state


def research_project():
    dataset = read("dataset.json")
    summary = read("research-summary.json")
    runs = read("research-runs.json")
    continuation = read("checkpoint-continuation.json")
    selected = summary["selected_configuration"]
    holdout = summary["holdout"]
    state = project("research-evidence", "Digits · measured research", "research",
                    "Actual local PCA and classifier measurements with source images, saved coefficients, and recorded replay.")
    displayed_rows = [{
        "run": row["run_id"], "seed": row["seed"], "components": row["components"], "C": row["C"],
        "accuracy": round(row["validation_accuracy"] * 100, 3), "correct": row["correct"],
        "fit_ms": round(row["fit_seconds"] * 1000, 3), "checkpoint": url(row["checkpoint"]),
    } for row in runs]
    initial = continuation["initial"]
    continued = continuation["continued"]
    replay_frames = [
        {"run_id": "initial-two-iterations", "phase": "running", "recorded_at": initial["started_at"],
         "metrics": [], "progress": {"current": 0, "total": 2, "label": "initial optimizer iterations"}},
        {"run_id": "initial-two-iterations", "phase": "repairing", "recorded_at": initial["finished_at"],
         "metrics": [accuracy_metric("Validation accuracy", initial["accuracy"])],
         "progress": {"current": initial["optimizer_iterations"], "total": 2, "label": "iteration budget reached"}},
        {"run_id": "continued-from-initial", "phase": "repairing", "recorded_at": continued["started_at"],
         "metrics": [accuracy_metric("Saved checkpoint accuracy", initial["accuracy"])],
         "progress": {"current": 0, "total": continued["optimizer_iterations"], "label": "continuation iterations"}},
        {"run_id": "continued-from-initial", "phase": "complete", "recorded_at": continued["finished_at"],
         "metrics": [accuracy_metric("Validation accuracy", continued["accuracy"])],
         "progress": {"current": continued["optimizer_iterations"], "total": continued["optimizer_iterations"], "label": "continuation iterations"}},
    ]
    checkpoint_files = list((EVIDENCE / "checkpoints").glob("*.npz"))
    state["nodes"] = [
        card("digits-data", "data", "Handwritten digit images", "Loaded the bundled 8×8 digit images and fixed the evaluation splits.",
             40, 160, dataset["observed_at"], "inputs/digits.npz", width=350, height=285,
             metrics=[metric("Images", dataset["examples"])], presentation="metrics",
             fields=[field("shape", "Image shape", "8 × 8"), field("split", "Per seed", "1,077 training · 360 validation"),
                     field("split", "Held-out test", "360 examples")],
             attachments=[attachment("plots/digits-samples.png", "image/png", "Actual source examples.png")],
             links=[{"label": "Dataset source", "url": dataset["source_url"]},
                    {"label": "Split indices", "url": url("inputs/splits.json")}]),
        card("digits-method", "method", "Standardize and train", "Fitted transforms on training data and trained logistic classifiers.",
             45, 550, summary["observed_at"], "inputs/compute_evidence.py", width=350, height=255,
             fields=[field("model", "Classifier", "Logistic regression · LBFGS"),
                     field("parameters", "PCA dimensions", "8, 16, 24, 32, 48"),
                     field("parameters", "Regularization C", "0.01, 0.1, 1, 10, 100")],
             links=[{"label": "PCA method", "url": "https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.PCA.html"},
                    {"label": "Execution provenance", "url": url("provenance.json")}]),
        card("digits-grid", "experiment", "100 measured training runs", "Trained five PCA dimensions and five regularization settings across four matched splits.",
             525, 55, summary["observed_at"], "research-runs.csv", width=780, height=515, presentation="table",
             progress={"current": len(runs), "total": len(runs), "label": "recorded runs"},
             table=table([("run", "Run", "text"), ("seed", "Seed", "number"), ("components", "PCA", "number"),
                          ("C", "C", "number"), ("accuracy", "Accuracy %", "number"), ("correct", "Correct / 360", "number"),
                          ("fit_ms", "Fit ms", "number"), ("checkpoint", "Checkpoint", "link")],
                         displayed_rows, "research-runs.csv"),
             attachments=[
                 attachment("research-runs.csv", "text/csv"),
                 attachment("plots/pca-sweep.png", "image/png", "Measured PCA sweep.png"),
                 attachment("plots/digits-pca.png", "image/png", "Development-pool PCA projection.png"),
                 attachment("plots/digits-samples.png", "image/png", "Input digit examples.png"),
                 attachment("research-runs.json", "application/json", "Measured training records.json"),
             ],
             links=[{"label": "All measured rows", "url": url("research-runs.json")},
                    {"label": "Recorded configuration", "url": url("inputs/splits.json")}]),
        image_card("digits-projection", "PCA projection of the source images",
                   "Projected the actual images onto two principal components fitted on the development pool.",
                   520, 700, summary["observed_at"], "plots/digits-pca.png",
                   links=[{"label": "Projection values", "url": url("plot-data.json")}]),
        card("digits-initial", "checkpoint", "Initial classifier checkpoint", "Saved the classifier coefficients after a two-iteration training budget.",
             1465, 65, initial["finished_at"], continuation["initial_checkpoint"], width=350, height=285,
             presentation="metrics", metrics=[accuracy_metric("Validation accuracy", initial["accuracy"]),
                                                metric("Correct examples", initial["correct"])],
             fields=[field("parameters", "Optimizer iterations", initial["optimizer_iterations"])],
             links=[{"label": "Numeric checkpoint", "url": url(continuation["initial_checkpoint"])},
                    {"label": "Recorded warning", "url": url("checkpoint-continuation.json")}]),
        card("digits-continued", "experiment", "Continue from saved coefficients", "Loaded the initial checkpoint and completed the optimizer continuation.",
             1935, 55, continued["finished_at"], continuation["continued_checkpoint"], width=355, height=295,
             presentation="metrics", parent_id="digits-initial",
             metrics=[accuracy_metric("Validation accuracy", continued["accuracy"]), metric("Correct examples", continued["correct"])],
             fields=[field("parameters", "Continuation iterations", continued["optimizer_iterations"])],
             links=[{"label": "Continuation record", "url": url("checkpoint-continuation.json")}]),
        card("digits-selected", "experiment", "Evaluate the selected PCA model", "Trained the selected configuration and evaluated the held-out examples.",
             1460, 485, holdout["selected_fit"]["finished_at"], holdout["selected_checkpoint"], width=355, height=295,
             presentation="metrics", parent_id="digits-grid",
             metrics=[accuracy_metric("Held-out accuracy", holdout["selected"]["accuracy"]),
                      metric("Correct examples", holdout["selected"]["correct"])],
             fields=[field("parameters", "Configuration", "48 components · C = 1"),
                     field("split", "Evaluation", "360 held-out examples")],
             attachments=[attachment("plots/holdout-confusion.png", "image/png")],
             links=[{"label": "Predictions", "url": url("holdout-predictions.npz")}]),
        card("digits-raw", "experiment", "Evaluate the 64-feature classifier", "Trained the raw-feature configuration and evaluated the held-out examples.",
             1930, 490, holdout["raw_fit"]["finished_at"], holdout["raw_checkpoint"], width=355, height=285,
             presentation="metrics", metrics=[accuracy_metric("Held-out accuracy", holdout["raw_baseline"]["accuracy"]),
                                                metric("Correct examples", holdout["raw_baseline"]["correct"])],
             fields=[field("parameters", "Configuration", "64 standardized features · C = 1")],
             links=[{"label": "Evaluation record", "url": url("research-summary.json")}]),
        card("digits-checkpoints", "data", "Saved model coefficients", "Stored numeric classifier weights and their fitted transform arrays.",
             1465, 900, summary["observed_at"], "checkpoints", width=355, height=255,
             presentation="metrics", metrics=[metric("Checkpoint files", len(checkpoint_files))],
             fields=[field("format", "Format", "NumPy NPZ"),
                     field("size", "Total bytes", sum(path.stat().st_size for path in checkpoint_files))],
             links=[{"label": "Download measured evidence", "url": url("measured-evidence.zip")},
                    {"label": "File hashes", "url": url("manifest.json")}]),
        card("digits-replay", "replay", "Recorded optimizer continuation", "Replay the measured iteration-limit warning and subsequent checkpoint continuation.",
             2425, 235, continuation["observed_at"], "checkpoint-continuation.json", width=390, height=320,
             presentation="metrics", metrics=[accuracy_metric("Completed validation accuracy", continued["accuracy"])],
             replay={"kind": "recorded", "source_url": url("checkpoint-continuation.json"),
                     "source_path": path_for("checkpoint-continuation.json"), "frames": replay_frames,
                     "cursor": 0, "playing": True, "loop": True},
             links=[{"label": "Original observations", "url": url("checkpoint-continuation.json")}]),
    ]
    state["edges"] = [
        edge("digits-data", "digits-grid", "training and validation inputs"),
        edge("digits-method", "digits-grid", "training method"),
        edge("digits-data", "digits-projection", "source image vectors", source_side="bottom", target_side="left"),
        edge("digits-grid", "digits-selected", "selected configuration", "ancestry"),
        edge("digits-grid", "digits-checkpoints", "saved coefficients", "evidence", source_side="bottom", target_side="top"),
        edge("digits-data", "digits-initial", "training split", source_side="top", target_side="top"),
        edge("digits-initial", "digits-continued", "initial checkpoint"),
        edge("digits-method", "digits-raw", "raw-feature configuration", source_side="bottom", target_side="bottom"),
        edge("digits-continued", "digits-replay", "recorded continuation", "evidence"),
    ]
    state["questions"] = [{
        "id": "evidence-writing-style", "node_id": "digits-selected", "topic": "Writing preference",
        "prompt": "Which wording fits your preferred reporting style?",
        "options": ["Version A", "Version B", "I would edit the wording"],
        "examples": [
            {"label": "Version A", "text": "The 48-component classifier correctly classified 354 of the 360 held-out images."},
            {"label": "Version B", "text": "On the held-out set of 360 images, the 48-component classifier made six errors."},
        ],
    }, {
        "id": "evidence-next-analysis", "node_id": "digits-grid", "topic": "Next analysis",
        "prompt": "Which part of these measured results would you like to inspect next?",
        "options": ["Held-out error images", "Variation across splits", "Checkpoint contents"],
    }]
    return finalize(state)


def competition_project():
    dataset = read("dataset.json")
    summary = read("competition-summary.json")
    rows = read("competition-runs.json")
    baseline = summary["baseline"]
    selected = summary["best_validation"]
    state = project("competition-evidence", "Digits · validation challenge", "competition",
                    "A measured local nearest-neighbor search over a fixed validation split.")
    shown = [{"run": row["run_id"], "neighbors": row["neighbors"], "weights": row["weights"],
              "distance": "L%d" % row["distance_power"], "accuracy": round(row["validation_accuracy"] * 100, 3),
              "correct": row["correct"], "prediction_ms": round(row["prediction_seconds"] * 1000, 3)} for row in rows]
    frames = [{
        "run_id": row["run_id"], "phase": "complete" if index == len(rows) - 1 else "running",
        "recorded_at": row["finished_at"], "metrics": [accuracy_metric("Validation accuracy", row["validation_accuracy"])],
        "progress": {"current": index + 1, "total": len(rows), "label": "recorded configurations"},
    } for index, row in enumerate(rows)]
    state["nodes"] = [
        card("knn-data", "data", "Fixed digit split", "Loaded the training and validation images from the saved split.",
             40, 190, dataset["observed_at"], "inputs/splits.json", width=345, height=265,
             presentation="metrics", metrics=[metric("Validation examples", 360)],
             fields=[field("split", "Split seed", summary["validation_seed"])],
             links=[{"label": "Dataset source", "url": dataset["source_url"]}]),
        card("knn-method", "method", "Nearest-neighbor configurations", "Varied neighbor count, weighting, and Manhattan or Euclidean distance.",
             45, 545, summary["observed_at"], "inputs/compute_evidence.py", width=345, height=250,
             fields=[field("parameters", "Neighbor counts", "1, 3, 5, 7, 9, 11"),
                     field("parameters", "Weights", "Uniform or distance")],
             links=[{"label": "Classifier method", "url": "https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.KNeighborsClassifier.html"}]),
        card("knn-grid", "experiment", "24 measured configurations", "Fitted and evaluated every configuration on the fixed validation split.",
             525, 70, summary["observed_at"], "competition-runs.csv", width=770, height=510, presentation="table",
             table=table([("run", "Run", "text"), ("neighbors", "Neighbors", "number"), ("weights", "Weights", "text"),
                          ("distance", "Distance", "text"), ("accuracy", "Accuracy %", "number"),
                          ("correct", "Correct / 360", "number"), ("prediction_ms", "Predict ms", "number")], shown, "competition-runs.csv"),
             progress={"current": len(rows), "total": len(rows), "label": "evaluated configurations"}),
        image_card("knn-figure", "Measured neighbor-search results", "Plotted each configuration's recorded validation accuracy.",
                   530, 705, summary["observed_at"], "plots/knn-grid.png"),
        card("knn-baseline", "experiment", "Five uniform Euclidean neighbors", "Evaluated the declared reference configuration on the fixed validation examples.",
             1460, 65, baseline["finished_at"], "competition-summary.json", width=355, height=285, presentation="metrics",
             metrics=[accuracy_metric("Validation accuracy", baseline["validation_accuracy"]), metric("Correct examples", baseline["correct"])],
             fields=[field("parameters", "Configuration", "k = 5 · uniform weights · L2")]),
        card("knn-selected", "experiment", "Selected validation candidate", "Selected the configuration using the recorded validation ordering rule.",
             1460, 490, selected["finished_at"], "competition-summary.json", width=355, height=285, presentation="metrics",
             parent_id="knn-grid", metrics=[accuracy_metric("Validation accuracy", selected["validation_accuracy"]),
                                              metric("Correct examples", selected["correct"])],
             fields=[field("parameters", "Configuration", "k = 5 · distance weights · L1")],
             links=[{"label": "Selection record", "url": url("competition-summary.json")}]),
        card("knn-replay", "replay", "Recorded configuration search", "Play back the actual observations from the completed local grid.",
             1940, 220, summary["observed_at"], "competition-runs.json", width=390, height=310, presentation="metrics",
             metrics=[accuracy_metric("Selected validation accuracy", selected["validation_accuracy"])],
             replay={"kind": "recorded", "source_url": url("competition-runs.json"),
                     "source_path": path_for("competition-runs.json"), "frames": frames,
                     "cursor": 0, "playing": True, "loop": True}),
    ]
    state["edges"] = [
        edge("knn-data", "knn-grid", "training and validation data"),
        edge("knn-method", "knn-grid", "search definition"),
        edge("knn-grid", "knn-selected", "selection record", "ancestry"),
        edge("knn-data", "knn-baseline", "fixed split", source_side="top", target_side="top"),
        edge("knn-grid", "knn-figure", "measured rows", "evidence", source_side="bottom", target_side="top"),
        edge("knn-grid", "knn-replay", "recorded sequence", "evidence", source_side="right", target_side="top"),
    ]
    state["questions"] = [{
        "id": "knn-selection-question", "node_id": "knn-selected", "topic": "Selection priorities",
        "prompt": "If validation scores tie, which secondary criterion should guide the next comparison?",
        "options": ["Prediction latency", "Simpler configuration", "Inspect the individual errors"],
    }]
    return finalize(state)


def application_project():
    summary = read("application-summary.json")
    measurements = read("application-measurements.json")
    recovery = summary["conflict_recovery"]
    source_time = summary["observed_at"]
    state = project("application-evidence", "Graph storage · measured behavior", "application",
                    "Actual local save timings, concurrent writes, reopened records, and revision-conflict recovery.")
    shown = [{"operation": row["operation"], "index": row["index"],
              "elapsed_ms": round(row["elapsed_ms"], 4), "recorded_at": row["recorded_at"]} for row in measurements]
    frames = [
        {"run_id": "stale-edit", "phase": "error", "recorded_at": recovery["conflict"]["recorded_at"],
         "metrics": [metric("HTTP status", recovery["conflict"]["http_status"])],
         "progress": {"current": 1, "total": 3, "label": "recorded recovery steps"}},
        {"run_id": "reread-current-revision", "phase": "repairing", "recorded_at": recovery["repair_started_at"],
         "metrics": [], "progress": {"current": 2, "total": 3, "label": "recorded recovery steps"}},
        {"run_id": "reconciled-edit", "phase": "complete", "recorded_at": recovery["resolved_at"],
         "metrics": [metric("Supervisor comment retained", 1)],
         "progress": {"current": 3, "total": 3, "label": "recorded recovery steps"}},
    ]
    state["nodes"] = [
        card("store-source", "source", "Captured graph-storage code", "Captured the exact backend source used for the local measurements.",
             40, 175, source_time, "inputs/backend_snapshot", width=350, height=270,
             fields=[field("model", "Implementation", "Python Store API + SQLite")],
             links=[{"label": "Captured store.py", "url": url("inputs/backend_snapshot/store.py")},
                    {"label": "Source hashes", "url": url("application-summary.json")}]),
        card("store-protocol", "method", "Write and reopen locally", "Measured Store calls through completed SQLite transactions and response assembly.",
             45, 560, source_time, "inputs/compute_evidence.py", width=350, height=245,
             fields=[field("parameters", "Operations", "200 sequential + 80 concurrent comments"),
                     field("parameters", "Concurrent workers", 4)],
             links=[{"label": "Measurement scope", "url": url("application-summary.json")}]),
        card("store-table", "experiment", "280 recorded write operations", "Recorded elapsed time for each completed local write.",
             525, 65, source_time, "application-measurements.csv", width=770, height=510, presentation="table",
             table=table([("operation", "Operation", "text"), ("index", "Index", "number"),
                          ("elapsed_ms", "Elapsed ms", "number"), ("recorded_at", "Recorded at", "text")],
                         shown, "application-measurements.csv")),
        image_card("store-plot", "Sequential save latency", "Plotted the elapsed times from the 200 completed sequential writes.",
                   530, 705, source_time, "plots/store-latency.png"),
        card("store-sequential", "experiment", "Sequential transaction timing", "Completed and timed 200 sequential comment writes.",
             1460, 65, source_time, "application-summary.json", width=350, height=275, presentation="metrics",
             metrics=[metric("Save p95", round(summary["sequential_latency_ms"]["p95"], 3), "ms", "down"),
                      metric("Mean", round(summary["sequential_latency_ms"]["mean"], 3), "ms", "down")]),
        card("store-concurrent", "experiment", "Four concurrent writers", "Submitted concurrent comment writes and measured completion latency.",
             1460, 465, source_time, "application-summary.json", width=350, height=275, presentation="metrics",
             metrics=[metric("Write p95", round(summary["concurrent_latency_ms"]["p95"], 3), "ms", "down"),
                      metric("Completed writes", summary["concurrent_edits"])],
             fields=[field("parameters", "Workers", 4)]),
        card("store-reopened", "experiment", "Reopened the stored graph", "Reopened the SQLite graph and counted the persisted measurement comments.",
             1930, 80, source_time, "artifacts/graph-durability.sqlite3", width=350, height=265, presentation="metrics",
             metrics=[metric("Distinct measured comments", summary["distinct_comments_reopened"])],
             links=[{"label": "SQLite evidence snapshot", "url": url("artifacts/graph-durability.sqlite3")}]),
        card("store-conflict", "experiment", "Reject a stale edit", "Attempted an edit based on an older revision and recorded the conflict response.",
             1925, 465, recovery["conflict"]["recorded_at"], "application-summary.json", width=350, height=260, presentation="metrics",
             metrics=[metric("HTTP status", recovery["conflict"]["http_status"])],
             fields=[field("notes", "Observed response", recovery["conflict"]["message"])]),
        card("store-reconciled", "experiment", "Apply the reconciled edit", "Reread the current revision and applied the title while retaining the supervisor comment.",
             2390, 70, recovery["resolved_at"], "application-summary.json", width=355, height=265, presentation="metrics",
             parent_id="store-conflict", metrics=[metric("Supervisor comment retained", 1)],
             links=[{"label": "Recorded recovery", "url": url("application-summary.json")}]),
        card("store-replay", "replay", "Recorded conflict recovery", "Replay the measured stale-edit rejection, reread, and successful retry.",
             2385, 455, recovery["resolved_at"], "application-summary.json", width=390, height=315, presentation="metrics",
             replay={"kind": "recorded", "source_url": url("application-summary.json"),
                     "source_path": path_for("application-summary.json"), "frames": frames,
                     "cursor": 0, "playing": True, "loop": True}),
    ]
    state["edges"] = [
        edge("store-source", "store-table", "captured implementation"),
        edge("store-protocol", "store-table", "measurement method"),
        edge("store-table", "store-sequential", "sequential observations", "evidence"),
        edge("store-table", "store-concurrent", "concurrent observations", "evidence"),
        edge("store-table", "store-plot", "latency samples", "evidence", source_side="bottom", target_side="top"),
        edge("store-sequential", "store-reopened", "stored edits", "evidence"),
        edge("store-concurrent", "store-reopened", "stored edits", "evidence", source_side="right", target_side="bottom"),
        edge("store-conflict", "store-reconciled", "current revision", "ancestry"),
        edge("store-conflict", "store-replay", "recorded rejection", "evidence"),
        edge("store-reconciled", "store-replay", "recorded retry", "evidence", source_side="bottom", target_side="top"),
    ]
    state["questions"] = [{
        "id": "store-next-investigation", "node_id": "store-table", "topic": "Next investigation",
        "prompt": "Which measured behavior would you like to examine in more detail?",
        "options": ["Latency as the graph grows", "Concurrent edits", "Revision-conflict recovery"],
    }]
    return finalize(state)


def snapshot_database():
    source = EVIDENCE / "application-runtime" / "autoresearch.sqlite3"
    destination = EVIDENCE / "artifacts" / "graph-durability.sqlite3"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        return
    reader = sqlite3.connect(str(source))
    writer = sqlite3.connect(str(destination))
    try:
        reader.backup(writer)
    finally:
        writer.close()
        reader.close()


def publish():
    snapshot_database()
    projects = [research_project(), competition_project(), application_project()]
    save(EVIDENCE / "projects.json", projects)
    shutil.copy2(Path(__file__), EVIDENCE / "inputs" / "build_workspaces.py")
    manifest = {}
    for path in EVIDENCE.rglob("*"):
        if not path.is_file() or "application-runtime" in path.parts or "__pycache__" in path.parts or path.name == "manifest.json":
            continue
        manifest[str(path.relative_to(EVIDENCE))] = {"bytes": path.stat().st_size,
                                                   "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    save(EVIDENCE / "manifest.json", manifest)
    for path in EVIDENCE.rglob("*"):
        if not path.is_file() or "application-runtime" in path.parts or "__pycache__" in path.parts:
            continue
        target = PUBLIC / path.relative_to(EVIDENCE)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    archive = PUBLIC / "measured-evidence.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(PUBLIC.rglob("*")):
            if path.is_file() and path != archive:
                bundle.write(path, str(path.relative_to(PUBLIC)))
    for state in projects:
        print(state["id"], len(state["nodes"]), "cards")
    print("Evidence archive", archive.stat().st_size, "bytes")


if __name__ == "__main__":
    publish()
