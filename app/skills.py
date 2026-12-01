"""Workspace-scoped skill descriptions and read-only Markdown source access."""

import json
from pathlib import Path, PurePosixPath
import re

from .store import APIError, require_text


TEXT_EXTENSIONS = {".md", ".txt", ".yaml", ".yml", ".json", ".toml", ".py", ".sh", ".ps1", ".r", ".csv", ".tsv"}
TEXT_LIMIT = 4 * 1024 * 1024


def skill_metadata(content, fallback):
    name, description = fallback, ""
    if content.startswith("---\n"):
        frontmatter = content.split("---", 2)[1]
        for key in ("name", "description"):
            match = re.search(r"^" + key + r":\s*(.*)$", frontmatter, re.MULTILINE)
            if match is None:
                continue
            value = match.group(1).strip()
            if value in {">", "|", ">-", "|-"}:
                remaining = frontmatter[match.end():].splitlines()
                continuation = []
                for line in remaining:
                    if line and not line[0].isspace():
                        break
                    if line.strip():
                        continuation.append(line.strip())
                value = " ".join(continuation)
            elif value.startswith('"') and value.endswith('"'):
                try:
                    value = json.loads(value)
                except ValueError:
                    value = value[1:-1]
            elif value.startswith("'") and value.endswith("'"):
                value = value[1:-1].replace("''", "'")
            if key == "name":
                name = value or fallback
            else:
                description = value
    if not description:
        paragraphs = re.split(r"\n\s*\n", content)
        description = next((paragraph.strip().replace("\n", " ") for paragraph in paragraphs
                            if paragraph.strip() and not paragraph.lstrip().startswith(("#", "---", "```"))), "")
    return name, description


class SkillLibrary:
    def __init__(self, application_root, runtime_dir):
        root = Path(application_root).resolve()
        workspace = root
        metadata = Path(runtime_dir) / "instance.json"
        if metadata.is_file() and not metadata.is_symlink():
            try:
                declared = json.loads(metadata.read_text(encoding="utf-8")).get("project_root")
                if isinstance(declared, str) and Path(declared).is_dir():
                    workspace = Path(declared).resolve()
            except (OSError, ValueError):
                pass
        candidates = [
            ("workspace-agents", workspace / ".agents" / "skills", "Workspace .agents/skills"),
            ("workspace-codex", workspace / ".codex" / "skills", "Workspace .codex/skills"),
            ("skills", root / "skills", "Bundled skills"),
        ]
        self.roots = {key: (path.resolve(), label) for key, path, label in candidates
                      if path.is_dir() and not path.is_symlink() and not path.parent.is_symlink()}

    def listing(self):
        catalog = {}
        bundled_entries = []
        def directory_entries(directory, root, prefix, origin):
            entries = []
            for item in sorted(directory.iterdir(), key=lambda path: (not path.is_dir(), path.name.lower())):
                if item.name.startswith(".") or item.name in {"__pycache__", "node_modules"} or item.is_symlink():
                    continue
                path = prefix + "/" + item.relative_to(root).as_posix()
                if item.is_dir():
                    children = directory_entries(item, root, prefix, origin)
                    if children:
                        entries.append({"name": item.name, "path": path, "type": "directory", "children": children})
                    entrypoint = item / "SKILL.md"
                    if entrypoint.is_file() and not entrypoint.is_symlink() and entrypoint.stat().st_size <= TEXT_LIMIT:
                        try:
                            content = entrypoint.read_text(encoding="utf-8")
                        except (UnicodeError, OSError):
                            continue
                        name, description = skill_metadata(content, item.name)
                        identity = name.casefold()
                        if identity in catalog:
                            catalog[identity]["origins"].append(origin)
                        else:
                            catalog[identity] = {"name": name, "description": description, "path": path,
                                                 "entrypoint": path + "/SKILL.md", "source": prefix,
                                                 "origin": origin, "origins": [origin]}
                elif item.is_file() and item.suffix.lower() in TEXT_EXTENSIONS:
                    entries.append({"name": item.name, "path": path, "type": "file", "size": item.stat().st_size})
            return entries
        for prefix, (root, origin) in self.roots.items():
            entries = directory_entries(root, root, prefix, origin)
            if prefix == "skills":
                bundled_entries = entries
        return {"root": "skills", "entries": bundled_entries,
                "skills": sorted(catalog.values(), key=lambda item: item["name"].casefold())}

    def read(self, requested_path):
        requested_path = require_text(requested_path, "path", 2000)
        relative = PurePosixPath(requested_path)
        if not requested_path or relative.is_absolute() or ".." in relative.parts or "\\" in requested_path or "\0" in requested_path:
            raise APIError(403, "Choose a file inside a workspace skills library")
        prefix = relative.parts[0] if relative.parts[0] in {"skills", "workspace-agents", "workspace-codex"} else "skills"
        parts = relative.parts[1:] if relative.parts[0] == prefix else relative.parts
        if not parts or any(part.startswith(".") for part in parts):
            raise APIError(403, "Choose a visible file inside a skills library")
        if prefix not in self.roots:
            raise APIError(404, "This workspace skills library is unavailable")
        root, origin = self.roots[prefix]
        path = root
        for part in parts:
            path = path / part
            if path.is_symlink():
                raise APIError(403, "Skill file links are unavailable")
        try:
            path = path.resolve(strict=True)
            path.relative_to(root)
        except (FileNotFoundError, NotADirectoryError):
            raise APIError(404, "Skill file was not found")
        except (ValueError, RuntimeError):
            raise APIError(403, "Choose a file inside a skills library")
        if not path.is_file():
            raise APIError(404, "Skill file was not found")
        if path.suffix.lower() not in TEXT_EXTENSIONS:
            raise APIError(415, "This library file is available as source text only")
        size = path.stat().st_size
        if size > TEXT_LIMIT:
            raise APIError(413, "This source file exceeds the 4 MB reading limit")
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise APIError(415, "This file does not contain UTF-8 source text")
        return {"path": prefix + "/" + path.relative_to(root).as_posix(), "name": path.name,
                "content": content, "size": size, "origin": origin}
