"""Curated card sections and typed supporting fields shared with the dashboard."""

FIELD_CATALOG = [
    {"kind": kind, "label": label, "value_type": value_type, "default_visible": True, "description": description}
    for kind, label, value_type, description in (
        ("summary", "Summary", "section", "The question, finding or next decision explained on the card."),
        ("metrics", "Metrics", "section", "Measured values, comparisons and recorded trends."),
        ("progress", "Progress", "section", "Completed work against a stated total."),
        ("table", "Table", "section", "Structured comparisons with declared columns and original values."),
        ("image", "Primary image", "section", "The selected figure or screenshot shown prominently."),
        ("attachments", "Attachments", "section", "Local evidence files and their requested previews."),
        ("links", "Links", "section", "References to supporting sources and related material."),
        ("discussion", "Discussion", "section", "Supervisor guidance, agent replies and exact read receipts."),
        ("status", "Status", "section", "The last recorded execution state and its observation age."),
        ("execution", "Execution", "section", "The resource and allocation associated with this work."),
        ("storage", "Storage path", "text", "Where the underlying data or result is stored."),
        ("size", "Size", "text", "The storage footprint or scale of the input."),
        ("count", "Count", "number", "The number of samples, records or evaluated cases."),
        ("format", "Format", "text", "The file or record format needed to use the evidence."),
        ("shape", "Shape", "text", "Dimensions of a dataset, tensor or other structured input."),
        ("dtype", "Data type", "text", "The numeric or record representation used by the work."),
        ("split", "Data split", "text", "The train, validation or test partition behind a result."),
        ("method", "Method", "text", "The technique or hypothesis evaluated by this work."),
        ("version", "Version", "text", "The implementation or dataset identifier needed for reproduction."),
        ("model", "Model", "text", "The model or architecture used in the experiment."),
        ("parameters", "Parameters", "text", "A concise description of the values varied in an experiment."),
        ("duration", "Duration", "text", "Measured time spent running or evaluating the work."),
        ("timestamp", "Timestamp", "timestamp", "When the evidence was produced or last verified."),
        ("configuration", "Configuration", "text", "The saved experiment definition or configuration path."),
        ("logs", "Logs", "text", "The location of retained execution diagnostics."),
        ("notes", "Notes", "text", "Relevant context that helps interpret this specific record."),
    )
]
FIELD_KINDS = {field["kind"] for field in FIELD_CATALOG}
PRESENTATIONS = {"metrics", "table", "image", "summary"}
