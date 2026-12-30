#!/usr/bin/env python3
"""Builds the three release files and proves what is in them.

  build.py [--out dist] [--tag vX.Y.Z]   the Modrinth .mrpack, the CurseForge .zip and the server pack
  build.py --test [--out dist]           the same three with the Forgeweave build from testing/forgeweave.toml inside
  build.py --test --jar <forgeweave.jar> the same with a jar from this machine. Nothing is uploaded
  build.py --check <folder>              validate files that were built before

packwiz writes the two client files. It exits 0 when a download fails and leaves the mod out, so nothing here
trusts it: every file is opened again and compared with mods/*.pw.toml and tools/mods.lock.json.
"""
import argparse
import json
import re
import shutil
import tempfile
import tomllib
import zipfile
from pathlib import Path

import check
import packlib as p
import testjar

SERVER = Path(__file__).resolve().parent / "server"
MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
# Fixed so that the same commit gives the same server zip.
ZIP_DATE = (2020, 1, 1, 0, 0, 0)


def names(root, test=False):
    pack = p.load_pack(root)
    base = f"forgeweave-modpack-{pack['version']}" + ("-test" if test else "")
    return f"{base}.mrpack", f"{base}-curseforge.zip", f"{base}-server.zip"


def shipped_files(root):
    """{path: sha256} of the pack's own files, the ones that go inside the exports."""
    index = tomllib.loads((Path(root) / "index.toml").read_text("utf-8"))
    return {f["file"]: f["hash"] for f in index["files"] if not f.get("metafile")}


def same(what, got, wanted):
    if got != wanted:
        if isinstance(got, dict) and isinstance(wanted, dict):
            different = sorted(str(k) for k in got.keys() | wanted.keys() if got.get(k) != wanted.get(k))
            raise p.PackError(f"{what}: wrong or missing: {', '.join(different)}")
        raise p.PackError(f"{what}: got {got}, expected {wanted}")


def open_zip(path, allowed_jars=()):
    z = zipfile.ZipFile(path)
    if z.testzip():
        raise p.PackError(f"{path.name}: damaged zip")
    for name in z.namelist():
        if name.startswith("/") or ".." in name.split("/"):
            raise p.PackError(f"{path.name}: unsafe path {name}")
        if name.endswith("/") or name in allowed_jars:
            continue
        with z.open(name) as f:
            if name.lower().endswith(check.BINARY_SUFFIXES) or f.read(4) == b"PK\x03\x04":
                raise p.PackError(f"{path.name}: {name} is inside the file. The pack may only link to it")
    return z


def mods_for(root, site):
    """The mods that the file for `site` has. tools/one-site.toml can leave a mod out of one of the two."""
    lock = p.load_lock(root)
    return {f: mod for f, mod in p.load_mods(root).items() if site in lock[p.slug_of(f)]["packs"]}


def embedded(mods, lock, site):
    """{path: (mod, sha512)} of the listed one-site mods that have to go inside the file for `site`."""
    return {p.dest_path(f, mod): (mod, lock[p.slug_of(f)]["file"]["sha512"]) for f, mod in mods.items()
            if lock[p.slug_of(f)][site] is None}


def check_embedded(z, inside):
    """inside: {path in the zip: sha512}. Each one has to be there and be the pinned file."""
    names = set(z.namelist())
    same(f"{Path(z.filename).name} jars with permission", {n: p.digest(z.read(n), "sha512") for n in inside if n in names}, inside)


def overrides(z, prefix):
    return {n.removeprefix(prefix): p.digest(z.read(n)) for n in z.namelist() if n.startswith(prefix) and not n.endswith("/")}


def jars_text(inside, jars):
    names = [f"{Path(j).name} (allowed in {p.ONE_SITE})" for j in inside]
    names += [f"{Path(j).name} (test build)" for j in jars]
    return f"jars inside: {', '.join(names) or 'none'}"


