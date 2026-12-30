#!/usr/bin/env python3
"""Adds and updates mods with one packwiz file that names the same version on Modrinth and on CurseForge.

  mods.py add <modrinth slug> [--cf <curseforge slug or id>] [--version <modrinth version>] [--side client|server|both]
  mods.py add <slug> --only curseforge|modrinth [--side ...]
                                   a mod that one site does not have. It must be in tools/one-site.toml
                                   --version pins the mod: update skips it. With --only it can be a version id
                                   and does not have to be a NeoForge file
  mods.py update [<slug>...]       newest release of each mod that both sites have (all mods when none is named)
  mods.py verify                   ask both sites whether every pinned file is still there and unchanged
  mods.py credits                  rewrite docs/credits.md and the default keys

Two files count as the same version when their sha1 is equal, or when every entry in the two jars is equal
apart from META-INF/MANIFEST.MF. Anything else is refused.
"""
import argparse
import json
import tomllib

import checar_teclas
import packlib as p

CREDITS = "docs/credits.md"
KEY_MAP = "keys/teclas.toml"
SITE_NAMES = {"modrinth": "Modrinth", "curseforge": "CurseForge"}


def modrinth_file(version):
    files = version["files"]
    return next((f for f in files if f["primary"]), files[0])


# Modrinth project type: (pack folder, CurseForge class id)
KINDS = {"mod": ("mods", 6), "resourcepack": ("resourcepacks", 12), "shader": ("shaderpacks", 6552)}


def cf_project(ref, class_id):
    if ref.isdigit():
        return p.curseforge(f"/mods/{ref}")
    found = [m for m in p.curseforge("/mods/search", gameId=p.CF_MINECRAFT, classId=class_id, slug=ref) if m["slug"] == ref]
    if len(found) != 1:
        raise p.PackError(f"{ref}: found {len(found)} CurseForge projects with that slug. Name the right one with --cf.")
    return found[0]


def cf_files(project, minecraft):
    files, index = [], 0
    while True:
        page = p.curseforge(f"/mods/{project}/files", gameVersion=minecraft, modLoaderType=p.CF_NEOFORGE,
                            pageSize=50, index=index)
        files += page
        index += len(page)
        if len(page) < 50 or index >= 500:
            return files


def match(version, files, download=p.request):
    """The CurseForge file that is the same build as a Modrinth version: (file, "identical" | "same-content")."""
    ours = modrinth_file(version)
    files = [f for f in files if f.get("isAvailable") and f.get("fileStatus", p.CF_APPROVED) == p.CF_APPROVED]
    for f in files:
        if p.cf_sha1(f) == ours["hashes"]["sha1"]:
            return f, "identical"
    for f in files:
        if f["fileName"] == ours["filename"]:
            theirs = download(p.cf_download_url(f))
            if p.digest(theirs, "sha1") != p.cf_sha1(f):
                raise p.PackError(f"{f['fileName']}: the CurseForge download does not match its own sha1")
            mine = download(ours["url"])
            if p.digest(mine, "sha512") != ours["hashes"]["sha512"]:
                raise p.PackError(f"{f['fileName']}: the Modrinth download does not match its own sha512")
            different = p.jar_differences(mine, theirs)
            if not different:
                return f, "same-content"
            print(f"  {f['fileName']} has the same name on both sites, but {len(different)} entries differ "
                  f"({', '.join(different[:3])})")
    return None, None


def find_pair(slug, project, cf, minecraft, wanted=None):
    listed = p.modrinth(f"/project/{project['id']}/version", loaders=["neoforge"], game_versions=[minecraft])
    listed.sort(key=lambda v: v["date_published"], reverse=True)
    candidates = [v for v in listed if (v["version_number"] == wanted if wanted else v["version_type"] == "release")]
    if not candidates:
        raise p.PackError(f"{slug}: Modrinth has no {wanted or 'release'} for NeoForge {minecraft}. "
                          "Name a beta with --version if you want one.")
    files = cf_files(cf["id"], minecraft)
    for version in candidates[:10]:
        file, how = match(version, files)
        if file:
            return version, file, how
        print(f"  {slug} {version['version_number']} has no matching file on CurseForge, trying the one before it")
    raise p.PackError(f"{slug}: no version in common on Modrinth and CurseForge")


def quote(value):
    return json.dumps(value, ensure_ascii=False)


