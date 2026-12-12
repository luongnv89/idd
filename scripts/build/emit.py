#!/usr/bin/env python3
"""Flattened skill emission and repo-root promotion."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .agents import _render_agent_body
from .closure import _scan_logical_refs
from .common import (
    BANNER_TMPL,
    BuildError,
    HUMAN_DOCS_DIR,
    OUTPUT_SKILL_MD,
    SHARED_REFERENCE_CITE_RE,
    SHARED_REFERENCE_NAME_RE,
    SOURCE_SKILL_MD,
    _abort,
    _copy_binary,
    _is_text_file,
    _read_text,
    _sorted_iterdir,
    _strip_urls,
    _walk_files,
    _write_text,
)
from .doc_slimming import _slim_doc_for_skill
from .rewriting import _rewrite_for_standalone


def _emit_flattened_skill(
    src: Path,
    skill_root: Path,
    out_dir: Path,
    agents: set[str],
    docs: set[str],
    scripts: set[str],
    conventions: dict[str, str] | None = None,
    config_defaults: dict[str, object] | None = None,
) -> None:
    """Copy authored skill content to out_dir, copy transitive deps under
    out_dir/references/, rewrite logical refs throughout."""
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    # Copy authored content (rewriting text files).
    for f in _walk_files(skill_root):
        rel = f.relative_to(skill_root)
        # The skill folder is what gets installed and loaded, so it holds agent
        # files only: the human README under docs/ stays in the source tree.
        if rel.parts[0] == HUMAN_DOCS_DIR:
            continue
        dst_rel = Path(OUTPUT_SKILL_MD) if rel == Path(SOURCE_SKILL_MD) else rel
        dst = out_dir / dst_rel
        if _is_text_file(f):
            text = _read_text(f)
            _write_text(dst, _rewrite_for_standalone(text))
        else:
            _copy_binary(f, dst)

    # Copy transitive shared agents (banner + inlined conventions + rewrite).
    # Issue #245: agent bodies use the agent-prompt rewrite (absolute repo
    # URLs), never skill-relative paths — they are injected into subagents
    # whose working directory is the target repo.
    for name in sorted(agents):
        src_path = src / "shared" / "agents" / name
        dst_path = out_dir / "references" / "agents" / name
        text = _read_text(src_path)
        banner = BANNER_TMPL.format(rel=f"src/shared/agents/{name}")
        body = _render_agent_body(Path(name).stem, text, conventions)
        _write_text(dst_path, banner + body)

    # Copy transitive runtime docs (banner + rewrite). Runtime docs live at
    # top-level docs/ post-#81 consolidation.
    for name in sorted(docs):
        src_path = src.parent / "docs" / name
        dst_path = out_dir / "references" / "docs" / name
        text = _slim_doc_for_skill(
            name, _read_text(src_path), skill_root.name, skill_root, config_defaults
        )
        banner = BANNER_TMPL.format(rel=f"docs/{name}")
        _write_text(dst_path, banner + _rewrite_for_standalone(text))

    # Copy transitive shared scripts verbatim. No banner: a .py file has no
    # HTML comment form, and byte-identity with the source is what makes the
    # shipped copy auditable. Provenance lives in each script's docstring.
    for name in sorted(scripts):
        _copy_binary(
            src / "shared" / "scripts" / name,
            out_dir / "references" / "scripts" / name,
        )

    _emit_shared_references(src, skill_root, out_dir)


def _emit_shared_references(src: Path, skill_root: Path, out_dir: Path) -> None:
    """Copy each cited src/shared/references/<name>.md into the skill, verbatim.

    A skill gets `<name>.md` when one of its authored text files cites
    `references/<name>.md`. The copy is byte-identical to the source: no banner
    and no rewrite. A shared reference is a closure leaf, so it must carry no
    logical reference the build would have to resolve. A source tree without
    the directory (a fixture build) emits nothing.
    """
    shared_dir = src / "shared" / "references"
    if not shared_dir.is_dir():
        return
    for entry in _sorted_iterdir(shared_dir):
        if entry.is_dir() or not SHARED_REFERENCE_NAME_RE.fullmatch(entry.name):
            _abort(
                f"src/shared/references/{entry.name} is not a flat "
                "lowercase-hyphen .md file"
            )
        if any(_scan_logical_refs(_read_text(entry))):
            _abort(
                f"shared reference '{entry.name}' carries a logical reference "
                "(a skill token, shared agent, runtime doc or shared script); "
                "it is copied verbatim and never rewritten"
            )
        if (skill_root / "references" / entry.name).exists():
            _abort(
                f"skill '{skill_root.name}' authors references/{entry.name}, "
                f"which collides with src/shared/references/{entry.name}"
            )
    cited: set[str] = set()
    for f in _walk_files(skill_root):
        if _is_text_file(f):
            cited.update(SHARED_REFERENCE_CITE_RE.findall(_strip_urls(_read_text(f))))
    for name in sorted(cited):
        if (shared_dir / name).is_file():
            _copy_binary(shared_dir / name, out_dir / "references" / name)


def _emit_plugin_manifest(src: Path, out_skills: Path) -> None:
    """Emit the Claude Code plugin manifest into the skills tree (issue #492).

    `skills/` is the plugin root: the marketplace entry installs it through a
    `git-subdir` source, so a plugin install copies only the built skills and
    never the rest of the repository. The manifest is authored once at
    `src/plugin/plugin.json` and copied byte-identical to
    `<out>/skills/.claude-plugin/plugin.json` — the one hand-kept copy is the
    source, never the emitted file. `src/plugin/README.md` is copied the same
    way to `<out>/skills/README.md`: the Claude plugin directory requires a
    README in the plugin folder and shows it as the listing description.
    `src/plugin/icon.png` goes to `<out>/skills/.claude-plugin/icon.png`, the
    directory's default listing-icon path. A source tree without them (a fixture build) emits nothing.
    """
    manifest = src / "plugin" / "plugin.json"
    if manifest.is_file():
        _copy_binary(manifest, out_skills / ".claude-plugin" / "plugin.json")
    readme = src / "plugin" / "README.md"
    if readme.is_file():
        _copy_binary(readme, out_skills / "README.md")
    icon = src / "plugin" / "icon.png"
    if icon.is_file():
        _copy_binary(icon, out_skills / ".claude-plugin" / "icon.png")


    catalog_path = out_skills.parent / ".agents" / "plugins" / "marketplace.json"
    catalog_path.unlink(missing_ok=True)
    overlay_path = src / "plugin" / "codex.json"
    if overlay_path.is_file():
        canonical = json.loads(manifest.read_text())
        overlay = json.loads(overlay_path.read_text())
        # Identity and release metadata have one authoring source.
        codex = {key: canonical[key] for key in
                 ("name", "version", "author", "homepage", "repository", "license", "keywords")}
        codex.update(description=overlay["description"],
                     skills=["./" + p.name for p in sorted(out_skills.iterdir())
                             if (p / "SKILL.md").is_file()])
        codex["interface"] = dict(overlay["interface"],
                                  developerName=canonical["author"]["name"],
                                  websiteURL=canonical["homepage"])
        _write_text(out_skills / ".codex-plugin" / "plugin.json",
                    json.dumps(codex, indent=2) + "\n")
        claude_market_path = src.parent / ".claude-plugin" / "marketplace.json"
        if claude_market_path.is_file():
            claude_market = json.loads(claude_market_path.read_text())
            entry = next(item for item in claude_market["plugins"] if item["name"] == canonical["name"])
            if entry["version"] != canonical["version"] or entry["source"]["ref"] != "v" + canonical["version"]:
                raise BuildError("plugin version and Claude marketplace release pin disagree; update release metadata together")
            catalog = {"name": canonical["name"], "interface": {"displayName": "IDD"},
                       "plugins": [{"name": canonical["name"],
                                    "source": {"source": "git-subdir", "url": canonical["repository"] + ".git",
                                               "path": "./skills", "ref": entry["source"]["ref"]},
                                    "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                                    "category": codex["interface"]["category"]}]}
            _write_text(out_skills.parent / ".agents" / "plugins" / "marketplace.json",
                        json.dumps(catalog, indent=2) + "\n")


def _emit_repo_root_skills(repo_root: Path, out_skills: Path) -> None:
    """Mirror flattened skills to repo-root skills/ for ASM repo URL installs.

    ASM's standard repository installer discovers skills from top-level
    skills/<name>/ directories. Keep src/ as the authoring tree and dist/skills/
    for backward-compatible subpath installs, then publish the same
    self-contained skill packages at repo root so users can run:

      asm install https://github.com/luongnv89/idd

    and select all or any specific skill using ASM's built-in picker.
    """
    root_skills = repo_root / "skills"
    if root_skills.exists():
        shutil.rmtree(root_skills)
    shutil.copytree(out_skills, root_skills)
    catalog = out_skills.parent / ".agents" / "plugins" / "marketplace.json"
    if catalog.is_file():
        _copy_binary(catalog, repo_root / ".agents" / "plugins" / "marketplace.json")
