"""Shared by the scripts in tools/: reading the pack, the lock file and both site APIs. Python 3.11+, stdlib only."""
import hashlib
import io
import json
import os
import subprocess
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK = "tools/mods.lock.json"
ONE_SITE = "tools/one-site.toml"
SITES = ("modrinth", "curseforge")
TEST_OVERRIDE = "testing/forgeweave.toml"
USER_AGENT = "modpack-tools/1.0"
MODRINTH = "https://api.modrinth.com/v2"
MODRINTH_CDN = "https://cdn.modrinth.com/data/"
CURSEFORGE_CDN = "https://edge.forgecdn.net/files/"
# The official CurseForge API needs a key, and api.curse.tools mirrors it without one. Setting CURSEFORGE_API_KEY
# switches to the official API; the answers have the same shape.
CF_KEY = os.environ.get("CURSEFORGE_API_KEY", "")
CURSEFORGE = "https://api.curseforge.com/v1" if CF_KEY else "https://api.curse.tools/v1"
CF_MINECRAFT, CF_NEOFORGE, CF_REQUIRED = 432, 6, 3
CF_SHA1 = 1
# CurseForge file status 4 is "approved".
CF_APPROVED = 4


class PackError(Exception):
    """A problem the person running the script can act on."""


def request(url, data=None, timeout=90):
    headers = {"User-Agent": USER_AGENT}
    if url.startswith("https://api."):
        headers["Accept"] = "application/json"
    if CF_KEY and url.startswith("https://api.curseforge.com/"):
        headers["x-api-key"] = CF_KEY
    if data is not None:
        data = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    if not url.startswith("https://"):
        raise PackError(f"refusing a URL that is not https: {url}")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 and e.code < 500:
                raise PackError(f"{url} answered {e.code}") from None
            error = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            error = e
        time.sleep(2 ** attempt * 2)
    raise PackError(f"{url} is not answering ({error}). Try again later.")


def api(url, data=None):
    return json.loads(request(url, data))


def modrinth(path, **params):
    query = {k: v if isinstance(v, str) else json.dumps(v) for k, v in params.items()}
    return api(f"{MODRINTH}{path}" + ("?" + urllib.parse.urlencode(query) if query else ""))


def curseforge(path, data=None, **params):
    return api(f"{CURSEFORGE}{path}" + ("?" + urllib.parse.urlencode(params) if params else ""), data)["data"]


def cf_sha1(file):
    return next((h["value"].lower() for h in file["hashes"] if h["algo"] == CF_SHA1), None)


def cf_download_url(file):
    """CurseForge leaves downloadUrl empty for projects that turned third-party downloads off."""
    if file.get("downloadUrl"):
        return file["downloadUrl"]
    first, second = divmod(file["id"], 1000)
    return f"{CURSEFORGE_CDN}{first}/{second}/{urllib.parse.quote(file['fileName'])}"


def digest(data, name="sha256"):
    return hashlib.new(name, data).hexdigest()


def jar_differences(a, b):
    """Entries whose content differs between two jars, apart from the build stamp in the manifest.

    Some authors upload a separate build to each site. Those jars hold the same classes and differ only in
    META-INF/MANIFEST.MF, which records the build time. The same goes for the jars they carry inside. In an access
    transformer the order of the lines means nothing, and some build tools shuffle it.
    """
    with zipfile.ZipFile(io.BytesIO(a)) as za, zipfile.ZipFile(io.BytesIO(b)) as zb:
        in_a, in_b = ({i.filename: (i.file_size, i.CRC) for i in z.infolist() if not i.is_dir()} for z in (za, zb))
        out = []
        for name in sorted(in_a.keys() | in_b.keys()):
            if name == "META-INF/MANIFEST.MF" or in_a.get(name) == in_b.get(name):
                continue
            if name.endswith(".jar") and name in in_a and name in in_b:
                out += [f"{name}!{x}" for x in jar_differences(za.read(name), zb.read(name))]
            elif name == "META-INF/accesstransformer.cfg" and name in in_a and name in in_b:
                if sorted(za.read(name).splitlines()) != sorted(zb.read(name).splitlines()):
                    out.append(name)
            else:
                out.append(name)
        return out


def load_pack(root=ROOT):
    return tomllib.loads((Path(root) / "pack.toml").read_text("utf-8"))


def versions(root=ROOT):
    v = load_pack(root)["versions"]
    return v["minecraft"], v["neoforge"]


def load_lock(root=ROOT):
    path = Path(root) / LOCK
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def load_one_site(root=ROOT):
    """({slug: entry}, {slug: [project ids it stands in for]}). The file itself explains the fields."""
    path = Path(root) / ONE_SITE
    data = tomllib.loads(path.read_text("utf-8")) if path.exists() else {}
    stands_in = data.pop("stands-in-for", {})
    return data, stands_in


def other_site(site):
    return SITES[1 - SITES.index(site)]


def load_mods(root=ROOT):
    """{"mods/<slug>.pw.toml": parsed file} for every packwiz metadata file in the pack."""
    root = Path(root)
    found = sorted(p for p in root.rglob("*.pw.toml") if not p.relative_to(root).as_posix().startswith((".", "dist/")))
    return {p.relative_to(root).as_posix(): tomllib.loads(p.read_text("utf-8")) for p in found}


def slug_of(path):
    return Path(path).name.removesuffix(".pw.toml")


def dest_path(path, mod):
    return f"{Path(path).parent.as_posix()}/{mod['filename']}"


def on_side(mod, side):
    return mod.get("side") in (side, "both", "", None)


def git_files(root=ROOT):
    """Files git tracks or would add, so that build output and caches never count as part of the pack."""
    out = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=root, check=True, capture_output=True).stdout.decode()
    return sorted({f for f in out.split("\0") if f and (Path(root) / f).is_file()})


def packwiz(root, *args):
    exe = os.environ.get("PACKWIZ", "packwiz")
    try:
        r = subprocess.run([exe, *args], cwd=root, capture_output=True, text=True)
    except FileNotFoundError:
        raise PackError("packwiz was not found. See docs/mods.md for how to install it.") from None
    if r.returncode:
        raise PackError(f"packwiz {' '.join(args)} failed:\n{r.stdout}{r.stderr}")
    return r.stdout


def main(run):
    try:
        raise SystemExit(run())
    except PackError as e:
        prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else "error: "
        raise SystemExit(prefix + str(e)) from None