def pw_toml(name, side, entry, pin=False):
    """Same layout packwiz itself writes, so packwiz commands do not reformat the file."""
    f, m, c = entry["file"], entry["modrinth"], entry["curseforge"]
    return (f"name = {quote(name)}\nfilename = {quote(f['filename'])}\nside = {quote(side)}\n"
            + ("pin = true\n" if pin else "") +
            f"\n[download]\nurl = {quote(f['url'])}\nhash-format = \"sha512\"\nhash = {quote(f['sha512'])}\n\n[update]\n"
            + (f"[update.curseforge]\nfile-id = {c['file']}\nproject-id = {c['project']}\n" if c else "")
            + (f"[update.modrinth]\nmod-id = {quote(m['project'])}\nversion = {quote(m['version'])}\n" if m else ""))


def lock_entry(project, cf, version, file, how, license=None):
    """What tools/mods.lock.json keeps about one mod. A mod from one site only has null for the other."""
    entry = {"name": project["title"] if project else cf["name"],
             "version": version["version_number"] if version else file["displayName"], "match": how}
    if version:
        f = modrinth_file(version)
        entry["file"] = {"filename": f["filename"], "url": f["url"], "size": f["size"],
                         "sha1": f["hashes"]["sha1"], "sha512": f["hashes"]["sha512"]}
        members = p.modrinth(f"/project/{project['id']}/members")
        authors = [m["user"]["username"] for m in members if m["role"] == "Owner"] or [m["user"]["username"] for m in members]
        license_id, license_url = project["license"]["id"], project["license"].get("url")
    else:
        data = p.request(p.cf_download_url(file))
        if p.digest(data, "sha1") != p.cf_sha1(file):
            raise p.PackError(f"{file['fileName']}: the CurseForge download does not match its own sha1")
        entry["file"] = {"filename": file["fileName"], "url": p.cf_download_url(file), "size": len(data),
                         "sha1": p.cf_sha1(file), "sha512": p.digest(data, "sha512")}
        authors, license_id, license_url = [], license, None
    entry["modrinth"] = project and {"project": project["id"], "slug": project["slug"], "version": version["id"]}
    # third-party false: only the CurseForge app may download this mod from CurseForge.
    entry["curseforge"] = cf and {"project": cf["id"], "slug": cf["slug"], "file": file["id"], "sha1": p.cf_sha1(file),
                                  "third-party": cf.get("allowModDistribution") is not False}
    return entry | {
        "authors": sorted(authors, key=str.lower) or [a["name"] for a in cf["authors"]],
        "license": license_id, "license-url": license_url,
        "requires": sorted({d["project_id"] for d in version["dependencies"]
                            if d["dependency_type"] == "required" and d["project_id"]}) if version else [],
        "requires-curseforge": sorted({d["modId"] for d in file["dependencies"]
                                       if d["relationType"] == p.CF_REQUIRED}) if file else [],
    }


def missing_requirements(lock, stands_in):
    """[(slug, "Modrinth" | "CurseForge", project)] for each required dependency that is not in the pack."""
    covered = {x for slug, ids in stands_in.items() if slug in lock for x in ids}
    modrinth = covered | {e["modrinth"]["project"] for e in lock.values() if e["modrinth"]}
    curseforge = covered | {e["curseforge"]["project"] for e in lock.values() if e["curseforge"]}
    return ([(s, "Modrinth", d) for s, e in lock.items() for d in e["requires"] if d not in modrinth]
            + [(s, "CurseForge", d) for s, e in lock.items() for d in e["requires-curseforge"] if d not in curseforge])


def packs(slug, entry, one_site):
    """The files this mod is part of: both, unless tools/one-site.toml leaves it out of one."""
    if entry["match"] != "one-site" or one_site.get(slug, {}).get("other-pack") == "embed":
        return list(p.SITES)
    return ["modrinth" if entry["modrinth"] else "curseforge"]


def save(root, lock):
    one_site, _ = p.load_one_site(root)
    lock = {slug: e | {"packs": packs(slug, e, one_site)} for slug, e in sorted(lock.items())}
    (root / p.LOCK).write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n", "utf-8")
    (root / CREDITS).write_text(credits(lock, p.load_mods(root)), "utf-8")
    # The default keys depend on which mods are in the pack.
    keys = tomllib.loads((root / KEY_MAP).read_text("utf-8"))
    out = root / checar_teclas.SAIDA
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(checar_teclas.gerar(keys, [e["name"] for e in lock.values()])[0], "utf-8")


