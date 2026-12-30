#!/usr/bin/env python3
"""Writes the release notes: our own text in both languages, then the mods that changed since the last tag.

  changelog.py [--to v0.2.0] [--from v0.1.0]     prints Markdown. Without --from it uses the tag before --to
"""
import argparse
import json
import subprocess
import tomllib

import mods
import packlib as p

TEXT = {
    "en": {"title": "English", "added": "Added", "removed": "Removed", "updated": "Updated", "none": "No mod changes.",
           "mods": "Mods since {}", "first": "Mods in this version", "loader": "NeoForge {} to {}"},
    "pt-br": {"title": "Português", "added": "Adicionados", "removed": "Removidos", "updated": "Atualizados",
              "none": "Nenhum mod mudou.", "mods": "Mods desde a {}", "first": "Mods desta versão",
              "loader": "NeoForge {} para {}"},
}


def git(*args):
    r = subprocess.run(["git", *args], cwd=p.ROOT, capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def previous_tag(ref):
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", f"{ref}^")
    return tag.strip() if tag else None


def at(ref):
    """(lock file, NeoForge version) as they were at a git ref."""
    lock, pack = git("show", f"{ref}:{p.LOCK}"), git("show", f"{ref}:pack.toml")
    if pack is None:
        raise p.PackError(f"{ref} has no pack.toml")
    return json.loads(lock or "{}"), tomllib.loads(pack)["versions"]["neoforge"]


def compare(old, new):
    by_name = lambda lock: lambda slug: lock[slug]["name"].lower()
    only = lambda s: "" if len(new[s].get("packs", p.SITES)) == 2 else f" ({mods.SITE_NAMES[new[s]['packs'][0]]})"
    added = [f"{new[s]['name']} {new[s]['version']}{only(s)}" for s in sorted(new.keys() - old.keys(), key=by_name(new))]
    removed = [old[s]["name"] for s in sorted(old.keys() - new.keys(), key=by_name(old))]
    updated = [f"{new[s]['name']}: {old[s]['version']} → {new[s]['version']}"
               for s in sorted(new.keys() & old.keys(), key=by_name(new)) if old[s]["version"] != new[s]["version"]]
    return added, removed, updated


def section(language, notes, since, changes, loaders):
    t = TEXT[language]
    out = [f"## {t['title']}", "", notes.strip(), "", f"### {t['mods'].format(since) if since else t['first']}", ""]
    if since and loaders[0] != loaders[1]:
        out += [f"- {t['loader'].format(*loaders)}", ""]
    if not since:
        return out + [f"- {x}" for x in changes[0]] + [""]
    if not any(changes):
        return out + [t["none"], ""]
    for title, rows in zip((t["added"], t["removed"], t["updated"]), changes):
        if rows:
            out += [f"**{title}**", "", *(f"- {x}" for x in rows), ""]
    return out


def write(ref, since):
    new, new_loader = at(ref)
    old, old_loader = at(since) if since else ({}, new_loader)
    version = tomllib.loads(git("show", f"{ref}:pack.toml"))["version"]
    out = []
    for language in TEXT:
        path = f"docs/changelog/v{version}.{language}.md"
        notes = git("show", f"{ref}:{path}")
        if not notes:
            raise p.PackError(f"{path} is missing")
        out += section(language, notes, since, compare(old, new), (old_loader, new_loader))
    return "\n".join(out).strip() + "\n"


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--to", default="HEAD")
    parser.add_argument("--from", dest="since")
    args = parser.parse_args()
    print(write(args.to, args.since or previous_tag(args.to)), end="")
    return 0


if __name__ == "__main__":
    p.main(run)
