"""Upgrade only managed framework files, retaining project data and local changes."""

import ast
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import sqlite3
import uuid


MANIFEST = "framework.json"
JOURNAL = "framework-upgrade.json"


def digest(path):
    if not path.exists():
        return None
    if not path.is_file() or path.is_symlink():
        raise ValueError("Expected a regular framework file: " + str(path))
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def read_json(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def write_json(path, value):
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with temporary.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def framework_version(root):
    """Read the version literal without executing copied or customized code."""
    path = root / "app/__init__.py"
    if not path.is_file():
        from app import VERSION
        return VERSION
    for statement in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(statement, ast.Assign) and any(isinstance(target, ast.Name) and target.id == "VERSION"
                                                    for target in statement.targets):
            value = ast.literal_eval(statement.value)
            if isinstance(value, str) and all(part.isdigit() for part in value.split(".")):
                return value
    raise ValueError("The framework version must be a numeric version literal: " + str(path))


def inventory(root, items):
    files = {}
    for name in items:
        path = root / name
        if not path.exists() or path.is_symlink():
            raise ValueError("The template is incomplete or contains symbolic links: " + str(path))
        paths = [path] if path.is_file() else sorted(path.rglob("*"))
        for candidate in paths:
            if candidate.is_symlink():
                raise ValueError("Template files must not use symbolic links: " + str(candidate))
            if "__pycache__" in candidate.relative_to(root).parts or candidate.name == ".DS_Store":
                continue
            if candidate.is_file():
                files[candidate.relative_to(root).as_posix()] = digest(candidate)
    return {"version": framework_version(root), "files": files}


def record_install(destination, items):
    record = inventory(destination, items)
    write_json(destination / "local" / MANIFEST, record)
    return record


def safe_path(root, relative, items):
    path = PurePosixPath(relative)
    if (path.is_absolute() or ".." in path.parts or not path.parts
            or path.parts[0] not in items or path.as_posix() != relative):
        raise ValueError("Invalid managed framework path: " + str(relative))
    target = root / relative
    for parent in [target, *target.parents]:
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError("Framework upgrades do not follow symbolic links: " + str(parent))
    return target


def validate_instance(destination):
    if destination.is_symlink() or not destination.is_dir():
        raise ValueError("An existing .autoresearch instance must be a local directory.")
    runtime = destination / "local"
    if runtime.is_symlink() or not runtime.is_dir():
        raise ValueError("The instance local storage must be a local directory.")
    for name in ("instance.json", "autoresearch.sqlite3", MANIFEST, JOURNAL, "start.lock", "upgrade.lock", "upgrades"):
        if (runtime / name).is_symlink():
            raise ValueError("Instance metadata cannot use symbolic links: " + name)
    metadata = read_json(runtime / "instance.json")
    if (not isinstance(metadata, dict) or not isinstance(metadata.get("project_id"), str)
            or not isinstance(metadata.get("project_root"), str)):
        raise ValueError("The existing instance has no valid project identity.")
    database = runtime / "autoresearch.sqlite3"
    if not database.is_file():
        raise ValueError("The existing instance database is missing. Do not initialize over it.")
    connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    try:
        found = connection.execute("SELECT 1 FROM projects WHERE id = ?", (metadata["project_id"],)).fetchone()
    finally:
        connection.close()
    if not found:
        raise ValueError("The saved project identity does not exist in the instance database.")
    return metadata


def installed_manifest(destination):
    path = destination / "local" / MANIFEST
    if path.is_file():
        manifest = read_json(path)
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
            raise ValueError("The installed framework inventory is invalid.")
        return manifest
    version = framework_version(destination)
    catalog = read_json(Path(__file__).with_name("framework_baselines.json"))
    if version not in catalog:
        raise ValueError("No trusted inventory exists for framework " + version + ". Preserve this instance and reconcile its files before upgrading.")
    return {"version": version, "files": catalog[version]}


def plan_upgrade(source, destination, items):
    current = installed_manifest(destination)
    desired = inventory(source, items)
    if tuple(map(int, current["version"].split("."))) > tuple(map(int, desired["version"].split("."))):
        raise ValueError("This instance is newer than the master. A downgrade is not an upgrade.")
    operations, preserved, conflicts = [], [], []
    for relative in sorted(set(current["files"]) | set(desired["files"])):
        path = safe_path(destination, relative, items)
        before, after, baseline = digest(path), desired["files"].get(relative), current["files"].get(relative)
        if before == after:
            continue
        if before != baseline:
            # A changed local file remains authoritative when upstream did not change.
            # Local documentation and skills remain active even when both sides changed.
            if after == baseline or relative.startswith("skills/") or relative in ("AGENTS.md", "README.md"):
                preserved.append(relative)
            else:
                conflicts.append(relative)
            continue
        operations.append({"path": relative, "before": before, "after": after})
    if conflicts:
        raise ValueError("Framework upgrade needs reconciliation; local code changes were preserved: " + ", ".join(conflicts))
    return current, desired, operations, preserved


def replace_file(source, destination, scratch):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, scratch)
    with scratch.open("rb") as stream:
        os.fsync(stream.fileno())
    os.replace(scratch, destination)


