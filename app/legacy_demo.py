"""Historical simulated templates, used only for an explicit legacy demo reset.

Fresh workspaces use the measured evidence bundle in app.demo. These templates
preserve reset compatibility for already stored revision-two demo records.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path


ASSET_ROOT = Path(__file__).resolve().parent.parent / "web" / "demo"


def _timestamp(minutes_ago=0):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).isoformat()


def _attachment(filename, mime, title=None):
    path = ASSET_ROOT / filename
    return {
        "id": filename.replace(".", "-"),
        "name": title or filename,
        "mime": mime,
        "size": path.stat().st_size if path.exists() else 0,
        "url": "/demo/" + filename,
    }


def _card(card_id, role, title, body, x, y, **fields):
    card = {
        "id": card_id,
        "type": "card",
        "role": role,
        "title": title,
        "body": body,
        "x": x,
        "y": y,
        "width": 280,
        "height": 250,
        "size": "compact",
        "group_id": None,
        "status": "planned",
        "revision": 1,
        "metrics": [],
        "attachments": [],
        "comments": [],
        "tags": [],
        "fields": [],
        "links": [],
        "observed_at": _timestamp(2),
        "agent_activity": {"state": "idle", "observed_at": _timestamp(2)},
    }
    card.update(fields)
    return card


def _metric(label, value, unit="", trend=None, direction="up", baseline_value=None,
            baseline_label="Baseline"):
    metric = {
        "label": label,
        "value": value,
        "unit": unit,
        "trend": trend or [],
        "direction": direction,
    }
    if baseline_value is not None:
        metric["baseline_value"] = baseline_value
        metric["baseline_label"] = baseline_label
    return metric


def _conversation(card_id, user_message, agent_message=None, minutes_ago=4):
    comments = [{
        "id": card_id + "-user",
        "author": "user",
        "body": user_message,
        "created_at": _timestamp(minutes_ago),
    }]
    if agent_message:
        comments.append({
            "id": card_id + "-agent",
            "author": "agent",
            "body": agent_message,
            "created_at": _timestamp(max(0, minutes_ago - 1)),
        })
    return comments


def _edge(source, target, label, relation="ancestry", proposed=False,
          source_side="right", target_side="left", source_offset=0.5, target_offset=0.5):
    return {
        "id": source + "--" + target,
        "source": source,
        "target": target,
        "label": label,
        "relation": relation,
        "proposed": proposed,
        "source_anchor": {"side": source_side, "offset": source_offset},
        "target_anchor": {"side": target_side, "offset": target_offset},
    }


def _resources():
    resources = [
        {
            "id": "studio", "name": "Studio GPU", "kind": "GPU server",
            "connection": "connected", "gpu": {"name": "A100 80 GB", "free": 1, "total": 2},
            "cpu_percent": 37, "memory_used_gb": 46, "memory_total_gb": 256,
            "location": "West lab · simulated", "address": "192.0.2.10",
            "observed_at": _timestamp(1), "allocation": "2 GPUs assigned · simulated allocation",
        },
        {
            "id": "cluster", "name": "H100 allocation", "kind": "Scheduled cluster",
            "connection": "connected", "gpu": {"name": "H100 80 GB", "free": 0, "total": 4},
            "cpu_percent": 64, "memory_used_gb": 182, "memory_total_gb": 512,
            "location": "East cluster · simulated", "address": "198.51.100.20",
            "observed_at": _timestamp(2), "allocation": "4 assigned GPUs occupied · simulated",
        },
        {
            "id": "mac", "name": "This Mac", "kind": "Local development",
            "connection": "connected", "gpu": {"name": "Integrated", "free": 0, "total": 0},
            "cpu_percent": 12, "memory_used_gb": 11, "memory_total_gb": 32,
            "location": "Local · simulated readings", "address": "127.0.0.1",
            "observed_at": _timestamp(1), "allocation": "Interface preview readings",
        },
    ]
    hardware = [
        ("A100 80 GB", 2, 256),
        ("H100 80 GB", 4, 512),
        ("RTX 6000 Ada", 2, 192),
        ("L40S 48 GB", 4, 384),
    ]
    for index in range(1, 25):
        gpu_name, total_gpus, memory_total = hardware[(index - 1) % len(hardware)]
        disconnected = index in {7, 16, 23}
        free_gpus = 0 if disconnected else index % (total_gpus + 1)
        resources.append({
            "id": "pool-%02d" % index,
            "name": "Compute %02d" % index,
            "kind": "GPU server" if index <= 12 else "Cluster allocation",
            "connection": "disconnected" if disconnected else "connected",
            "gpu": {"name": gpu_name, "free": free_gpus, "total": total_gpus},
            "cpu_percent": (index * 13) % 87 + 8,
            "memory_used_gb": round(memory_total * (0.2 + (index % 6) * 0.11)),
            "memory_total_gb": memory_total,
            "location": ("West lab" if index <= 12 else "East cluster") + " · simulated",
            "address": ("192.0.2." if index <= 12 else "198.51.100.") + str(30 + index),
            "observed_at": _timestamp(92 if disconnected else 1 + index % 4),
            "allocation": "%d GPUs assigned to the sample project · simulated" % total_gpus,
        })
    return resources


def _project(project_id, name, kind, description):
    return {
        "id": project_id,
        "name": name,
        "kind": kind,
        "description": description,
        "demo": True,
        "settings": {"language": "English", "reduce_motion": False},
        "viewport": {"x": 45, "y": 55, "zoom": 0.95},
        "nodes": [],
        "edges": [],
        "groups": [],
        "questions": [],
        "resources": _resources(),
        "revision": 1,
        "updated_at": _timestamp(),
        "initial_events": [],
    }


def _record_activity(project):
    """Seed navigable discussions, observations, and questions in time order."""
    for card in project["nodes"]:
        for comment in card["comments"]:
            event = {
                "entity_id": card["id"],
                "kind": "comment.add",
                "actor": comment["author"],
                "summary": comment["body"],
                "payload": {"node_id": card["id"], "node_ids": [card["id"]],
                            "comment_id": comment["id"],
                            "data": {"node_id": card["id"], "body": comment["body"]}},
                "created_at": comment["created_at"],
            }
            if comment["author"] == "user":
                replies = [reply for reply in card["comments"]
                           if reply["author"] == "agent" and reply["created_at"] >= comment["created_at"]]
                if replies:
                    event["read_at"] = replies[0]["created_at"]
                    event["response"] = replies[0]["body"]
                    if card["status"] == "complete":
                        event["acted_at"] = replies[0]["created_at"]
            project["initial_events"].append(event)
        if card["role"] == "experiment" and card["status"] in {"running", "repairing", "complete", "failed", "held"}:
            data = {key: card[key] for key in (
                "id", "status", "progress", "change_summary", "observed_at", "metrics",
            ) if key in card}
            project["initial_events"].append({
                "entity_id": card["id"],
                "kind": "node.update",
                "actor": "agent",
                "summary": card["title"] + " · " + card["status"],
                "payload": {"node_ids": [card["id"]], "data": data},
                "created_at": card["observed_at"],
            })
    for question in project["questions"]:
        question["created_at"] = _timestamp(3)
        data = {key: question[key] for key in ("id", "node_id", "prompt", "options", "topic")}
        project["initial_events"].append({
            "entity_id": question["id"],
            "kind": "question.create",
            "actor": "agent",
            "summary": question["prompt"],
            "payload": {"node_ids": [question["node_id"]], "data": data},
            "created_at": question["created_at"],
        })
    project["initial_events"].sort(key=lambda event: event["created_at"])
    return project


def _research():
    project = _project(
        "research-demo", "Learning with less", "research",
        "Selective augmentation, checkpoint reuse, and robustness. All evidence in this workspace is simulated.",
    )
    project["groups"] = [{
        "id": "checkpoint-branch", "title": "Colleague checkpoints",
        "x": 25, "y": 740, "width": 925, "height": 360,
        "collapsed": False, "color": "sage", "revision": 1,
    }]
    project["nodes"] = [
        _card(
            "research-reference", "reference", "Augmentation policy",
            "RandAugment provides a reference for the fixed-policy comparison.",
            40, 35, width=245, height=185, status="complete",
            url="https://arxiv.org/abs/1909.13719",
            links=[{"label": "Read the paper", "url": "https://arxiv.org/abs/1909.13719"}],
            fields=[{"label": "Authors", "value": "Cubuk et al."}],
        ),
        _card(
            "research-data", "data", "A fixed image cohort",
            "1,200 training images, 12 classes, and a subject-level validation split.",
            45, 325, width=265, height=215, status="complete", host_id="studio",
            metrics=[_metric("Validation images", 360)],
            fields=[{"label": "Server", "value": "192.0.2.10 · simulated"},
                    {"label": "Path", "value": "/data/image_cohort/fixed_split/"},
                    {"label": "Checks", "value": "Subject overlap 0 · duplicates 0"}],
            links=[{"label": "Study design", "url": "/demo/robustness.svg"}],
        ),
        _card(
            "research-baseline", "experiment", "Baseline training",
            "Fixed augmentation, 30 epochs, three seeds.",
            425, 245, width=290, height=275, status="complete", host_id="studio",
            metrics=[_metric("Mean accuracy", 79.4, "%", [56.1, 67.3, 72.4, 76.8, 78.6, 79.4])],
            progress={"current": 3, "total": 3, "label": "seeds"},
            fields=[{"label": "Seed range", "value": "78.9–79.9%"},
                    {"label": "Config example", "value": "experiments/baseline/config.json"}],
            comments=_conversation("research-baseline", "Use the same split for every branch.",
                                   "The split and three seeds are fixed.", 12),
        ),
        _card(
            "research-selective", "experiment", "Selective augmentation",
            "Target stronger transforms at underrepresented acquisition groups.",
            870, 65, width=300, height=290, status="complete", host_id="studio",
            baseline_id="research-baseline", parent_id="research-baseline",
            change_summary="Apply augmentation selectively by acquisition group.",
            metrics=[_metric("Mean accuracy", 81.8, "%", [57.8, 69.1, 75.6, 79.2, 80.9, 81.8],
                             baseline_value=79.4, baseline_label="Fixed augmentation")],
            fields=[{"label": "Seed range", "value": "81.0–82.3%"}],
            comments=_conversation("research-selective", "Is the improvement consistent?",
                                   "All three seeds improve. New-camera data comes next.", 8),
        ),
        _card(
            "research-robustness", "experiment", "Unseen acquisition group",
            "The new-camera comparison is paused for a review of its validation examples.",
            1325, 30, width=285, height=280, status="held", host_id="cluster",
            baseline_id="research-baseline", parent_id="research-selective",
            change_summary="Keep training fixed and change the evaluation acquisition group.",
            metrics=[_metric("Partial accuracy", 74.6, "%", baseline_value=73.8,
                             baseline_label="Same acquisition group")],
            progress={"current": 18, "total": 30, "label": "epochs · seed 1/3"},
            fields=[{"label": "Reference accuracy", "value": "73.8% on the unseen group"},
                    {"label": "Planned evaluation", "value": "Three seeds · same examples per method"}],
            comments=_conversation("research-robustness", "Please keep the failure examples comparable."),
        ),
        _card(
            "research-strong", "experiment", "Stronger transforms",
            "The higher-strength branch failed during the second training run.",
            875, 430, width=285, height=285, status="failed", host_id="pool-02",
            baseline_id="research-baseline", parent_id="research-baseline",
            change_summary="Increase transform magnitude and use a larger effective batch.",
            metrics=[_metric("Peak GPU memory", 76.8, "GB", direction="down")],
            progress={"current": 1, "total": 3, "label": "seeds complete"},
            fields=[{"label": "Failure", "value": "GPU memory exceeded at batch size 64"},
                    {"label": "Preserved evidence", "value": "First-seed outputs and the failure trace"}],
            comments=_conversation("research-strong", "Keep the failed attempt visible.",
                                   "Its trace is preserved and linked to the repair.", 6),
        ),
        _card(
            "research-repair", "experiment", "Repair the stronger branch",
            "Reduce the physical batch while preserving the effective batch.",
            1335, 425, width=305, height=290, status="repairing", host_id="pool-02",
            baseline_id="research-strong", parent_id="research-strong",
            change_summary="Use batch size 16 and four-step gradient accumulation.",
            progress={"current": 7, "total": 30, "label": "epochs"},
            metrics=[_metric("Peak GPU memory", 42.1, "GB", direction="down",
                             baseline_value=76.8, baseline_label="Failed configuration")],
            fields=[{"label": "Recovery check", "value": "Finite loss with memory within allocation"}],
            observed_at=_timestamp(0),
            agent_activity={"state": "responding", "observed_at": _timestamp(0)},
            comments=_conversation("research-repair", "Can we keep the effective batch unchanged?",
                                   "Yes. I am checking the accumulated-gradient run.", 2),
        ),
        _card(
            "research-checkpoints", "data", "Colleague checkpoints",
            "Fifteen read-only source models are indexed with their training provenance.",
            60, 810, width=295, height=245, status="complete", host_id="pool-05",
            group_id="checkpoint-branch",
            metrics=[_metric("Checkpoints indexed", 15)],
            fields=[{"label": "Server", "value": "192.0.2.35 · simulated"},
                    {"label": "Path", "value": "/shared/colleagues/image_models/"},
                    {"label": "Manifest", "value": "15 sources · architectures and licenses checked"},
                    {"label": "Untuned reference mean", "value": "72.3% · matched evaluation cohort"}],
            comments=_conversation("research-checkpoints", "Use copies of my colleagues' checkpoints.",
                                   "The source collection is read-only.", 10),
        ),
        _card(
            "research-finetune", "experiment", "Fine-tune the collection",
            "Fine-tune and evaluate each source model on the same fixed cohort.",
            565, 790, width=325, height=295, status="running", host_id="cluster",
            group_id="checkpoint-branch", baseline_id="research-checkpoints",
            parent_id="research-checkpoints",
            change_summary="Fine-tune each imported model using the selected augmentation recipe.",
            metrics=[_metric("Completed models mean", 80.6, "%", [72.3, 75.8, 78.4, 80.6],
                             baseline_value=72.3, baseline_label="Matched untuned models")],
            progress={"current": 3, "total": 15, "label": "models evaluated"},
            fields=[{"label": "Output path", "value": "/runs/colleague_finetuning/"}],
            observed_at=_timestamp(0),
            agent_activity={"state": "responding", "observed_at": _timestamp(0)},
            comments=_conversation("research-finetune", "How many models have finished?",
                                   "Three are evaluated. The fourth is training.", 1),
        ),
        _card(
            "research-overview", "overview", "Working manuscript",
            "The verified gain is 2.4 points. Robustness defines the next claim.",
            1820, 75, width=300, height=265, status="complete",
            metrics=[_metric("Verified accuracy", 81.8, "%", baseline_value=79.4,
                             baseline_label="Baseline training")],
            attachments=[_attachment("sample-manuscript.pdf", "application/pdf", "Working manuscript.pdf")],
            links=[{"label": "Read manuscript", "url": "/demo/sample-manuscript.pdf"}],
            fields=[{"label": "Evidence status", "value": "Illustrative manuscript · simulated results"}],
            comments=_conversation("research-overview", "Keep the claims close to the evidence.",
                                   "The draft scopes the finding to the fixed split.", 7),
        ),
        _card(
            "research-feedback", "note", "Check the acquisition shift",
            "A reliable result on a new camera matters more to me than another split-specific gain.",
            1815, 445, width=290, height=220,
            comments=_conversation("research-feedback", "Which branch tests this most directly?"),
        ),
    ]
    project["edges"] = [
        _edge("research-data", "research-baseline", "fixed split", "input"),
        _edge("research-reference", "research-selective", "policy reference", "input",
              source_side="right", target_side="top", target_offset=0.35),
        _edge("research-baseline", "research-selective", "select by group",
              source_offset=0.2, target_offset=0.65),
        _edge("research-baseline", "research-strong", "increase strength",
              source_offset=0.8, target_offset=0.35),
        _edge("research-selective", "research-robustness", "change acquisition group"),
        _edge("research-strong", "research-repair", "repair memory failure"),
        _edge("research-checkpoints", "research-finetune", "source models", "input"),
        _edge("research-selective", "research-finetune", "reuse recipe", "input",
              source_side="bottom", target_side="top", source_offset=0.25, target_offset=0.8),
        _edge("research-selective", "research-overview", "supports current claim", "evidence",
              source_side="top", target_side="top", source_offset=0.65, target_offset=0.35),
        _edge("research-feedback", "research-robustness", "requests this check", "guidance",
              source_side="top", target_side="right", source_offset=0.25, target_offset=0.7),
    ]
    project["questions"] = [
        {
            "id": "writing-style", "node_id": "research-overview", "topic": "Writing preference",
            "status": "open", "answer": None,
            "prompt": "Which passage sounds closer to your manuscript style?",
            "options": ["Passage A", "Passage B", "I would rewrite both"],
            "examples": [
                {"label": "Passage A", "text": "Selective augmentation increased mean accuracy from 79.4% to 81.8% across three seeds. Robustness under new acquisition conditions remains under evaluation."},
                {"label": "Passage B", "text": "Across three seeds, the selective policy achieved a 2.4-point improvement. We next examine how this benefit changes under unseen acquisition conditions."},
            ],
        },
        {
            "id": "repair-review", "node_id": "research-repair", "topic": "Repair decision",
            "status": "open", "answer": None,
            "prompt": "Should the repaired run retain the original effective batch size?",
            "options": ["Yes", "Compare both choices", "Explain the tradeoff"],
        },
    ]
    return _record_activity(project)


def _competition():
    project = _project(
        "competition-demo", "Forecasting the next hour", "competition",
        "A simulated forecasting challenge with visible branches and fixed rolling validation.",
    )
    project["groups"] = [{
        "id": "error-analysis", "title": "Weekend errors",
        "x": 1050, "y": 590, "width": 760, "height": 310,
        "collapsed": False, "color": "sage", "revision": 1,
    }]
    project["nodes"] = [
        _card(
            "competition-data", "data", "Hourly demand series",
            "80 series with chronological feature cutoffs and fixed evaluation windows.",
            35, 230, width=260, height=220, status="complete", host_id="studio",
            metrics=[_metric("Training observations", "1.1M")],
            fields=[{"label": "Server", "value": "192.0.2.10 · simulated"},
                    {"label": "Path", "value": "/data/forecasting/hourly/"}],
        ),
        _card(
            "competition-protocol", "note", "Four rolling windows",
            "Compare every candidate on the same windows and a 30-minute compute budget.",
            55, 535, width=265, height=180, status="complete",
            fields=[{"label": "Metric", "value": "Mean absolute error · lower is better"}],
        ),
        _card(
            "competition-calendar", "data", "Holiday calendar",
            "An independent calendar source adds day-type context to each series.",
            350, 45, width=250, height=185, status="complete",
            fields=[{"label": "Coverage", "value": "All training and evaluation dates"},
                    {"label": "Checks", "value": "Dates aligned to each series' local timezone"}],
        ),
        _card(
            "competition-baseline", "experiment", "Seasonal baseline",
            "Repeat the previous week's hour with a fitted scale correction.",
            420, 310, width=285, height=265, status="complete", host_id="mac",
            metrics=[_metric("Mean MAE", 0.213, trend=[0.231, 0.218, 0.211, 0.213], direction="down")],
            comments=_conversation("competition-baseline", "Keep a simple reference throughout.",
                                   "This baseline remains in every comparison.", 11),
        ),
        _card(
            "competition-features", "experiment", "Lags + calendar",
            "Add recent demand and calendar features to the seasonal reference.",
            860, 115, width=300, height=285, status="complete", host_id="studio",
            baseline_id="competition-baseline", parent_id="competition-baseline",
            change_summary="Add lag features, weekday, hour, and holiday context.",
            metrics=[_metric("Mean MAE", 0.184, trend=[0.208, 0.197, 0.189, 0.184], direction="down",
                             baseline_value=0.213, baseline_label="Seasonal baseline")],
            comments=_conversation("competition-features", "Did every validation window improve?",
                                   "Yes. Weekend error is still the largest slice.", 6),
        ),
        _card(
            "competition-residual", "experiment", "Residual correction",
            "Evaluate a small residual model over the fixed rolling windows.",
            1315, 220, width=305, height=300, status="running", host_id="pool-03",
            baseline_id="competition-features", parent_id="competition-features",
            change_summary="Fit a residual model on top of the lag-and-calendar prediction.",
            metrics=[_metric("Preview-slice MAE", 0.179, trend=[0.197, 0.188, 0.183, 0.179],
                             direction="down", baseline_value=0.182,
                             baseline_label="Lags + calendar · same preview slice")],
            fields=[{"label": "Live metric", "value": "A fixed preview slice shared by both candidates"}],
            progress={"current": 2, "total": 4, "label": "validation windows"},
            observed_at=_timestamp(0),
            agent_activity={"state": "responding", "observed_at": _timestamp(0)},
            comments=_conversation("competition-residual", "Can this replace the current best?",
                                   "I will compare all four windows before deciding.", 2),
        ),
        _card(
            "competition-weekends", "experiment", "Weekend error slices",
            "Compare the largest weekend errors before choosing another feature.",
            1090, 650, width=300, height=230, status="planned", group_id="error-analysis",
            baseline_id="competition-features", parent_id="competition-features",
            change_summary="Evaluate by day type and inspect twelve representative forecasts.",
            fields=[{"label": "Current weekend MAE", "value": "0.216 · simulated"}],
        ),
        _card(
            "competition-feedback", "note", "The weekend still looks unstable",
            "Please inspect the error pattern before spending the next hour on another model.",
            1475, 650, width=290, height=220, group_id="error-analysis",
            comments=_conversation("competition-feedback", "Are holidays responsible for the worst cases?"),
        ),
        _card(
            "competition-overview", "overview", "Current best setup",
            "Lags and calendar features lead the completed four-window comparison.",
            1770, 80, width=300, height=255, status="complete",
            metrics=[_metric("Verified MAE", 0.184, direction="down", baseline_value=0.213,
                             baseline_label="Seasonal baseline")],
            fields=[{"label": "Evidence", "value": "Four rolling windows · fixed budget"}],
            comments=_conversation("competition-overview", "Show verified scores here.",
                                   "Partial results stay on their experiment cards.", 9),
        ),
        _card(
            "competition-ensemble", "experiment", "Blend the two forecasts",
            "Try a small blend only after the residual comparison finishes.",
            1760, 440, width=285, height=225, status="planned",
            baseline_id="competition-features", parent_id="competition-residual",
            change_summary="Blend the fixed best model with its residual-correction branch.",
        ),
    ]
    project["edges"] = [
        _edge("competition-data", "competition-baseline", "time-series input", "input"),
        _edge("competition-protocol", "competition-baseline", "fixed evaluation", "guidance",
              source_side="right", target_side="bottom", target_offset=0.35),
        _edge("competition-calendar", "competition-features", "day-type context", "input"),
        _edge("competition-baseline", "competition-features", "add features"),
        _edge("competition-features", "competition-residual", "correct residuals"),
        _edge("competition-features", "competition-weekends", "inspect remaining errors",
              source_side="bottom", target_side="top"),
        _edge("competition-feedback", "competition-weekends", "requests inspection", "guidance",
              source_side="left", target_side="right"),
        _edge("competition-features", "competition-overview", "best completed score", "evidence",
              source_side="top", target_side="left"),
        _edge("competition-residual", "competition-ensemble", "candidate for blending"),
    ]
    project["questions"] = [
        {
            "id": "competition-budget", "node_id": "competition-weekends", "topic": "Search budget",
            "status": "open", "answer": None,
            "prompt": "How should the next hour of the budget be used?",
            "options": ["Inspect weekend errors", "Try another model", "Strengthen validation"],
        },
        {
            "id": "competition-priority", "node_id": "competition-overview", "topic": "Selection criterion",
            "status": "open", "answer": None,
            "prompt": "Would you accept a better mean score if the worst window gets worse?",
            "options": ["Yes", "Prefer stable performance", "Show the comparison first"],
        },
    ]
    return _record_activity(project)


def _application():
    project = _project(
        "application-demo", "Fieldnotes", "application",
        "A simulated local notebook project with performance and reliability branches.",
    )
    project["groups"] = [{
        "id": "recovery-branch", "title": "Dependable saving",
        "x": 360, "y": 610, "width": 1210, "height": 360,
        "collapsed": False, "color": "sage", "revision": 1,
    }]
    project["nodes"] = [
        _card(
            "app-screen", "file", "Collection view",
            "An interface sketch for the current visual direction.",
            35, 45, width=300, height=250, status="complete",
            attachments=[_attachment("fieldnotes.svg", "image/svg+xml", "Collection view.svg")],
            links=[{"label": "Open the concept", "url": "/demo/fieldnotes.svg"}],
        ),
        _card(
            "app-fixture", "data", "A collection of 10,000 notes",
            "A fixed collection with long entries, empty notes, and image attachments.",
            35, 400, width=275, height=220, status="complete", host_id="mac",
            metrics=[_metric("Notes", 10000)],
            fields=[{"label": "Attachments", "value": "480 sample images"},
                    {"label": "Purpose", "value": "Repeatable timing and recovery checks"}],
        ),
        _card(
            "app-baseline", "experiment", "Opening the collection",
            "Creating off-screen rows dominates the initial opening time.",
            450, 230, width=285, height=270, status="complete", host_id="mac",
            metrics=[_metric("Open time p95", 860, "ms", [910, 882, 875, 868, 860], "down")],
            fields=[{"label": "Sample", "value": "30 launches on the same hardware profile"}],
            comments=_conversation("app-baseline", "Measure the whole opening experience.",
                                   "The timer ends when the first note is usable.", 12),
        ),
        _card(
            "app-virtual-list", "experiment", "Render visible rows",
            "Create rows for the visible collection area and retain scroll position.",
            880, 100, width=300, height=285, status="complete", host_id="mac",
            baseline_id="app-baseline", parent_id="app-baseline",
            change_summary="Replace eager row creation with a virtualized collection list.",
            metrics=[_metric("Open time p95", 118, "ms", [860, 490, 241, 143, 118], "down",
                             baseline_value=860, baseline_label="Eager row creation")],
            comments=_conversation("app-virtual-list", "Does selection survive reopening?",
                                   "Selection and scroll restoration passed the checks.", 7),
        ),
        _card(
            "app-keyboard", "experiment", "Complete the keyboard path",
            "Exercise creating, finding, editing, and moving a note from the keyboard.",
            1340, 70, width=290, height=240, status="planned",
            baseline_id="app-baseline", parent_id="app-virtual-list",
            change_summary="Check focus behavior after collection virtualization.",
            fields=[{"label": "Acceptance", "value": "Visible focus through every primary action"}],
            comments=_conversation("app-keyboard", "Include closing dialogs with Escape."),
        ),
        _card(
            "app-feedback", "note", "Saving should feel dependable",
            "A quiet receipt should confirm that an edit has reached local storage.",
            405, 685, width=285, height=250, group_id="recovery-branch",
            comments=_conversation("app-feedback", "What happens if I close the app immediately?",
                                   "The interrupted-save branch reproduces that case.", 5),
        ),
        _card(
            "app-recovery", "experiment", "Interrupt a save",
            "One interruption scenario exposed an edit that had yet to reach disk.",
            820, 665, width=300, height=280, status="failed", host_id="mac",
            group_id="recovery-branch",
            metrics=[_metric("Scenarios passed", 23, baseline_value=24, baseline_label="Required scenarios")],
            progress={"current": 24, "total": 24, "label": "scenarios checked"},
            fields=[{"label": "Failure", "value": "Close immediately after receiving the save receipt"},
                    {"label": "Receipt latency p95", "value": "9.1 ms · receipt before durable write"}],
            comments=_conversation("app-recovery", "Preserve the smallest failing example.",
                                   "The close-after-receipt sequence is reproducible.", 4),
        ),
        _card(
            "app-repair", "experiment", "Confirm durable saves",
            "Issue the receipt after the transaction reaches durable local storage.",
            1225, 645, width=310, height=305, status="repairing", host_id="mac",
            group_id="recovery-branch", baseline_id="app-recovery", parent_id="app-recovery",
            change_summary="Move save acknowledgment after the durable transaction boundary.",
            metrics=[_metric("Receipt latency p95", 18.6, "ms", [34, 28, 24, 20.1, 18.6], "down",
                             baseline_value=9.1, baseline_label="Receipt before durable write")],
            progress={"current": 18, "total": 24, "label": "recovery scenarios"},
            observed_at=_timestamp(0),
            agent_activity={"state": "responding", "observed_at": _timestamp(0)},
            comments=_conversation("app-repair", "Will this affect typing responsiveness?",
                                   "Typing stays immediate. I am checking receipt timing.", 2),
        ),
        _card(
            "app-overview", "overview", "A calm place for field notes",
            "Collection opening is faster. Durable saving is the current delivery focus.",
            1810, 160, width=305, height=260, status="complete",
            metrics=[_metric("Open time p95", 118, "ms", direction="down",
                             baseline_value=860, baseline_label="Original collection")],
            fields=[{"label": "Delivery goal", "value": "Fast, dependable local note-taking"}],
            comments=_conversation("app-overview", "Finish the dependable basics first.",
                                   "Saving and keyboard access are the next milestones.", 9),
        ),
    ]
    project["edges"] = [
        _edge("app-fixture", "app-baseline", "repeatable input", "input"),
        _edge("app-screen", "app-virtual-list", "visual direction", "guidance",
              source_side="right", target_side="top", target_offset=0.3),
        _edge("app-baseline", "app-virtual-list", "render visible rows"),
        _edge("app-virtual-list", "app-keyboard", "verify focus behavior"),
        _edge("app-feedback", "app-recovery", "defines interruption case", "guidance"),
        _edge("app-fixture", "app-recovery", "recovery fixture", "input",
              source_side="bottom", target_side="top"),
        _edge("app-recovery", "app-repair", "repair receipt timing"),
        _edge("app-virtual-list", "app-overview", "verified improvement", "evidence",
              source_side="top", target_side="top"),
        _edge("app-repair", "app-overview", "delivery requirement", "evidence",
              source_side="right", target_side="bottom"),
    ]
    project["questions"] = [
        {
            "id": "app-save-feedback", "node_id": "app-repair", "topic": "Interaction preference",
            "status": "open", "answer": None,
            "prompt": "How should a completed save appear in the interface?",
            "options": ["A small status icon", "A brief text label", "Show both options"],
        },
        {
            "id": "app-priority", "node_id": "app-overview", "topic": "Delivery priority",
            "status": "open", "answer": None,
            "prompt": "Should recovery and keyboard access be completed before rich text formatting?",
            "options": ["Yes", "Formatting comes first", "Unsure"],
        },
    ]
    return _record_activity(project)


def build_projects():
    """Create independent fixture objects for seeding or an explicit demo reset."""
    return [_research(), _competition(), _application()]
