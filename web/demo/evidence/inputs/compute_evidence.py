#!/usr/bin/env python3
"""Generate measured local evidence for the Autoresearch preview workspaces.

The Python packages live in the adjacent dependencies directory. Execution uses
one numerical worker and writes every artifact and cache inside revision3.
"""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import sys
import time
import warnings
import zipfile


WORK = Path(__file__).resolve().parent
MASTER = WORK.parents[1]
DEPENDENCIES = WORK / "dependencies"
EVIDENCE = WORK / "evidence"
PUBLIC = MASTER / "web" / "demo" / "evidence"
for name, value in {
    "MPLCONFIGDIR": WORK / ".cache" / "matplotlib",
    "XDG_CACHE_HOME": WORK / ".cache",
    "TMPDIR": WORK / ".tmp",
}.items():
    os.environ[name] = str(value)
    Path(value).mkdir(parents=True, exist_ok=True)
os.environ["OPENBLAS_NUM_THREADS"] = "1"
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"
sys.path.insert(0, str(DEPENDENCIES))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psutil
import scipy
import sklearn
from sklearn.datasets import load_digits
from sklearn.decomposition import PCA
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, log_loss
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


SEEDS = [7, 13, 29, 43]
COMPONENTS = [8, 16, 24, 32, 48]
REGULARIZATION = [0.01, 0.1, 1.0, 10.0, 100.0]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def model_checkpoint(path, classifier, scaler, pca=None):
    arrays = {
        "coefficients": classifier.coef_,
        "intercepts": classifier.intercept_,
        "classes": classifier.classes_,
        "scaler_mean": scaler.mean_,
        "scaler_scale": scaler.scale_,
        "regularization_C": np.array([classifier.C]),
    }
    if pca is not None:
        arrays["pca_mean"] = pca.mean_
        arrays["pca_components"] = pca.components_
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **arrays)
    return str(path.relative_to(EVIDENCE))


def checkpoint_predictions(path, features):
    with np.load(path, allow_pickle=False) as checkpoint:
        scaled = (features - checkpoint["scaler_mean"]) / checkpoint["scaler_scale"]
        if "pca_components" in checkpoint:
            scaled = (scaled - checkpoint["pca_mean"]) @ checkpoint["pca_components"].T
        logits = scaled @ checkpoint["coefficients"].T + checkpoint["intercepts"]
        return checkpoint["classes"][np.argmax(logits, axis=1)]


def measured_fit(classifier, features, targets):
    started_at = now()
    started = time.perf_counter()
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always", ConvergenceWarning)
        classifier.fit(features, targets)
    return {
        "started_at": started_at,
        "finished_at": now(),
        "fit_seconds": round(time.perf_counter() - started, 6),
        "optimizer_iterations": int(classifier.n_iter_[0]),
        "warnings": [str(item.message) for item in captured],
    }


def evaluate(classifier, features, targets):
    prediction = classifier.predict(features)
    probability = classifier.predict_proba(features)
    return {
        "accuracy": float(accuracy_score(targets, prediction)),
        "log_loss": float(log_loss(targets, probability, labels=classifier.classes_)),
        "correct": int(np.count_nonzero(prediction == targets)),
        "examples": int(len(targets)),
    }