def validate_mrpack(path, root, jars=()):
    mods, lock, own = mods_for(root, "modrinth"), p.load_lock(root), shipped_files(root)
    minecraft, neoforge = p.versions(root)
    folder = {"client": "client-overrides/", "server": "server-overrides/"}
    inside = {folder.get(mod["side"], "overrides/") + f: sha for f, (mod, sha) in embedded(mods, lock, "modrinth").items()}
    with open_zip(path, {f"overrides/{j}" for j in jars} | inside.keys()) as z:
        check_embedded(z, inside)
        index = json.loads(z.read("modrinth.index.json"))
        same("mrpack dependencies", index["dependencies"], {"minecraft": minecraft, "neoforge": neoforge})
        same("mrpack version", index["versionId"], p.load_pack(root)["version"])
        wanted = {}
        for f, mod in mods.items():
            if lock[p.slug_of(f)]["modrinth"] is None:
                continue
            m = lock[p.slug_of(f)]["file"]
            wanted[p.dest_path(f, mod)] = {
                "hashes": {"sha1": m["sha1"], "sha512": m["sha512"]}, "downloads": [m["url"]], "fileSize": m["size"],
                "env": {s: "required" if p.on_side(mod, s) else "unsupported" for s in ("client", "server")}}
        same("mrpack files", {f.pop("path"): f for f in index["files"]}, wanted)
        got = overrides(z, "overrides/")
        same("mrpack overrides", {k: v for k, v in got.items() if f"overrides/{k}" not in inside}, own)
        extra = [n for n in z.namelist() if n != "modrinth.index.json" and n not in inside and not n.startswith("overrides/")]
        same("mrpack extra files", extra, [])
    return f"{path.name}: {len(wanted)} mods linked on Modrinth, {len(own)} pack files, {jars_text(inside, jars)}"


def validate_curseforge(path, root, jars=()):
    mods, lock, own = mods_for(root, "curseforge"), p.load_lock(root), shipped_files(root)
    minecraft, neoforge = p.versions(root)
    inside = {f"overrides/{f}": sha for f, (mod, sha) in embedded(mods, lock, "curseforge").items() if p.on_side(mod, "client")}
    with open_zip(path, {f"overrides/{j}" for j in jars} | inside.keys()) as z:
        check_embedded(z, inside)
        manifest = json.loads(z.read("manifest.json"))
        same("CurseForge Minecraft version", manifest["minecraft"]["version"], minecraft)
        same("CurseForge loader", [x["id"] for x in manifest["minecraft"]["modLoaders"]], [f"neoforge-{neoforge}"])
        same("CurseForge version", manifest["version"], p.load_pack(root)["version"])
        wanted = {mod["update"]["curseforge"]["project-id"]: (mod["update"]["curseforge"]["file-id"], True)
                  for mod in mods.values() if p.on_side(mod, "client") and "curseforge" in mod["update"]}
        same("CurseForge files", {f["projectID"]: (f["fileID"], f["required"]) for f in manifest["files"]}, wanted)
        same("CurseForge file count", len(manifest["files"]), len(wanted))
        got = overrides(z, "overrides/")
        same("CurseForge overrides", {k: v for k, v in got.items() if f"overrides/{k}" not in inside}, own)
        extra = [n for n in z.namelist() if n not in ("manifest.json", "modlist.html") and not n.startswith("overrides/")]
        same("CurseForge extra files", extra, [])
    return f"{path.name}: {len(wanted)} mods linked on CurseForge, {len(own)} pack files, {jars_text(inside, jars)}"


def validate_server(path, root, jars=()):
    with open_zip(path, {f"packwiz/{j}" for j in jars}) as z:
        pack = tomllib.loads(z.read("packwiz/pack.toml").decode())
        same("server index hash", p.digest(z.read("packwiz/index.toml")), pack["index"]["hash"])
        files = {f["file"]: f["hash"] for f in tomllib.loads(z.read("packwiz/index.toml").decode())["files"]}
        got = overrides(z, "packwiz/")
        same("server pack files", {k: v for k, v in got.items() if k not in ("pack.toml", "index.toml")}, files)
        script = z.read("start.sh").decode() + z.read("start.bat").decode()
        if re.search(r"@[A-Z0-9_]+@", script):
            raise p.PackError("server start scripts still have a placeholder")
    return f"{path.name}: {len(files)} packwiz files, {jars_text((), jars)}"


def validate(out, root, test=False, jars=()):
    mrpack, curseforge, server = (out / n for n in names(root, test))
    return [validate_mrpack(mrpack, root, jars), validate_curseforge(curseforge, root, jars),
            validate_server(server, root, jars)]