def recover_upgrade(destination, items):
    runtime = destination / "local"
    journal_path = runtime / JOURNAL
    if not journal_path.is_file():
        return False
    journal = read_json(journal_path)
    if journal.get("status") != "applying":
        return False
    backup_relative = PurePosixPath(journal["backup"])
    if len(backup_relative.parts) != 2 or backup_relative.parts[0] != "upgrades" or ".." in backup_relative.parts:
        raise ValueError("The interrupted upgrade has an invalid backup location.")
    backup = runtime / str(backup_relative)
    if backup.is_symlink() or (runtime / "upgrades").is_symlink():
        raise ValueError("Upgrade backups cannot use symbolic links.")
    for name, expected in journal.get("metadata_after", {}).items():
        if name not in (MANIFEST, "instance.json"):
            raise ValueError("Invalid metadata in the interrupted upgrade.")
        previous = backup / name
        before = read_json(previous) if previous.is_file() else None
        now = read_json(runtime / name) if (runtime / name).is_file() else None
        if now != before and now != expected:
            raise ValueError("An interrupted upgrade conflicts with later metadata changes: " + name)
    for operation in journal["operations"]:
        target = safe_path(destination, operation["path"], items)
        if digest(target) not in (operation["before"], operation["after"]):
            raise ValueError("An interrupted upgrade conflicts with a later edit: " + operation["path"])
    for operation in reversed(journal["operations"]):
        target = safe_path(destination, operation["path"], items)
        if operation["before"] is None:
            target.unlink(missing_ok=True)
        else:
            original = backup / "previous" / operation["path"]
            if digest(original) != operation["before"]:
                raise ValueError("The interrupted upgrade backup failed verification: " + operation["path"])
            replace_file(original, target, backup / "restore.tmp")
    for name in (MANIFEST, "instance.json"):
        previous = backup / name
        if previous.is_file():
            replace_file(previous, runtime / name, backup / "restore.tmp")
        elif name == MANIFEST:
            (runtime / name).unlink(missing_ok=True)
    journal["status"] = "rolled_back"
    write_json(journal_path, journal)
    return True