def dataset_and_splits():
    dataset = load_digits()
    features = dataset.data.astype(np.float64)
    targets = dataset.target.astype(np.int64)
    indices = np.arange(len(targets))
    development, test = train_test_split(
        indices, test_size=0.2, stratify=targets, random_state=2026,
    )
    splits = {}
    for seed in SEEDS:
        train, validation = train_test_split(
            development, test_size=0.25, stratify=targets[development], random_state=seed,
        )
        assert set(train).isdisjoint(validation)
        assert set(train).isdisjoint(test)
        assert set(validation).isdisjoint(test)
        splits[str(seed)] = {"train": train.tolist(), "validation": validation.tolist()}
    source = EVIDENCE / "inputs" / "digits.npz"
    source.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(source, images=dataset.images, features=features, targets=targets)
    save_json(EVIDENCE / "inputs" / "splits.json", {
        "holdout_seed": 2026, "development": development.tolist(), "test": test.tolist(),
        "splits": splits,
    })
    (EVIDENCE / "inputs" / "digits-description.txt").write_text(dataset.DESCR, encoding="utf-8")
    duplicate_images = len(features) - len({row.tobytes() for row in features})
    metadata = {
        "name": "scikit-learn optical handwritten digits",
        "loader": "sklearn.datasets.load_digits",
        "source_url": "https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html",
        "original_source_url": "https://archive.ics.uci.edu/dataset/80/optical+recognition+of+handwritten+digits",
        "examples": len(targets), "classes": len(np.unique(targets)),
        "image_shape": [8, 8], "features": features.shape[1],
        "development_examples": len(development), "test_examples": len(test),
        "training_examples_per_seed": len(splits[str(SEEDS[0])]["train"]),
        "validation_examples_per_seed": len(splits[str(SEEDS[0])]["validation"]),
        "duplicate_feature_rows": duplicate_images,
        "dataset_sha256": sha256(source),
        "split_sha256": sha256(EVIDENCE / "inputs" / "splits.json"),
        "observed_at": now(),
    }
    save_json(EVIDENCE / "dataset.json", metadata)
    return features, targets, development, test, splits, metadata