def build_server(root, target):
    minecraft, neoforge = p.versions(root)
    pins = tomllib.loads((SERVER / "pins.toml").read_text("utf-8"))["packwiz-installer"]
    installer = f"{MAVEN}/{neoforge}/neoforge-{neoforge}-installer.jar"
    values = {"@NAME@": p.load_pack(root)["name"], "@VERSION@": p.load_pack(root)["version"], "@MINECRAFT@": minecraft,
              "@NEOFORGE@": neoforge, "@NEOFORGE_URL@": installer,
              "@NEOFORGE_SHA256@": p.request(installer + ".sha256").decode().strip(),
              "@PACKWIZ_URL@": pins["url"], "@PACKWIZ_SHA256@": pins["sha256"]}
    files = {}
    for f in sorted((SERVER / "files").iterdir()):
        text = f.read_text("utf-8")
        for k, v in values.items():
            text = text.replace(k, v)
        files[f.name] = text.replace("\n", "\r\n").encode() if f.suffix == ".bat" else text.encode()
    index = tomllib.loads((root / "index.toml").read_text("utf-8"))
    for name in ["pack.toml", "index.toml", *sorted(f["file"] for f in index["files"])]:
        files[f"packwiz/{name}"] = (root / name).read_bytes()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, ZIP_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            z.writestr(info, data)


def check_committed_index(root, tree):
    """The refreshed index has to be the committed one. A stray file in the folder would go into the pack otherwise."""
    if (Path(tree) / "index.toml").read_bytes() != (Path(root) / "index.toml").read_bytes():
        ours, theirs = (tomllib.loads((Path(x) / "index.toml").read_text("utf-8")) for x in (root, tree))
        ours, theirs = ({f["file"]: f["hash"] for f in x.get("files", [])} for x in (ours, theirs))
        different = sorted(f for f in ours.keys() | theirs.keys() if ours.get(f) != theirs.get(f))
        raise p.PackError(f"index.toml does not match the folder ({', '.join(different)}). Run packwiz refresh, or remove "
                          "what does not belong")


def build(out, test=False, jar=None):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "pack"
        check.copy_tree(p.ROOT, p.git_files(), root)
        jars = ()
        if test:
            (root / "mods/forgeweave.pw.toml").unlink()
            spec = testjar.local(root, root / "mods", jar) if jar else testjar.fetch(root, root / "mods")
            jars = (f"mods/{spec['filename']}",)
            print(f"Test build with Forgeweave {spec['version']} ({spec['filename']})")
        p.packwiz(root, "refresh")
        if not test:
            check_committed_index(p.ROOT, root)
        mrpack, curseforge, server = (out / n for n in names(root, test))
        for f in (mrpack, curseforge, server):
            f.unlink(missing_ok=True)
        cache = ["--cache", str(p.ROOT / ".cache/packwiz")]
        for site, target in (("modrinth", mrpack), ("curseforge", curseforge)):
            # Each site gets its own copy, so leaving a mod out of one never touches the index of the pack itself.
            tree = Path(tmp) / site
            shutil.copytree(root, tree)
            for f in p.load_mods(root).keys() - mods_for(root, site).keys():
                (tree / f).unlink()
            p.packwiz(tree, "refresh")
            p.packwiz(tree, *cache, site, "export", "--output", str(target.resolve()))
        build_server(root, server)
        lines = validate(out, root, test, jars)
    sums = "".join(f"{p.digest((out / n).read_bytes())}  {n}\n" for n in names(p.ROOT, test))
    (out / "SHA256SUMS").write_text(sums, "utf-8")
    return lines


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=p.ROOT / "dist")
    parser.add_argument("--tag")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--jar")
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    version = p.load_pack()["version"]
    if args.tag and args.tag != f"v{version}":
        raise p.PackError(f"the tag is {args.tag}, but pack.toml says {version}")
    has_override = (p.ROOT / p.TEST_OVERRIDE).exists()
    if args.jar and not args.test:
        raise p.PackError("--jar only works with --test")
    if args.test and not has_override and not args.jar:
        raise p.PackError(f"there is no {p.TEST_OVERRIDE}. Run tools/testjar.py set first")
    if has_override and not args.test:
        raise p.PackError(f"{p.TEST_OVERRIDE} exists: this branch can only make test files (--test)")
    print("\n".join(validate(args.check, p.ROOT) if args.check else build(args.out, args.test, args.jar)))
    return 0


if __name__ == "__main__":
    p.main(run)
