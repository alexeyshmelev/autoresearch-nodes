"""The supported local collaboration API and initial-adoption policy."""

from . import VERSION
from .fields import FIELD_CATALOG


NODE_CONTENT_FIELDS = {
    "id", "type", "role", "title", "body", "status", "size", "x", "y", "width", "height",
    "group_id", "host_id", "baseline_id", "parent_id", "change_summary", "metrics", "fields",
    "tags", "links", "url", "attachments", "paths", "presentation", "table",
    "primary_attachment_id", "preview_url", "image_url", "observed_at", "agent_activity",
    "progress", "replay",
}
EDGE_FIELDS = {"source", "target", "source_anchor", "target_anchor", "label", "relation", "proposed"}
GROUP_FIELDS = {"id", "title", "color", "x", "y", "width", "height", "collapsed"}
CARD_DEFAULT_DIMENSIONS = {
    "compact": {"width": 260, "height": 165},
    "medium": {"width": 300, "height": 280},
    "large": {"width": 380, "height": 410},
}
SETTINGS_FIELDS = {"language", "reduce_motion", "default_node_size", "field_visibility", "codebase_optimization_enabled"}
VIEWPORT_FIELDS = {"x", "y", "zoom", "width", "height", "saved"}
RESOURCE_FIELDS = {
    "id", "name", "kind", "connection", "location", "address", "observed_at", "allocation",
    "cpu_percent", "cpu_logical", "memory_used_gb", "memory_total_gb", "gpu", "simulated",
    "observation_scope", "source_url", "disk", "repository",
}
ACTION_FIELDS = {
    "run.publish": {"run_key", "title", "sources", "evidence_folder", "node"},
    "node.create": NODE_CONTENT_FIELDS | {"comments"},
    "node.update": NODE_CONTENT_FIELDS | {"hold_requested"},
    "node.progress": {"id", "progress", "metrics", "status", "observed_at", "change_summary"},
    "node.evidence.add": {"id", "paths", "links", "change_summary"},
    "node.archive": {"id"},
    "node.set_paused": {"id", "paused"},
    "node.rate": {"id", "rating"},
    "edge.create": EDGE_FIELDS,
    "edge.update": EDGE_FIELDS | {"id"},
    "edge.delete": {"id"},
    "group.create": GROUP_FIELDS | {"members"},
    "group.update": GROUP_FIELDS | {"collect_enclosed"},
    "group.delete": {"id"},
    "project.update": {"name", "kind", "description", "settings", "viewport"},
    "adoption.ready": {"summary"},
    "layout.update": {"nodes", "groups", "drag_view"},
    "comment.add": {"id", "node_id", "body"},
    "hold.request": {"id", "node_id", "requested"},
    "question.create": {"node_id", "prompt", "topic", "options", "examples"},
    "question.answer": {"id", "answer"},
    "question.close": {"id", "reason"},
    "resource.upsert": RESOURCE_FIELDS,
    "attachment.remove": {"node_id", "attachment_id"},
    "attachment.preview_request": {"node_id", "attachment_id"},
    "attachment.preview_ready": {"node_id", "attachment_id", "preview_attachment_id"},
    "event.ack": {"ids", "status", "response"},
}
NESTED_FIELDS = {
    "run_source": {"source", "relation", "label", "proposed"},
    "metrics": {"label", "name", "value", "unit", "trend", "direction", "baseline_value", "baseline_label"},
    "fields": {"kind", "label", "value"},
    "links": {"label", "url"},
    "comments": {"id", "body", "author", "created_at"},
    "attachments": {"id", "name", "mime", "size", "url", "created_at", "preview_status", "preview_url",
                    "preview_mime", "preview_attachment_id", "preview_requested_at", "preview_observed_at",
                    "preview_event_id", "preview_read_at", "preview_acted_at"},
    "progress": {"current", "total", "label"},
    "agent_activity": {"state", "observed_at"},
    "table": {"columns", "rows", "source_path", "source_url"},
    "table_column": {"key", "label", "kind"},
    "replay": {"kind", "frames", "cursor", "playing", "loop", "source_url", "source_path"},
    "replay_frame": {"run_id", "phase", "metrics", "progress", "recorded_at"},
    "path": {"label", "name", "value", "path"},
    "anchor": {"side", "offset"},
    "gpu": {"name", "free", "total", "utilization_percent", "memory_used_gb", "memory_total_gb"},
    "disk": {"path", "scope", "observed_at", "total_bytes", "used_bytes", "free_bytes", "limitations"},
    "repository": {"path", "scope", "observed_at", "allocated_bytes", "logical_bytes", "status",
                   "scan_in_progress", "scanned_entries", "excluded_paths", "excluded_count",
                   "limitations", "scan_duration_seconds"},
    "question_choice": {"label", "text", "body"},
    "group_member": {"id", "expected_revision", "x", "y"},
    "node_layout": {"id", "x", "y", "width", "height", "group_id", "expected_revision"},
    "group_layout": {"id", "x", "y", "width", "height", "expected_revision"},
}
ADOPTION_POLICY = {
    "setting": "settings.codebase_optimization_enabled",
    "default": False,
    "readiness": "adoption.initial_graph_ready",
    "readiness_action": "adoption.ready",
    "enable_actor": "user",
    "initial_adoption": "Read the existing project and build its graph while preserving its source, configuration and documents.",
    "setup_metadata": "Bootstrap copies the local wrapper and adds narrow Git exclusions for it.",
    "optimization_scope": "Framework-led restructuring, refactoring and codebase optimization require current supervisor opt-in after graph readiness.",
    "explicit_chat_scope": "Explicitly requested, scoped chat changes retain their existing authorization.",
    "agent_check": "Read the current workspace setting before each framework-led codebase optimization step.",
    "enforcement": "Workflow policy and caller-role checks in the local API. The agent remains responsible for obeying it during filesystem operations.",
    "import_behavior": "Every imported workspace starts with codebase optimization disabled.",
}