def research_runs(features, targets, development, test, splits):
    rows = []
    baselines = []
    checkpoint_checks = []
    for seed in SEEDS:
        train = np.array(splits[str(seed)]["train"])
        validation = np.array(splits[str(seed)]["validation"])
        scaler = StandardScaler().fit(features[train])
        train_scaled = scaler.transform(features[train])
        validation_scaled = scaler.transform(features[validation])
        baseline = LogisticRegression(C=1.0, max_iter=500, solver="lbfgs", tol=1e-5)
        timing = measured_fit(baseline, train_scaled, targets[train])
        baseline_metrics = evaluate(baseline, validation_scaled, targets[validation])
        baseline_id = "raw-seed-%d" % seed
        checkpoint_path = model_checkpoint(EVIDENCE / "checkpoints" / (baseline_id + ".npz"), baseline, scaler)
        baselines.append({
            "run_id": baseline_id, "seed": seed, "components": 64, "C": 1.0,
            "validation_accuracy": baseline_metrics["accuracy"],
            "validation_log_loss": baseline_metrics["log_loss"],
            "correct": baseline_metrics["correct"], "examples": baseline_metrics["examples"],
            "checkpoint": checkpoint_path, **timing,
        })
        for components in COMPONENTS:
            transform_started = time.perf_counter()
            pca = PCA(n_components=components, svd_solver="full").fit(train_scaled)
            train_projected = pca.transform(train_scaled)
            validation_projected = pca.transform(validation_scaled)
            transform_seconds = time.perf_counter() - transform_started
            for regularization in REGULARIZATION:
                run_id = "pca-%02d-c-%g-seed-%d" % (components, regularization, seed)
                classifier = LogisticRegression(C=regularization, max_iter=500, solver="lbfgs", tol=1e-5)
                timing = measured_fit(classifier, train_projected, targets[train])
                metrics = evaluate(classifier, validation_projected, targets[validation])
                checkpoint_path = model_checkpoint(EVIDENCE / "checkpoints" / (run_id + ".npz"), classifier, scaler, pca)
                reconstructed = checkpoint_predictions(EVIDENCE / checkpoint_path, features[validation])
                assert np.array_equal(reconstructed, classifier.predict(validation_projected))
                checkpoint_checks.append(run_id)
                rows.append({
                    "run_id": run_id, "seed": seed, "components": components, "C": regularization,
                    "validation_accuracy": metrics["accuracy"],
                    "validation_log_loss": metrics["log_loss"],
                    "correct": metrics["correct"], "examples": metrics["examples"],
                    "baseline_accuracy": baseline_metrics["accuracy"],
                    "delta_percentage_points": (metrics["accuracy"] - baseline_metrics["accuracy"]) * 100,
                    "pca_fit_seconds": round(transform_seconds, 6),
                    "checkpoint": checkpoint_path, **timing,
                })
        print("Completed research seed %d (%d measured PCA runs)" % (seed, len(rows)), flush=True)
    aggregate = []
    for components in COMPONENTS:
        for regularization in REGULARIZATION:
            matched = [row for row in rows if row["components"] == components and row["C"] == regularization]
            accuracies = [row["validation_accuracy"] for row in matched]
            aggregate.append({
                "components": components, "C": regularization,
                "mean_accuracy": float(np.mean(accuracies)),
                "std_accuracy": float(np.std(accuracies, ddof=1)),
                "min_accuracy": float(min(accuracies)), "max_accuracy": float(max(accuracies)),
                "mean_delta_percentage_points": float(np.mean([row["delta_percentage_points"] for row in matched])),
                "seeds": len(matched),
            })
    selected = sorted(aggregate, key=lambda row: (-row["mean_accuracy"], row["components"], row["C"]))[0]
    scaler = StandardScaler().fit(features[development])
    development_scaled = scaler.transform(features[development])
    test_scaled = scaler.transform(features[test])
    pca = PCA(n_components=selected["components"], svd_solver="full").fit(development_scaled)
    final_model = LogisticRegression(C=selected["C"], max_iter=500, solver="lbfgs", tol=1e-5)
    final_timing = measured_fit(final_model, pca.transform(development_scaled), targets[development])
    final_metrics = evaluate(final_model, pca.transform(test_scaled), targets[test])
    final_path = model_checkpoint(EVIDENCE / "checkpoints" / "selected-pca-holdout.npz", final_model, scaler, pca)
    raw_final = LogisticRegression(C=1.0, max_iter=500, solver="lbfgs", tol=1e-5)
    raw_final_timing = measured_fit(raw_final, development_scaled, targets[development])
    raw_final_metrics = evaluate(raw_final, test_scaled, targets[test])
    raw_path = model_checkpoint(EVIDENCE / "checkpoints" / "raw-baseline-holdout.npz", raw_final, scaler)
    final_prediction = final_model.predict(pca.transform(test_scaled))
    np.savez_compressed(EVIDENCE / "holdout-predictions.npz", indices=test, targets=targets[test],
                        prediction=final_prediction, baseline_prediction=raw_final.predict(test_scaled))
    summary = {
        "question": "How much can PCA reduce the input dimension while retaining digit-recognition accuracy?",
        "run_count": len(rows), "baseline_run_count": len(baselines),
        "selection_rule": "Highest mean validation accuracy, then fewer components, then smaller C",
        "mean_raw_baseline_accuracy": float(np.mean([row["validation_accuracy"] for row in baselines])),
        "selected_configuration": selected,
        "holdout": {"selected": final_metrics, "raw_baseline": raw_final_metrics,
                    "selected_checkpoint": final_path, "raw_checkpoint": raw_path,
                    "selected_fit": final_timing, "raw_fit": raw_final_timing},
        "checkpoint_prediction_matches": len(checkpoint_checks),
        "limitation": "One small bundled dataset, four matched development splits, and one held-out test split.",
        "observed_at": now(),
    }
    save_json(EVIDENCE / "research-runs.json", rows)
    csv_rows = [{key: value for key, value in row.items() if key != "warnings"} for row in rows]
    save_csv(EVIDENCE / "research-runs.csv", csv_rows)
    save_json(EVIDENCE / "research-baselines.json", baselines)
    save_json(EVIDENCE / "research-aggregate.json", aggregate)
    save_json(EVIDENCE / "research-summary.json", summary)
    return rows, baselines, aggregate, summary, final_prediction


