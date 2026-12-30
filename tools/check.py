#!/usr/bin/env python3
"""The checks that run on every push. Exits 1 and lists every problem.

  check.py [--main] [--online]

  --main    also refuse anything that belongs only on dev, such as a Forgeweave test build
  --online  also ask Modrinth and CurseForge whether every pinned file is still there (see mods.py verify)
"""
import argparse
import json
import os
import re
import shutil
import tempfile
import tomllib
from collections import defaultdict
from pathlib import Path

import checar_teclas
import mods as modtool
import packlib as p

KEYS, KEY_MAP = checar_teclas.SAIDA, modtool.KEY_MAP
PLACEHOLDER = re.compile(r"%(?:\d+\$)?[a-zA-Z%]")
LANGUAGES = ("en_us", "pt_br")
BINARY_SUFFIXES = (".jar", ".zip", ".class", ".exe", ".dll", ".so", ".mrpack", ".litemod")


def check_index(root, files):
    """packwiz refresh must not change anything."""
    with tempfile.TemporaryDirectory() as tmp:
        copy_tree(root, files, tmp)
        p.packwiz(tmp, "refresh")
        for name in ("index.toml", "pack.toml"):
            if (Path(tmp) / name).read_bytes() != (root / name).read_bytes():
                return [f"{name} is out of date: run packwiz refresh and commit the result"]
    return []


def copy_tree(root, files, target):
    for f in files:
        out = Path(target) / f
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / f, out)


def check_binaries(root, files):
    """No jar or archive in the repository, whatever its name: the zip signature gives a renamed one away."""
    out = []
    for f in files:
        with open(root / f, "rb") as fh:
            head = fh.read(4)
        if f.lower().endswith(BINARY_SUFFIXES) or head in (b"PK\x03\x04", b"\xca\xfe\xba\xbe"):
            out.append(f"{f}: jars and archives do not go in the repository. Use tools/mods.py add, or tools/testjar.py "
                       "for a Forgeweave test build")
    return out


def check_syntax(root, files):
    out = []
    for f in files:
        try:
            if f.endswith(".toml"):
                tomllib.loads((root / f).read_text("utf-8"))
            elif f.endswith((".json", ".mcmeta")):
                json.loads((root / f).read_text("utf-8"), object_pairs_hook=no_repeats)
        except (ValueError, UnicodeDecodeError) as e:
            out.append(f"{f}: {e}")
    return out


def no_repeats(pairs):
    keys = [k for k, _ in pairs]
    repeated = {k for k in keys if keys.count(k) > 1}
    if repeated:
        raise ValueError(f"repeated key {', '.join(sorted(repeated))}")
    return dict(pairs)


