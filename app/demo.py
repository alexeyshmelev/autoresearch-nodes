"""Load fresh preview workspaces backed by measured local evidence.

The original observations, inputs, numerical checkpoints, figures, source
snapshots, and reproduction commands are packaged beside the workspace data.
Recorded replay belongs to its dedicated preview card. Scientific execution
records retain their completed state and observation timestamps.
"""

import json
from pathlib import Path


EVIDENCE_WORKSPACES = Path(__file__).resolve().parent.parent / "web" / "demo" / "evidence" / "projects.json"


def build_projects():
    """Return independent documents for explicit seeding of the evidence demos."""
    with EVIDENCE_WORKSPACES.open(encoding="utf-8") as handle:
        projects = json.load(handle)
    if not isinstance(projects, list) or not projects:
        raise ValueError("The measured demo workspace bundle is missing its project records.")
    # The captured records refer to the original machine's generation folder.
    # Resolve those paths to the bundled evidence without changing the records
    # preserved in projects.json or its measured-data manifest.
    marker = "/local/revision3/evidence/"

    def resolve_paths(value):
        if isinstance(value, dict):
            return {key: resolve_paths(item) for key, item in value.items()}
        if isinstance(value, list):
            return [resolve_paths(item) for item in value]
        if isinstance(value, str) and marker in value:
            relative = value.split(marker, 1)[1]
            return str(EVIDENCE_WORKSPACES.parent / relative)
        return value

    projects = resolve_paths(projects)
    return projects