def credits(lock, mods):
    rows = []
    for path in sorted(mods, key=lambda x: mods[x]["name"].lower()):
        e = lock.get(p.slug_of(path))
        if not e:
            continue
        name = e["license"].removeprefix("LicenseRef-")
        shown = f"[{name}]({e['license-url']})" if e["license-url"] else name
        links = [f"[Modrinth](https://modrinth.com/project/{e['modrinth']['slug']})"] if e["modrinth"] else []
        links += [f"[CurseForge](https://www.curseforge.com/projects/{e['curseforge']['project']})"] if e["curseforge"] else []
        only = f" (só no pack do {SITE_NAMES[e['packs'][0]]} / {SITE_NAMES[e['packs'][0]]} pack only)" if len(e["packs"]) == 1 else ""
        rows.append(f"| {e['name']}{only} | {', '.join(e['authors'])} | {shown} | {', '.join(links)} |")
    return ("# Créditos / Credits\n\n"
            "Gerado por `tools/mods.py credits`. Não edite à mão.\n"
            "Generated by `tools/mods.py credits`. Do not edit by hand.\n\n"
            "O pack só aponta para os arquivos nos dois sites. Cada mod continua com o autor e a licença abaixo.\n"
            "The pack only links to the files on the two sites. Each mod keeps the author and license below.\n\n"
            "| Mod | Autor / Author | Licença / License | Links |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")


def one_site_file(slug, only, minecraft, old_entry, wanted):
    """(project, cf, version, file) of the newest release of a mod that only one site has."""
    if only == "modrinth":
        project = p.modrinth(f"/project/{slug}")
        if wanted:
            every = p.modrinth(f"/project/{project['id']}/version")
            found = [v for v in every if v["id"] == wanted] or [v for v in every if v["version_number"] == wanted]
            if len(found) != 1:
                raise p.PackError(f"{slug}: {len(found)} files are called {wanted}. Use the version id from Modrinth")
            return project, None, found[0], None
        found = p.modrinth(f"/project/{project['id']}/version", loaders=["neoforge"], game_versions=[minecraft])
        found = [v for v in found if v["version_type"] == "release"] or found
        if not found:
            raise p.PackError(f"{slug}: Modrinth has no file for NeoForge {minecraft}")
        return project, None, max(found, key=lambda v: v["date_published"]), None
    cf = cf_project(str(old_entry["curseforge"]["project"]) if old_entry else slug, KINDS["mod"][1])
    if cf.get("allowModDistribution") is False:
        raise p.PackError(f"{slug}: its CurseForge page does not let anything but the CurseForge app download it")
    found = [f for f in cf_files(cf["id"], minecraft) if f["isAvailable"]]
    if wanted:
        found = [f for f in found if wanted in (str(f["id"]), f["displayName"], f["fileName"])]
    found = [f for f in found if f["releaseType"] == 1] or found
    if not found:
        raise p.PackError(f"{slug}: CurseForge has no file for NeoForge {minecraft}")
    return None, cf, None, max(found, key=lambda f: f["fileDate"])


def add(root, slug, cf_ref=None, wanted=None, side=None, only=None):
    minecraft, _ = p.versions(root)
    lock, mods = p.load_lock(root), p.load_mods(root)
    path = next((x for x in mods if p.slug_of(x) == slug), None)
    old, old_entry = mods.get(path), lock.get(slug)
    if old and old.get("pin") and not wanted:
        print(f"{slug}: pinned at {old_entry['version']}, skipped")
        return
    if old_entry and not only and old_entry["match"] == "one-site":
        only = "modrinth" if old_entry["modrinth"] else "curseforge"
    if only:
        exception = p.load_one_site(root)[0].get(slug, {})
        if exception.get("only-on") != only:
            raise p.PackError(f"{slug}: describe it in {p.ONE_SITE} first, with only-on = \"{only}\"")
        project, cf, version, file = one_site_file(slug, only, minecraft, old_entry, wanted)
        how, folder = "one-site", KINDS[project["project_type"] if project else "mod"][0]
    else:
        known = old_entry if old_entry and old_entry["match"] != "one-site" else None
        project = p.modrinth(f"/project/{known['modrinth']['project'] if known else slug}")
        if project["project_type"] not in KINDS:
            raise p.PackError(f"{slug}: cannot add a {project['project_type']}")
        folder, class_id = KINDS[project["project_type"]]
        cf = cf_project(cf_ref or (str(known["curseforge"]["project"]) if known else slug), class_id)
        version, file, how = find_pair(slug, project, cf, minecraft, wanted)
    entry = lock_entry(project, cf, version, file, how, exception["license"] if only else None)
    if not side:
        if old:
            side = old["side"]
        elif not project:
            raise p.PackError(f"{slug}: CurseForge does not say where the mod runs. Add --side client, server or both")
        else:
            side = "client" if project["server_side"] == "unsupported" else (
                "server" if project["client_side"] == "unsupported" else "both")
    path = path or f"{folder}/{slug}.pw.toml"
    (root / path).parent.mkdir(exist_ok=True)
    (root / path).write_text(pw_toml(entry["name"], side, entry, bool(wanted or old and old.get("pin"))), "utf-8")
    lock[slug] = entry
    save(root, lock)
    other = only and SITE_NAMES[p.other_site(only)]
    note = f"  ({'inside' if exception.get('other-pack') == 'embed' else 'not in'} the {other} file)" if only else (
        "" if entry["curseforge"]["third-party"] else "  (CurseForge blocks this one in other launchers)")
    print(f"{slug}: {entry['version']}, {side}, {how}{note}")


