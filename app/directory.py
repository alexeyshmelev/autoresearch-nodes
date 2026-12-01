"""List names and preview bounded artifacts in the owning project directory."""
from contextlib import ExitStack
from heapq import nsmallest
import json
import os
from pathlib import Path, PurePosixPath
import stat

from .store import APIError


EXCLUDED = {".git", ".autoresearch"}
PAGE_SIZE = 30
ARTIFACT_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif", ".pdf": "application/pdf",
    ".md": "text/plain", ".txt": "text/plain", ".log": "text/plain",
    ".csv": "text/csv", ".tsv": "text/plain", ".json": "text/plain",
}


def owning_directory(runtime, project_id):
    runtime = Path(runtime)
    metadata = runtime / "instance.json"
    if runtime.parent.name != ".autoresearch" or not metadata.is_file() or metadata.is_symlink():
        return None
    try:
        info = json.loads(metadata.read_text(encoding="utf-8"))
        root = runtime.parent.parent.resolve()
        if info.get("project_id") == project_id and info.get("project_root") == str(root):
            return root
    except (OSError, ValueError, AttributeError):
        pass
    return None


def directory_page(root, folder="", after="", *, limit=PAGE_SIZE, folders_first=False, include_hidden=True):
    if root is None:
        raise APIError(404, "This workspace has recorded locations only")
    path = PurePosixPath(folder)
    if path.is_absolute() or ".." in path.parts or any(p in EXCLUDED for p in path.parts) or "\x00" in folder:
        raise APIError(400, "Choose a folder inside this project")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        with ExitStack() as handles:
            fd = os.open(root, flags)
            handles.callback(os.close, fd)
            for name in path.parts:
                fd = os.open(name, flags, dir_fd=fd)
                handles.callback(os.close, fd)
            with os.scandir(fd) as entries:
                # A large results directory costs one scan and at most one page of names in memory.
                matches = ((entry.name, entry.is_dir(follow_symlinks=False), entry.is_symlink())
                           for entry in entries if entry.name > after and entry.name not in EXCLUDED
                           and (include_hidden or not entry.name.startswith(".")))
                order = (lambda item: (not item[1], item[0].casefold(), item[0])) if folders_first else None
                chosen = nsmallest(limit + 1, matches, key=order)
    except (OSError, ValueError):
        raise APIError(404, "This project folder is unavailable")
    return {"folder": str(path) if path.parts else "", "root":str(root),
            "items":[{"name":n, "directory":d, "link":l} for n,d,l in chosen[:limit]],
            "next":chosen[limit-1][0] if len(chosen) > limit else None}


def read_artifact(root, location, *, head=False):
    """Read one previewable file from the owning directory through checked descriptors."""
    if root is None:
        raise APIError(404, "This workspace does not own a local project directory")
    path = PurePosixPath(location)
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError:
            raise APIError(404, "This file is outside the project directory") from None
    if not path.parts or any(part.startswith('.') for part in path.parts) or '\x00' in location:
        raise APIError(404, "This file is outside the project’s visible files")
    mime = ARTIFACT_TYPES.get(path.suffix.lower())
    if not mime:
        raise APIError(415, "Attach a PDF, image or text preview for this format")
    limit = 1024 * 1024 if mime.startswith('text/') else 32 * 1024 * 1024
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        with ExitStack() as handles:
            parent = os.open(root, directory_flags)
            handles.callback(os.close, parent)
            for part in path.parts[:-1]:
                parent = os.open(part, directory_flags, dir_fd=parent)
                handles.callback(os.close, parent)
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, 'rb') as file:
                info = os.fstat(file.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise APIError(404, "This location is not a regular file")
                size = info.st_size
                if size > limit:
                    raise APIError(413, "This file exceeds the preview size limit")
                content = b'' if head else file.read(limit + 1)
                if len(content) > limit:
                    raise APIError(413, "This file exceeds the preview size limit")
    except (OSError, ValueError):
        raise APIError(404, "This file is unavailable in the project directory") from None
    return mime, size if head else len(content), content


def tree_text(structure):
    """Retain the plain text representation for existing clients."""
    if not structure:
        return ""
    lines = [structure["name"] + ("/" if structure["kind"] == "folder" else "")]

    def append(items, prefix):
        for index, item in enumerate(items):
            branch, indent = ("└── ", "    ") if index == len(items) - 1 else ("├── ", "│   ")
            suffix = {"folder": "/", "link": " ↗"}.get(item["kind"], "")
            lines.append(prefix + branch + item["name"] + suffix)
            if item.get("children"):
                append(item["children"], prefix + indent)

    append(structure["children"], "")
    return "\n".join(lines)


def local_tree(root, *, structured=False):
    """Return a shallow, bounded tree of names from the project's own directory."""
    def list_entries(folder, limit, expand_children):
        page = directory_page(root, folder, limit=limit, folders_first=True, include_hidden=False)
        entries = []
        for entry in page["items"]:
            kind = "folder" if entry["directory"] else "link" if entry["link"] else "file"
            item = {"name": entry["name"], "kind": kind}
            if expand_children and entry["directory"]:
                child = "/".join(part for part in (folder, entry["name"]) if part)
                try:
                    item["children"] = list_entries(child, 4, False)
                except APIError:
                    item["children"] = [{"name": "Unavailable", "kind": "unavailable"}]
            entries.append(item)
        if page["next"] is not None:
            entries.append({"name": "…", "kind": "more"})
        return entries

    structure = {"name": root.name, "kind": "folder", "children": list_entries("", 16, True)}
    return structure if structured else tree_text(structure)


def recorded_tree(storage, *, structured=False):
    """Represent recorded locations when a graph has no owned directory to inspect."""
    from itertools import chain
    paths = nsmallest(256, chain.from_iterable(storage.values()))
    branches = {}
    for path in paths:
        parts = PurePosixPath(path.replace("\\", "/")).parts
        branch = branches
        for part in (p for p in parts if p not in ("/", "//", ".")):
            branch = branch.setdefault(part, {})
    # Omit the shared storage prefix so the first interesting folders fit the card.
    while len(branches) == 1:
        single = next(iter(branches.values()))
        if not single:
            break
        branches = single
    def list_entries(folder, limit, expand_children):
        names = sorted(folder, key=lambda name: (not bool(folder[name]), name.casefold(), name))[:limit]
        entries = []
        for name in names:
            child = folder[name]
            item = {"name": name, "kind": "folder" if child else "file"}
            if child and expand_children:
                item["children"] = list_entries(child, 4, False)
            entries.append(item)
        if len(folder) > len(names):
            entries.append({"name": "…", "kind": "more"})
        return entries

    structure = {"name": "Recorded project paths", "kind": "recorded", "children": list_entries(branches, 16, True)} if branches else None
    return structure if structured else tree_text(structure)
