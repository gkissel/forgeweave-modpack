#!/usr/bin/env python3
"""Puts a Forgeweave pre-release into the test packs of the dev branch.

  testjar.py set --tag <mc1.21.1-vX.Y.Z-beta.N>         a pre-release that is already on the mod's GitHub page
  testjar.py clear                                      back to the released Forgeweave

This repository and its test packs are public. For a jar you built yourself use tools/build.py --test --jar, which
works on your own machine and uploads nothing.

It writes testing/forgeweave.toml. mods/forgeweave.pw.toml keeps pointing at the released version, and the check on
main refuses the pack while testing/forgeweave.toml exists.
"""
import argparse
import json
import re
import subprocess
import tempfile
import tomllib
import zipfile
from pathlib import Path

import packlib as p

MOD_REPOSITORY = "gkissel/forgeweave"
MOD_ID = "forgeweave"


def mod_version(jar, minecraft):
    """The version a Forgeweave jar declares. Refuses any other jar and any other Minecraft version."""
    try:
        with zipfile.ZipFile(jar) as z:
            meta = tomllib.loads(z.read("META-INF/neoforge.mods.toml").decode())
    except (KeyError, zipfile.BadZipFile, tomllib.TOMLDecodeError):
        raise p.PackError(f"{jar}: not a NeoForge mod") from None
    mod = next((m for m in meta["mods"] if m["modId"] == MOD_ID), None)
    if not mod:
        raise p.PackError(f"{jar}: not Forgeweave")
    ranges = [d["versionRange"] for d in meta.get("dependencies", {}).get(MOD_ID, []) if d["modId"] == "minecraft"]
    if ranges and minecraft not in re.split(r"[\[\](),\s]+", ranges[0]):
        raise p.PackError(f"{jar}: built for Minecraft {ranges[0]}, the pack is {minecraft}")
    return mod["version"]


def set_tag(root, tag):
    minecraft = p.versions(root)[0]
    if not tag.startswith(f"mc{minecraft}-v"):
        raise p.PackError(f"{tag}: not a NeoForge {minecraft} tag of the mod")
    data = p.api(f"https://api.github.com/repos/{MOD_REPOSITORY}/releases/tags/{tag}")
    jars = [a for a in data["assets"] if a["name"].endswith(".jar") and "sources" not in a["name"]]
    if len(jars) != 1:
        raise p.PackError(f"{tag}: expected one jar, found {len(jars)}")
    jar = p.request(jars[0]["browser_download_url"])
    with tempfile.NamedTemporaryFile(suffix=".jar") as f:
        f.write(jar)
        f.flush()
        version = mod_version(f.name, minecraft)
    return {"tag": tag, "filename": jars[0]["name"], "version": version, "sha256": p.digest(jar)}


def local(root, target, jar):
    """Copies a jar from this machine into target, under a name nobody takes for a release."""
    jar = Path(jar)
    version, data = mod_version(jar, p.versions(root)[0]), jar.read_bytes()
    spec = {"filename": f"forgeweave-{version}-test-{p.digest(data)[:8]}.jar", "version": version}
    (Path(target) / spec["filename"]).write_bytes(data)
    return spec


def fetch(root, target):
    """Downloads the jar testing/forgeweave.toml names into target and checks its sha256."""
    spec = tomllib.loads((Path(root) / p.TEST_OVERRIDE).read_text("utf-8"))
    out = Path(target) / spec["filename"]
    out.write_bytes(p.request(f"https://github.com/{MOD_REPOSITORY}/releases/download/{spec['tag']}/{spec['filename']}"))
    if p.digest(out.read_bytes()) != spec["sha256"]:
        out.unlink()
        raise p.PackError(f"{spec['filename']}: the download does not match the sha256 in {p.TEST_OVERRIDE}")
    return spec


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("set").add_argument("--tag", required=True)
    sub.add_parser("clear")
    args = parser.parse_args()
    override = p.ROOT / p.TEST_OVERRIDE
    if args.command == "clear":
        override.unlink(missing_ok=True)
        print("The test packs use the released Forgeweave again.")
        return 0
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=p.ROOT, capture_output=True, text=True).stdout.strip()
    if branch == "main":
        raise p.PackError("switch to dev or a branch of it first: main refuses test builds")
    spec = set_tag(p.ROOT, args.tag)
    override.parent.mkdir(exist_ok=True)
    override.write_text("# Written by tools/testjar.py. Never merge this file into main.\n"
                        + "".join(f"{k} = {json.dumps(v)}\n" for k, v in spec.items()), "utf-8")
    print(f"Forgeweave {spec['version']} is in the test packs. Commit {p.TEST_OVERRIDE} and push to dev.")
    return 0


if __name__ == "__main__":
    p.main(run)