def api_contract():
    return {
        "version": VERSION,
        "briefing": {
            "route": "/api/projects/{id}/briefing",
            "sections": ["overview","walkthrough","changes","work","results","problems","clarify","all","figures",
                         "folders","folder","folder_routes","files","resources","card","inputs","outputs","rows",
                         "fields","attachments","questions"],
            "paging": "offset advances through pages of 12. Use focus with a card or folder ID.",
            "questions": "Use focus for a card and include_answered=1 to retrieve earlier responses.",
            "changes": "Optional since is a timezone-aware timestamp. Counts describe cards with recorded updates.",
            "canvas": "/api/projects/{id}/canvas?focus={node_id}",
            "walkthrough": "Order key steps with walkthrough:1, walkthrough:2 and subsequent numeric tags.",
        },
        "teaching_feedback": {
            "questions": "Use question.create with a specific prompt, optional choices and a node_id for a card question. Default choices are Yes, No and Not sure. question.answer also records the response in the card conversation. Close obsolete unanswered questions with question.close and a reason.",
            "rating": "The supervisor uses node.rate with id, rating (like or dislike), and expected_revision. A substantive agent node.update reopens rating. Read the rating event and acknowledge it after addressing the feedback.",
            "inbox": "GET /api/projects/{id}/inbox returns unread agent comments and questions. POST ids from this inbox to record that the supervisor opened or read those messages.",
            "check": "Legacy clients can still POST a comprehension response. It records feedback without creating a question.",
            "memory": "GET /api/projects/{id}/memory returns the separately stored Markdown for style and workflow preferences, capped at 10 MB. POST key, instruction, actor and source_event_id or chat_reference to edit. Supply expected_revision to replace an existing instruction. Empty instruction retires the rule.",
            "retention": "The live graph keeps a bounded working copy of resolved conversations and questions. Open exchanges and the audit record remain available.",
            "visits": "POST /api/projects/{id}/visits with node_id when the supervisor opens a card. Visits are portable and independent of research activity.",
            "scope": "Comprehension belongs to the particular card. Project guidance is a compact set of explicitly interpreted instructions on a separate card.",
        },
        "live_figures": {
            "route": "POST /api/projects/{id}/figures/{node_id} with raw raster bytes, MIME content type and actor=agent.",
            "query": ["slot", "name", "source_data", "expected_revision", "pin_previous"],
            "editions": "Digest-identical retries reuse the current edition. Pin the previous edition to keep it on the card. Distinct observed bytes remain available to snapshots and audit records.",
        },
        "file_trees": {
            "sync": "POST /api/projects/{id}/storage-maps with actor=agent. Initial adoption publishes one Project tree card automatically.",
            "recorded": "The files briefing groups current evidence paths by storage host.",
            "tree": "GET /api/projects/{id}/file-tree returns a shallow tree of project names or recorded locations as structured entries and plain text.",
            "artifact_preview": "GET /api/projects/{id}/artifact-preview?path=... previews a bounded image, PDF or text file inside the owning directory. Hidden paths and symbolic links are excluded.",
            "directory": "GET /api/projects/{id}/directory supports folder and after on the owning local instance. It lists names inside the project and does not follow symbolic links.",
        },
        "action_request_fields": ["action", "actor", "data", "expected_revision"],
        "actions": {action: {"fields": sorted(fields)} for action, fields in ACTION_FIELDS.items()},
        "node_fields": sorted(NODE_CONTENT_FIELDS),
        "canvas_history": "Add canvas:history to a completed card's tags to retire it from the current canvas. Preserve its other tags and check its current dependencies and unresolved feedback. The card stays available in search and the saved layout.",
        "node_server_fields": ["number", "revision", "created_at", "updated_at", "run_key", "field_revisions", "field_revision_base", "rating"],
        "publication": {
            "action": "run.publish", "required": ["run_key", "title", "evidence_folder"],
            "sources": "At most 100 source relationships. Card and edges commit together; paused inputs reject the whole publication.",
            "node": "Optional node content except id and title. The dashboard assigns position near inputs and manages grouping.",
            "retry": "Same project/run_key and identical JSON content returns the original receipt. Changed content conflicts. Imported run keys remain reserved; inspect their cards before publishing.",
        },
        "compact_response": "POST actions?receipt=1 omits the full project and returns project_id, project_revision, entity identity/revision and event_ids. Existing callers retain full responses.",
        "safe_updates": {"node.progress": "Only execution measurements and short change_summary; requires observed_at. Evidence and attachments remain untouched.",
                         "node.evidence.add": "Requires expected_revision; append paths by path identity and links by URL, preserving existing entries and attachments."},
        "queries": {
            "search": "GET /api/projects/{id}/nodes/search?q=&run_key=&status=&source=&evidence_path=&after=0&limit=50&include_archived=1; cursor is the last card number, maximum limit 200.",
            "inputs": "GET /api/projects/{id}/nodes/{reference}/inputs?after=0&limit=50; returns card evidence and direct incoming relationships with current source eligibility. Cursor is an offset; reread on project revision change.",
            "events": "GET /api/projects/{id}/events?summary=1&after=0&limit=100&through=&actor=&node=; ascending IDs, bounded at 200. Preserve through across pages and then resume from next_cursor. Query unresolved=1 separately from after=0 to retain older guidance. No read acknowledges input.",
            "event": "GET /api/projects/{id}/events/{event_id} returns the complete saved audit event.",
        },
        "nested_fields": {name: sorted(fields) for name, fields in NESTED_FIELDS.items()},
        "settings_fields": sorted(SETTINGS_FIELDS),
        "viewport_fields": sorted(VIEWPORT_FIELDS),
        "card_default_dimensions": CARD_DEFAULT_DIMENSIONS,
        "group_collection": {
            "action": "group.update",
            "request_field": "collect_enclosed",
            "trigger": "When requested, collect after width or height increases, or a collapsed group reopens.",
            "eligibility": "Active ungrouped cards fully inside the expanded group rectangle, including its boundary.",
            "membership": "Existing memberships and card positions are preserved. Collection records each changed membership atomically.",
        },
        "field_catalog": FIELD_CATALOG,
        "adoption_policy": ADOPTION_POLICY,
        "legacy_records": "Existing extension fields remain readable and portable. New writes use the documented field set.",
        "node_references": "Relationships use graph edges and ancestry identifiers. Supporting links reference papers, datasets and files.",
        "canvas_layout": "The dashboard places new cards and groups idle experiments. The supervisor can arrange the canvas through layout and group actions. Agent content writes leave canvas positions and group membership to the dashboard.",
        "telemetry": "Live CPU, RAM, GPU and storage observations belong to resources. Card metrics describe measured task outcomes.",
        "storage_observations": "Disk and repository objects declare path, scope and observed_at. Byte values are nonnegative integers or null when unavailable. Partial repository measurements are lower bounds.",
    }