def verify(root):
    """Problems and warnings from asking both sites about every pinned file."""
    lock, problems, warnings = p.load_lock(root), [], []
    m_ids = [e["modrinth"]["version"] for e in lock.values() if e["modrinth"]]
    c_all = [e["curseforge"] for e in lock.values() if e["curseforge"]]
    online = {v["id"]: v for v in p.modrinth("/versions", ids=m_ids)} if m_ids else {}
    files = {f["id"]: f for f in p.curseforge("/mods/files", {"fileIds": [c["file"] for c in c_all]})} if c_all else {}
    projects = {m["id"]: m for m in p.curseforge("/mods", {"modIds": [c["project"] for c in c_all]})} if c_all else {}
    for slug, e in lock.items():
        pinned, m, c = e["file"], e["modrinth"], e["curseforge"]
        if m:
            version = online.get(m["version"])
            if not version:
                problems.append(f"{slug}: version {e['version']} is gone from Modrinth")
            elif not any(f["url"] == pinned["url"] and f["hashes"]["sha512"] == pinned["sha512"]
                         and f["hashes"]["sha1"] == pinned["sha1"] and f["size"] == pinned["size"] for f in version["files"]):
                problems.append(f"{slug}: the file on Modrinth is not the one in the lock")
        if c:
            file, project = files.get(c["file"]), projects.get(c["project"])
            if not file or not project or not file["isAvailable"] or file["modId"] != c["project"]:
                problems.append(f"{slug}: file {c['file']} is gone from CurseForge")
            elif p.cf_sha1(file) != c["sha1"]:
                problems.append(f"{slug}: the file on CurseForge is not the one in the lock")
            if project and project.get("allowModDistribution") is False:
                warnings.append(f"{slug}: the CurseForge page has third-party downloads off, so Prism and other launchers "
                                "ask for a manual download when they import the CurseForge zip")
    return problems, warnings


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("add")
    a.add_argument("slug")
    a.add_argument("--cf")
    a.add_argument("--version")
    a.add_argument("--only", choices=["curseforge", "modrinth"])
    a.add_argument("--side", choices=["client", "server", "both"])
    sub.add_parser("update").add_argument("slugs", nargs="*")
    sub.add_parser("verify")
    sub.add_parser("credits")
    args = parser.parse_args()
    root = p.ROOT
    if args.command == "add":
        add(root, args.slug, args.cf, args.version, args.side, args.only)
    elif args.command == "update":
        lock = p.load_lock(root)
        for slug in args.slugs or lock:
            if slug not in lock:
                raise p.PackError(f"{slug} is not in the pack")
            add(root, slug)
    elif args.command == "credits":
        save(root, p.load_lock(root))
        return 0
    if args.command == "verify":
        problems, warnings = verify(root)
        for line in warnings:
            print(f"warning: {line}")
        for line in problems:
            print(f"error: {line}")
        print(f"{len(p.load_lock(root))} mods checked on both sites, {len(problems)} problems")
        return 1 if problems else 0
    for slug, site, project in missing_requirements(p.load_lock(root), p.load_one_site(root)[1]):
        name = p.modrinth(f"/project/{project}")["slug"] if site == "Modrinth" else p.curseforge(f"/mods/{project}")["slug"]
        print(f"missing: {slug} needs {name} ({site})")
    p.packwiz(root, "refresh")
    return 0


if __name__ == "__main__":
    p.main(run)