def checkpoint_continuation(features, targets, splits):
    split = splits[str(SEEDS[0])]
    train = np.array(split["train"])
    validation = np.array(split["validation"])
    scaler = StandardScaler().fit(features[train])
    training = scaler.transform(features[train])
    evaluation = scaler.transform(features[validation])
    initial = LogisticRegression(C=1.0, max_iter=2, solver="lbfgs", tol=1e-5, warm_start=True)
    initial_timing = measured_fit(initial, training, targets[train])
    initial_metrics = evaluate(initial, evaluation, targets[validation])
    initial_path = model_checkpoint(EVIDENCE / "checkpoints" / "initial-two-iterations.npz", initial, scaler)
    # Load the actual numeric checkpoint to initialize the continuation.
    with np.load(EVIDENCE / initial_path, allow_pickle=False) as checkpoint:
        continued = LogisticRegression(C=1.0, max_iter=500, solver="lbfgs", tol=1e-5, warm_start=True)
        continued.classes_ = checkpoint["classes"].copy()
        continued.coef_ = checkpoint["coefficients"].copy()
        continued.intercept_ = checkpoint["intercepts"].copy()
        continued.n_features_in_ = training.shape[1]
    continued_timing = measured_fit(continued, training, targets[train])
    continued_metrics = evaluate(continued, evaluation, targets[validation])
    continued_path = model_checkpoint(EVIDENCE / "checkpoints" / "continued-from-initial.npz", continued, scaler)
    result = {
        "purpose": "Observe and resolve an intentionally small optimizer-iteration budget using a saved checkpoint.",
        "seed": SEEDS[0], "initial_checkpoint": initial_path, "continued_checkpoint": continued_path,
        "initial": {**initial_metrics, **initial_timing, "max_iter": 2},
        "continued": {**continued_metrics, **continued_timing, "max_iter": 500},
        "initial_checkpoint_sha256": sha256(EVIDENCE / initial_path),
        "continued_checkpoint_sha256": sha256(EVIDENCE / continued_path),
        "observed_at": now(),
    }
    save_json(EVIDENCE / "checkpoint-continuation.json", result)
    return result


def competition_runs(features, targets, splits):
    split = splits[str(SEEDS[0])]
    train = np.array(split["train"])
    validation = np.array(split["validation"])
    scaler = StandardScaler().fit(features[train])
    training = scaler.transform(features[train])
    evaluation = scaler.transform(features[validation])
    rows = []
    for neighbors in [1, 3, 5, 7, 9, 11]:
        for weights in ["uniform", "distance"]:
            for power in [1, 2]:
                started_at = now()
                started = time.perf_counter()
                classifier = KNeighborsClassifier(n_neighbors=neighbors, weights=weights, p=power, n_jobs=1)
                classifier.fit(training, targets[train])
                fit_seconds = time.perf_counter() - started
                prediction_started = time.perf_counter()
                prediction = classifier.predict(evaluation)
                rows.append({
                    "run_id": "knn-k%d-%s-p%d" % (neighbors, weights, power),
                    "neighbors": neighbors, "weights": weights, "distance_power": power,
                    "validation_accuracy": float(accuracy_score(targets[validation], prediction)),
                    "correct": int(np.count_nonzero(prediction == targets[validation])),
                    "examples": len(validation),
                    "fit_seconds": round(fit_seconds, 6),
                    "prediction_seconds": round(time.perf_counter() - prediction_started, 6),
                    "started_at": started_at, "finished_at": now(),
                })
    baseline = next(row for row in rows if row["neighbors"] == 5 and row["weights"] == "uniform" and row["distance_power"] == 2)
    for row in rows:
        row["baseline_accuracy"] = baseline["validation_accuracy"]
        row["delta_percentage_points"] = (row["validation_accuracy"] - baseline["validation_accuracy"]) * 100
    best = sorted(rows, key=lambda row: (-row["validation_accuracy"], row["neighbors"], row["weights"], row["distance_power"]))[0]
    summary = {
        "run_count": len(rows), "baseline": baseline, "best_validation": best,
        "validation_seed": SEEDS[0], "training_examples": len(train), "validation_examples": len(validation),
        "selection_rule": "Highest validation accuracy, then fewer neighbors, then lexical weights and distance power",
        "scope": "Local validation comparison on a fixed development split. The test holdout is unused in this KNN grid.",
        "observed_at": now(),
    }
    save_json(EVIDENCE / "competition-runs.json", rows)
    save_csv(EVIDENCE / "competition-runs.csv", rows)
    save_json(EVIDENCE / "competition-summary.json", summary)
    return rows, summary