def apply_upgrade(source, destination, items, project_root, metadata, current, desired, operations, preserved):
    runtime = destination / "local"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    backup = runtime / "upgrades" / stamp
    backup.mkdir(parents=True)
    for name in (MANIFEST, "instance.json"):
        if (runtime / name).is_file():
            shutil.copy2(runtime / name, backup / name)
    connection = sqlite3.connect(runtime / "autoresearch.sqlite3")
    snapshot = sqlite3.connect(backup / "autoresearch.sqlite3")
    try:
        connection.backup(snapshot)
    finally:
        snapshot.close()
        connection.close()
    for operation in operations:
        relative = operation["path"]
        for folder, origin, checksum in (("previous", destination, operation["before"]),
                                         ("incoming", source, operation["after"])):
            if checksum is None:
                continue
            path = backup / folder / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origin / relative, path)
            if digest(path) != checksum:
                raise ValueError("Framework file changed while preparing the upgrade: " + relative)
    # Keep incoming skill/doc revisions for review without replacing local preferences.
    for relative in preserved:
        if relative in desired["files"]:
            path = backup / "incoming" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / relative, path)
    updated_metadata = dict(metadata, project_root=str(project_root), template_source=str(source),
                            framework_version=desired["version"], local_only=True)
    journal = {"status": "applying", "backup": backup.relative_to(runtime).as_posix(),
               "from_version": current["version"], "to_version": desired["version"],
               "operations": operations, "preserved_customizations": preserved,
               "metadata_after": {"instance.json": updated_metadata, MANIFEST: desired}}
    write_json(runtime / JOURNAL, journal)
    try:
        for operation in operations:
            target = safe_path(destination, operation["path"], items)
            if digest(target) != operation["before"]:
                raise ValueError("A framework file changed during the upgrade: " + operation["path"])
            if operation["after"] is None:
                target.unlink()
            else:
                replace_file(backup / "incoming" / operation["path"], target, backup / "replace.tmp")
        write_json(runtime / "instance.json", updated_metadata)
        write_json(runtime / MANIFEST, desired)
        journal["status"] = "complete"
        write_json(runtime / JOURNAL, journal)
    except Exception:
        recover_upgrade(destination, items)
        raise
    return {"status": "upgraded" if operations else "resumed", "from_version": current["version"],
            "version": desired["version"], "backup": str(backup),
            "changed_files": [item["path"] for item in operations], "preserved_customizations": preserved}


def resume_instance(source, destination, items, request, running_server, stop_server, no_start=False):
    """Prepare an existing instance; the caller starts its copied entry afterward."""
    metadata = validate_instance(destination)
    runtime = destination / "local"
    with (runtime / "upgrade.lock").open("a") as upgrade_lock, (runtime / "start.lock").open("a") as start_lock:
        fcntl.flock(upgrade_lock, fcntl.LOCK_EX)
        fcntl.flock(start_lock, fcntl.LOCK_EX)
        active = running_server(runtime)
        if not active and (runtime / "server.json").is_file():
            record = read_json(runtime / "server.json")
            try:
                health = request(record["url"], "/api/health")
            except (OSError, ValueError, KeyError):
                health = None
            if health and health.get("pid") == record.get("pid"):
                raise ValueError("The saved dashboard is still running from another location. Stop that verified dashboard before resuming a moved instance.")
            pid = record.get("pid")
            if isinstance(pid, int) and pid > 0:
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    pass
                except PermissionError:
                    raise ValueError("The saved dashboard process cannot be verified. Preserve it and resolve its identity before upgrading.")
                else:
                    raise ValueError("The saved dashboard process is alive but its identity cannot be verified. Resolve it before upgrading.")
        journal = read_json(runtime / JOURNAL) if (runtime / JOURNAL).is_file() else {}
        interrupted = journal.get("status") == "applying"
        if interrupted and active:
            raise ValueError("Stop the verified local dashboard before recovering its interrupted framework upgrade.")
        recovered = recover_upgrade(destination, items)
        if recovered:
            metadata = validate_instance(destination)
        current, desired, operations, preserved = plan_upgrade(source, destination, items)
        relocated = Path(metadata["project_root"]).resolve() != destination.parent.resolve()
        changed = bool(operations or current != desired or relocated
                       or not (runtime / MANIFEST).exists())
        if active and changed:
            if no_start:
                raise ValueError("The dashboard is running. Stop it before a --no-start upgrade, or resume without --no-start to restart only this dashboard.")
            stop_server(runtime)
        if changed:
            result = apply_upgrade(source, destination, items, destination.parent, metadata, current, desired, operations, preserved)
        else:
            result = {"status": "resumed", "version": desired["version"],
                      "changed_files": [], "preserved_customizations": preserved}
        result.update(project_id=metadata["project_id"], recovered_interruption=recovered,
                      relocated=relocated, restart_required=bool(active and changed))
        if current["version"] != desired["version"]:
            result["graph_review"] = "Apply the installed research-dashboard skill to the existing graph. Verify connected steps, grouping, evidence previews and open decisions before resuming."
        if active:
            result["previous_server"] = active
        return result