def check_pairs(root):
    """Every mod names one file on each site and the lock says they are the same version, or it is a listed exception."""
    out, lock, mods = [], p.load_lock(root), p.load_mods(root)
    one_site, stands_in = p.load_one_site(root)
    for slug, a in one_site.items():
        needs = ["license", "reason", "checked"]
        if a.get("only-on") not in p.SITES or a.get("other-pack") not in ("embed", "leave-out"):
            out.append(f"{p.ONE_SITE}: {slug} needs only-on (modrinth or curseforge) and other-pack (embed or leave-out)")
        elif a["other-pack"] == "embed":
            needs += ["permission", "permission-link"] + (["approved-link"] if a["only-on"] == "modrinth" else [])
        missing = [k for k in needs if not a.get(k) or k.endswith("-link") and not a[k].startswith("https://")]
        if missing:
            out.append(f"{p.ONE_SITE}: {slug} needs {', '.join(missing)}")
    for path, mod in mods.items():
        slug, update = p.slug_of(path), mod.get("update", {})
        only = next(iter(update)) if len(update) == 1 else None
        if only and one_site.get(slug, {}).get("only-on") != only:
            out.append(f"{path}: only has a {only} address, so its jar would go inside the file for the other site. Run "
                       f"tools/mods.py add {slug}, or describe the exception in {p.ONE_SITE}")
            continue
        if only and one_site[slug].get("other-pack") == "leave-out" and mod.get("side") != "client":
            out.append(f"{path}: a mod that one of the files leaves out has to be client only, or players of that file "
                       "could not join the server")
        if not only and set(update) != {"modrinth", "curseforge"}:
            out.append(f"{path}: needs a Modrinth and a CurseForge address. Run tools/mods.py add {slug}")
            continue
        e = lock.get(slug)
        if not e:
            out.append(f"{path}: not in {p.LOCK}. Run tools/mods.py add {slug}")
            continue
        f, m, c, d = e["file"], e["modrinth"], e["curseforge"], mod["download"]
        if mod.get("side") not in ("client", "server", "both"):
            out.append(f"{path}: side must be client, server or both")
        host = p.CURSEFORGE_CDN if only == "curseforge" else p.MODRINTH_CDN
        if d.get("mode", "url") != "url" or not d.get("url", "").startswith(host):
            out.append(f"{path}: the download has to come from {host}")
        wanted = {"modrinth": {"mod-id": m["project"], "version": m["version"]}} if m else {}
        wanted |= {"curseforge": {"project-id": c["project"], "file-id": c["file"]}} if c else {}
        if wanted != update or (f["url"], f["sha512"], f["filename"]) != (d.get("url"), d.get("hash"), mod["filename"]):
            out.append(f"{path}: does not match {p.LOCK}. Run tools/mods.py update {slug}")
        if e.get("packs") != modtool.packs(slug, e, one_site):
            out.append(f"{path}: {p.ONE_SITE} changed. Run tools/mods.py credits and packwiz refresh")
        proof = {"one-site": bool(m) != bool(c), "identical": bool(m and c) and f["sha1"] == c["sha1"],
                 "same-content": bool(m and c) and f["sha1"] != c["sha1"]}
        if not proof.get(e["match"]):
            out.append(f"{path}: the lock does not prove that both sites have the same version")
    out += [f"{p.LOCK}: {slug} has no file in the pack" for slug in lock.keys() - {p.slug_of(x) for x in mods}]
    out += [f"{slug} needs project {d} from {site}, which is not in the pack"
            for slug, site, d in modtool.missing_requirements(lock, stands_in)]
    credits = root / modtool.CREDITS
    if not credits.exists() or credits.read_text("utf-8") != modtool.credits(lock, mods):
        out.append(f"{modtool.CREDITS} is out of date: run tools/mods.py credits")
    return out


def check_languages(root, files):
    out = []
    folders = defaultdict(set)
    for f in files:
        match = re.fullmatch(r"(.+/lang)/([a-z_]+)\.json", f)
        if match:
            folders[match[1]].add(match[2])
        if f.startswith("quests/") and f.endswith((".json", ".toml")):
            out += [f"{f}: {x}" for x in quest_problems(root / f)]
    for folder, found in sorted(folders.items()):
        texts = {}
        for language in LANGUAGES:
            if language not in found:
                out.append(f"{folder}: {language}.json is missing")
                continue
            try:
                texts[language] = json.loads((root / folder / f"{language}.json").read_text("utf-8"))
            except ValueError:
                pass  # check_syntax reports it
        if len(texts) == 2:
            out += [f"{folder}: {x}" for x in compare_texts(texts["en_us"], texts["pt_br"])]
    notes = defaultdict(set)
    for f in files:
        match = re.fullmatch(r"docs/changelog/(.+)\.(en|pt-br)\.md", f)
        if match:
            notes[match[1]].add(match[2])
    out += [f"docs/changelog/{version}: has {next(iter(found))} but not the other language"
            for version, found in sorted(notes.items()) if len(found) == 1]
    return out