def figure_style():
    plt.rcParams.update({
        "figure.facecolor": "#fbf8f1", "axes.facecolor": "#fbf8f1", "savefig.facecolor": "#fbf8f1",
        "text.color": "#35332e", "axes.labelcolor": "#625e54", "xtick.color": "#817b70",
        "ytick.color": "#817b70", "axes.edgecolor": "#d9d0c2", "font.size": 10,
        "axes.spines.top": False, "axes.spines.right": False, "font.family": "DejaVu Sans",
    })


def make_figures(features, targets, development, test, splits, rows, aggregate, research, prediction, competition):
    figure_style()
    plots = EVIDENCE / "plots"
    plots.mkdir(parents=True, exist_ok=True)
    scaler = StandardScaler().fit(features[development])
    pca = PCA(n_components=2, svd_solver="full").fit(scaler.transform(features[development]))
    projected = pca.transform(scaler.transform(features))
    fig, ax = plt.subplots(figsize=(10, 7), layout="constrained")
    for digit in range(10):
        selected = targets == digit
        ax.scatter(projected[selected, 0], projected[selected, 1], s=14, alpha=0.58,
                   label=str(digit), color=plt.get_cmap("tab10")(digit))
    ax.set_title("Handwritten digits in two principal components", loc="left", fontsize=17, pad=20)
    ax.set_xlabel("PC1 · %.1f%% explained variance" % (pca.explained_variance_ratio_[0] * 100))
    ax.set_ylabel("PC2 · %.1f%% explained variance" % (pca.explained_variance_ratio_[1] * 100))
    ax.legend(title="Digit", frameon=False, ncol=5, loc="upper right", fontsize=9)
    ax.grid(alpha=0.15)
    fig.text(0.01, -0.035, "Actual sklearn digits data · PCA fitted on the 1,437-example development pool · all 1,797 examples projected",
             fontsize=9, color="#817b70")
    fig.savefig(plots / "digits-pca.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    selected_examples = [int(np.flatnonzero(targets == digit)[0]) for digit in range(10)]
    fig, axes = plt.subplots(2, 5, figsize=(10, 4.4), layout="constrained")
    for axis, index in zip(axes.flat, selected_examples):
        axis.imshow(features[index].reshape(8, 8), cmap="gray_r", vmin=0, vmax=16, interpolation="nearest")
        axis.set_title("Digit %d · sample %d" % (targets[index], index), fontsize=10)
        axis.set_xticks([])
        axis.set_yticks([])
        for spine in axis.spines.values():
            spine.set_visible(False)
    fig.suptitle("Ten actual source images", x=0.01, ha="left", fontsize=17)
    fig.savefig(plots / "digits-samples.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(9.5, 6), layout="constrained")
    for regularization in REGULARIZATION:
        subset = sorted([row for row in aggregate if row["C"] == regularization], key=lambda row: row["components"])
        means = [row["mean_accuracy"] * 100 for row in subset]
        deviations = [row["std_accuracy"] * 100 for row in subset]
        ax.errorbar([row["components"] for row in subset], means, yerr=deviations, marker="o", capsize=3,
                    linewidth=1.4, label="C = %g" % regularization)
    baseline = research["mean_raw_baseline_accuracy"] * 100
    ax.axhline(baseline, color="#4b4942", linestyle="--", linewidth=1.3, label="64-feature baseline")
    ax.set_title("Measured accuracy across 100 training runs", loc="left", fontsize=17, pad=18)
    ax.set_xlabel("Principal components")
    ax.set_ylabel("Mean validation accuracy (%)")
    ax.set_xticks(COMPONENTS)
    ax.legend(frameon=False, fontsize=9)
    ax.grid(alpha=0.16)
    fig.text(0.01, -0.035, "Error bars are sample standard deviations across four matched splits. Every point summarizes four actual runs.",
             fontsize=9, color="#817b70")
    fig.savefig(plots / "pca-sweep.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    matrix = confusion_matrix(targets[test], prediction, labels=np.arange(10))
    fig, ax = plt.subplots(figsize=(7.6, 7), layout="constrained")
    ax.imshow(matrix, cmap="YlOrBr")
    for row in range(10):
        for column in range(10):
            if matrix[row, column]:
                ax.text(column, row, str(matrix[row, column]), ha="center", va="center",
                        fontsize=10, color="white" if matrix[row, column] > matrix.max() * .65 else "#5a4435")
    ax.set_xticks(range(10))
    ax.set_yticks(range(10))
    ax.set_xlabel("Predicted digit")
    ax.set_ylabel("Actual digit")
    ax.set_title("Selected PCA model on 360 held-out examples", loc="left", fontsize=15, pad=18)
    fig.savefig(plots / "holdout-confusion.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(9.5, 5.6), layout="constrained")
    for weights in ["uniform", "distance"]:
        for power in [1, 2]:
            subset = sorted([row for row in competition if row["weights"] == weights and row["distance_power"] == power],
                            key=lambda row: row["neighbors"])
            ax.plot([row["neighbors"] for row in subset], [row["validation_accuracy"] * 100 for row in subset],
                    marker="o", linewidth=1.5, label="%s · L%d" % (weights, power))
    ax.set_title("Measured nearest-neighbor comparisons", loc="left", fontsize=17, pad=18)
    ax.set_xlabel("Neighbors")
    ax.set_ylabel("Validation accuracy (%)")
    ax.set_xticks([1, 3, 5, 7, 9, 11])
    ax.grid(alpha=.16)
    ax.legend(frameon=False)
    fig.savefig(plots / "knn-grid.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    save_json(EVIDENCE / "plot-data.json", {
        "pca_fit_indices": development.tolist(),
        "pca_projection": projected.tolist(),
        "pca_explained_variance_ratio": pca.explained_variance_ratio_.tolist(),
        "sample_image_indices": selected_examples,
        "holdout_confusion_matrix": matrix.tolist(),
    })


def application_measurements():
    from concurrent.futures import ThreadPoolExecutor
    snapshot = EVIDENCE / "inputs" / "backend_snapshot"
    snapshot.mkdir(parents=True, exist_ok=True)
    for filename in ["__init__.py", "store.py", "fields.py"]:
        shutil.copy2(MASTER / "app" / filename, snapshot / filename)
    spec = importlib.util.spec_from_file_location(
        "evidence_backend", snapshot / "__init__.py", submodule_search_locations=[str(snapshot)],
    )
    package = importlib.util.module_from_spec(spec)
    sys.modules["evidence_backend"] = package
    spec.loader.exec_module(package)
    from evidence_backend.store import APIError, Store
    runtime = EVIDENCE / "application-runtime"
    if runtime.exists():
        raise RuntimeError("Application evidence already exists. Preserve it before recomputing.")
    store = Store(runtime)
    project = store.create_project("Measured local persistence", "application")
    project_id = project["id"]
    node_id = project["nodes"][0]["id"]
    rows = []
    for index in range(200):
        started_at = now()
        started = time.perf_counter()
        store.apply_action(project_id, "comment.add", {"node_id": node_id, "body": "Measured edit %03d" % index})
        rows.append({"operation": "durable_comment", "index": index,
                     "elapsed_ms": (time.perf_counter() - started) * 1000, "recorded_at": started_at})
    def concurrent_comment(index):
        started = time.perf_counter()
        store.apply_action(project_id, "comment.add", {"node_id": node_id, "body": "Concurrent edit %03d" % index})
        return {"operation": "concurrent_comment", "index": index,
                "elapsed_ms": (time.perf_counter() - started) * 1000, "recorded_at": now()}
    with ThreadPoolExecutor(max_workers=4) as workers:
        concurrent_rows = list(workers.map(concurrent_comment, range(80)))
    rows.extend(concurrent_rows)
    reopened = Store(runtime)
    restored = reopened.get_project(project_id)
    comments = restored["nodes"][0]["comments"]
    assert len(comments) == 280
    assert len({comment["body"] for comment in comments}) == 280
    observed_at = now()
    initial = next(card for card in restored["nodes"] if card["id"] == node_id)
    old_revision = initial["revision"]
    supervisor_text = "Preserve this supervisor clarification."
    store.apply_action(project_id, "comment.add", {"node_id": node_id, "body": supervisor_text}, "user")
    conflict_started = now()
    try:
        store.apply_action(project_id, "node.update", {"id": node_id, "title": "Stale agent title"}, "agent", old_revision)
    except APIError as error:
        assert error.status == 409
        conflict = {"http_status": error.status, "message": error.message,
                    "recorded_at": now(), "started_at": conflict_started}
    else:
        raise AssertionError("The intentionally stale edit should have raised a revision conflict")
    current = next(card for card in store.get_project(project_id)["nodes"] if card["id"] == node_id)
    assert any(comment["body"] == supervisor_text for comment in current["comments"])
    repair_started = now()
    repaired = store.apply_action(project_id, "node.update", {"id": node_id, "title": "Reconciled agent title"},
                                 "agent", current["revision"])
    final_node = next(card for card in repaired["project"]["nodes"] if card["id"] == node_id)
    assert any(comment["body"] == supervisor_text for comment in final_node["comments"])
    assert final_node["title"] == "Reconciled agent title"
    resolved_at = now()
    sequential_times = [row["elapsed_ms"] for row in rows if row["operation"] == "durable_comment"]
    concurrent_times = [row["elapsed_ms"] for row in rows if row["operation"] == "concurrent_comment"]
    summary = {
        "sequential_edits": len(sequential_times), "concurrent_edits": len(concurrent_times),
        "concurrent_workers": 4, "comments_reopened": len(comments), "distinct_comments_reopened": len({item["body"] for item in comments}),
        "sequential_latency_ms": {"mean": float(np.mean(sequential_times)), "p50": float(np.percentile(sequential_times, 50)),
                                  "p95": float(np.percentile(sequential_times, 95)), "max": float(max(sequential_times))},
        "concurrent_latency_ms": {"mean": float(np.mean(concurrent_times)), "p50": float(np.percentile(concurrent_times, 50)),
                                  "p95": float(np.percentile(concurrent_times, 95)), "max": float(max(concurrent_times))},
        "source_sha256": {name: sha256(snapshot / name) for name in ["__init__.py", "store.py", "fields.py"]},
        "runtime_path": str(runtime), "database_bytes": (runtime / "autoresearch.sqlite3").stat().st_size,
        "observed_at": observed_at,
        "conflict_recovery": {"conflict": conflict, "repair_started_at": repair_started, "resolved_at": resolved_at,
                              "supervisor_comment_preserved": any(comment["body"] == supervisor_text for comment in final_node["comments"]),
                              "final_title": final_node["title"]},
        "scope": "In-process Store operations on this Mac, including SQLite commit and graph response assembly. Browser and HTTP timings are outside this measurement.",
    }
    save_json(EVIDENCE / "application-measurements.json", rows)
    save_csv(EVIDENCE / "application-measurements.csv", rows)
    save_json(EVIDENCE / "application-summary.json", summary)
    figure_style()
    fig, ax = plt.subplots(figsize=(9.5, 5.8), layout="constrained")
    ax.plot(range(1, 201), sequential_times, color="#b47754", linewidth=1, alpha=.85)
    ax.axhline(summary["sequential_latency_ms"]["p95"], color="#5d735a", linestyle="--", linewidth=1.3, label="Measured p95")
    ax.set_title("Actual local graph-save latency", loc="left", fontsize=17, pad=18)
    ax.set_xlabel("Sequential comment operation")
    ax.set_ylabel("Elapsed milliseconds")
    ax.grid(alpha=.16)
    ax.legend(frameon=False)
    fig.savefig(EVIDENCE / "plots" / "store-latency.png", dpi=180, bbox_inches="tight")
    plt.close(fig)
    return rows, summary


def host_observation():
    process = psutil.Process()
    memory = psutil.virtual_memory()
    return {
        "observed_at": now(), "platform": platform.platform(), "machine": platform.machine(),
        "python": platform.python_version(), "cpu_logical": psutil.cpu_count(),
        "cpu_percent": psutil.cpu_percent(interval=0.2),
        "memory_used_gb": memory.used / 1024 ** 3, "memory_total_gb": memory.total / 1024 ** 3,
        "generator_rss_mb": process.memory_info().rss / 1024 ** 2,
        "numpy": np.__version__, "scipy": scipy.__version__, "sklearn": sklearn.__version__,
        "matplotlib": matplotlib.__version__, "psutil": psutil.__version__,
        "numerical_workers": 1,
    }


def publish_evidence():
    PUBLIC.mkdir(parents=True, exist_ok=True)
    for path in EVIDENCE.rglob("*"):
        if not path.is_file() or "application-runtime" in path.parts or "__pycache__" in path.parts:
            continue
        target = PUBLIC / path.relative_to(EVIDENCE)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    shutil.copy2(Path(__file__), PUBLIC / "compute_evidence.py")
    archive = PUBLIC / "measured-evidence.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(PUBLIC.rglob("*")):
            if path.is_file() and path != archive and path.name != "projects.json":
                bundle.write(path, str(path.relative_to(PUBLIC)))


def main():
    global EVIDENCE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--science-only", action="store_true")
    parser.add_argument("--application-only", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=EVIDENCE)
    args = parser.parse_args()
    EVIDENCE = args.output_dir.expanduser().resolve()
    if WORK not in EVIDENCE.parents:
        raise ValueError("Evidence output must be a directory inside local/revision3.")
    if (EVIDENCE / "provenance.json").exists() and not args.application_only:
        raise ValueError("This evidence already exists. Use --output-dir with a fresh directory.")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    source_snapshot = EVIDENCE / "inputs" / ("application-generator.py" if args.application_only else "compute_evidence.py")
    source_snapshot.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(__file__), source_snapshot)
    started_at = now()
    started = time.perf_counter()
    with threadpool_limits(limits=1):
        if not args.application_only:
            features, targets, development, test, splits, dataset = dataset_and_splits()
            rows, baselines, aggregate, research, prediction = research_runs(features, targets, development, test, splits)
            continuation = checkpoint_continuation(features, targets, splits)
            competition, competition_summary = competition_runs(features, targets, splits)
            make_figures(features, targets, development, test, splits, rows, aggregate, research, prediction, competition)
        if not args.science_only:
            application_rows, application = application_measurements()
    observation = host_observation()
    save_json(EVIDENCE / "host-observation.json", observation)
    provenance = {
        "started_at": started_at, "finished_at": now(), "wall_seconds": time.perf_counter() - started,
        "command": shlex.join([sys.executable, "-B", str(Path(__file__)), *sys.argv[1:]]),
        "script_sha256": sha256(Path(__file__)), "script_path": str(Path(__file__)),
        "script_snapshot": str(source_snapshot.relative_to(EVIDENCE)),
        "reproduce_command": shlex.join([sys.executable, "-B", str(Path(__file__)), "--output-dir", str(WORK / "reproduced-evidence")]),
        "dataset_reference": "https://scikit-learn.org/stable/modules/generated/sklearn.datasets.load_digits.html",
        "pca_reference": "https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.PCA.html",
        "classifier_reference": "https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html",
        "knn_reference": "https://scikit-learn.org/stable/modules/generated/sklearn.neighbors.KNeighborsClassifier.html",
        "environment": observation,
    }
    name = "application-provenance.json" if args.application_only else "provenance.json"
    save_json(EVIDENCE / name, provenance)
    manifest = {str(path.relative_to(EVIDENCE)): {"bytes": path.stat().st_size, "sha256": sha256(path)}
                for path in EVIDENCE.rglob("*") if path.is_file() and "application-runtime" not in path.parts
                and "__pycache__" not in path.parts and path.name != "manifest.json"}
    save_json(EVIDENCE / "manifest.json", manifest)
    if EVIDENCE == WORK / "evidence":
        publish_evidence()
    print("Evidence written to " + str(EVIDENCE), flush=True)
    print("Elapsed %.2f seconds" % (time.perf_counter() - started), flush=True)


if __name__ == "__main__":
    main()