def compare_texts(en, pt):
    out = [f"{k} has no pt_br text" for k in sorted(en.keys() - pt.keys())]
    out += [f"{k} has no en_us text" for k in sorted(pt.keys() - en.keys())]
    for k in sorted(en.keys() & pt.keys()):
        for language, value in (("en_us", en[k]), ("pt_br", pt[k])):
            if not str(value).strip():
                out.append(f"{k} is empty in {language}")
        if sorted(PLACEHOLDER.findall(str(en[k]))) != sorted(PLACEHOLDER.findall(str(pt[k]))):
            out.append(f"{k} has different placeholders in en_us and pt_br")
    return out


def quest_problems(path):
    """Quest sources hold both languages side by side: {"en_us": "...", "pt_br": "..."} wherever there is text."""
    text = path.read_text("utf-8")
    try:
        data = tomllib.loads(text) if path.suffix == ".toml" else json.loads(text)
    except ValueError:
        return []  # check_syntax reports it
    out = []

    def walk(node, where):
        if isinstance(node, list):
            for i, x in enumerate(node):
                walk(x, f"{where}[{i}]")
        elif isinstance(node, dict):
            if node.keys() & set(LANGUAGES):
                pair = [node.get(x) for x in LANGUAGES]
                out.extend(compare_texts(*({where or "text": v} if v is not None else {} for v in pair)))
            for k, v in node.items():
                walk(v, f"{where}.{k}" if where else k)
    walk(data, "")
    return out


def check_keys(root):
    """(problems, warnings). The rules and the map are in tools/checar_teclas.py and keys/teclas.toml."""
    data = tomllib.loads((root / KEY_MAP).read_text("utf-8"))
    out = [f"{KEY_MAP}: {a['pack']} does {a['mod']} / {a['acao']} and {b['mod']} / {b['acao']} in the same place"
           for a, b in checar_teclas.conflitos(data, "pack")]
    names = [e["name"] for e in p.load_lock(root).values()]
    text, unsure = checar_teclas.gerar(data, names)
    out += [f"{KEY_MAP}: {x} changes a key, but its id is still a guess (*). Read the real one in the game" for x in unsure]
    current = (root / KEYS).read_text("utf-8") if (root / KEYS).exists() else ""
    if current != text:
        out.append(f"{KEYS} is out of date: run tools/mods.py credits and packwiz refresh")
    return out, [f"{KEY_MAP}: does not mention {x}, so nobody checked its keys" for x in checar_teclas.sem_registro(data, names)]


def check_main_only(root):
    """What may live on dev but never reach main."""
    out = []
    if (root / p.TEST_OVERRIDE).exists():
        out.append(f"{p.TEST_OVERRIDE}: a Forgeweave test build cannot go to main. Release the mod, run "
                   "tools/mods.py update forgeweave and tools/testjar.py clear")
    version = p.load_pack(root)["version"]
    for language in ("en", "pt-br"):
        if not (root / f"docs/changelog/v{version}.{language}.md").exists():
            out.append(f"docs/changelog/v{version}.{language}.md is missing: main needs release notes for its version")
    return out


def run_checks(root, main=False, online=False, index=True):
    files = p.git_files(root)
    out = check_binaries(root, files) + check_syntax(root, files)
    if out:
        return out, []  # the rest needs files that parse
    keys, warnings = check_keys(root)
    out += check_pairs(root) + check_languages(root, files) + keys
    if index:
        out += check_index(root, files)
    if main:
        out += check_main_only(root)
    if online:
        problems, more = modtool.verify(root)
        out, warnings = out + problems, warnings + more
    return out, warnings


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--main", action="store_true")
    parser.add_argument("--online", action="store_true")
    args = parser.parse_args()
    problems, warnings = run_checks(p.ROOT, args.main, args.online)
    ci = os.environ.get("GITHUB_ACTIONS")
    for line in warnings:
        print(("::warning::" if ci else "warning: ") + line)
    for line in problems:
        print(("::error::" if ci else "error: ") + line)
    print(f"{len(p.load_mods())} mods, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    p.main(run)
