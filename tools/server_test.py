#!/usr/bin/env python3
"""Starts a server pack the way a server owner would, waits for "Done", stops it and reads the logs.

  server_test.py <server.zip> [--work .cache/server] [--logs dist/server-logs]

It runs the mods, so it belongs on GitHub Actions. It fails when the server does not start or stop, when a log has an
error that tools/log-allowlist.txt does not explain, when a KubeJS script did not load, and when a value in our config
files did not survive the start.
"""
import argparse
import os
import re
import shutil
import subprocess
import time
import tomllib
import zipfile
from pathlib import Path

import packlib as p

ALLOWLIST = p.ROOT / "tools/log-allowlist.txt"
DONE = re.compile(r"Done \(([\d.]+)s\)! For help")
LEVEL = re.compile(r"/(WARN|ERROR|FATAL)\]")
KUBEJS_LEVEL = re.compile(r"\[(ERROR|FATAL)\]")
# A warning counts when it is about pack data. Other warnings are between the mods and their authors.
DATA = re.compile(r"\b(recipes?|tags?|loot|advancements?|scripts?|data ?packs?|config\w*|registry)\b", re.I)
BROKEN = re.compile(r"error|fail|could ?n.t|can ?not|can't|invalid|missing|unknown|not (correct|found|valid|loaded)|unbound", re.I)
KUBEJS_COUNT = re.compile(r"Loaded (\d+)/(\d+) KubeJS (\w+) scripts")


def read_allowlist(path=ALLOWLIST):
    lines = path.read_text("utf-8").splitlines() if path.exists() else []
    return [re.compile(x) for x in lines if x.strip() and not x.startswith("#")]


def log_problems(text, allowed=(), kubejs=False):
    """Error lines, and warnings about recipes, tags, loot, scripts or configs, that nothing in the allowlist explains."""
    out = []
    for line in text.splitlines():
        if kubejs:
            bad = KUBEJS_LEVEL.search(line)
        else:
            level = LEVEL.search(line)
            bad = level and (level[1] != "WARN" or (DATA.search(line) and BROKEN.search(line)))
        if bad and not any(a.search(line) for a in allowed):
            out.append(line.strip()[:400])
    return out


def script_problems(text, folders):
    """folders: the KubeJS script types the pack has, such as {"server", "startup"}."""
    loaded = {m[3]: (int(m[1]), int(m[2])) for m in KUBEJS_COUNT.finditer(text)}
    out = [f"KubeJS loaded {a} of {b} {kind} scripts" for kind, (a, b) in loaded.items() if a != b]
    return out + [f"KubeJS loaded no {kind} scripts" for kind in sorted(folders) if not loaded.get(kind, (0, 0))[0]]


def flat(table, prefix=""):
    for k, v in table.items():
        if isinstance(v, dict):
            yield from flat(v, f"{prefix}{k}.")
        else:
            yield prefix + k, v


def config_problems(ours, server):
    """Values we ship that the running server changed or dropped. A dropped one is a misspelled or retired option."""
    out = []
    for f in sorted(Path(ours).rglob("*.toml")):
        name = f.relative_to(ours).as_posix()
        if "client" in f.stem:
            continue
        after = dict(flat(tomllib.loads((Path(server) / name).read_text("utf-8"))))
        for key, value in flat(tomllib.loads(f.read_text("utf-8"))):
            if key not in after:
                out.append(f"config/{name}: no mod knows the option {key}")
            elif after[key] != value:
                out.append(f"config/{name}: {key} is {after[key]} on the server, the pack says {value}")
    return out


def wait_for(process, done, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if done():
            return True
        if process.poll() is not None:
            return False
        time.sleep(1)
    return False


def start(work, memory, timeout):
    (work / "eula.txt").write_text("eula=true\n")
    (work / "user_jvm_args.txt").write_text(f"-Xmx{memory}\n")
    log = work / "logs/latest.log"
    script = ["cmd", "/c", "start.bat"] if os.name == "nt" else ["./start.sh"]
    with open(work / "console.txt", "wb") as console:
        began = time.monotonic()
        process = subprocess.Popen(script, cwd=work, stdin=subprocess.PIPE, stdout=console, stderr=subprocess.STDOUT)
        try:
            up = wait_for(process, lambda: log.exists() and DONE.search(log.read_text("utf-8", "replace")), timeout)
            if not up:
                return [f"the server did not reach Done (exit code {process.poll()}). See console.txt"], 0
            took = time.monotonic() - began
            process.stdin.write(b"stop\n")
            process.stdin.close()
            if not wait_for(process, lambda: process.poll() is not None, 180):
                return ["the server did not stop within 180 s"], took
            return ([] if process.returncode == 0 else [f"the server stopped with exit code {process.returncode}"]), took
        finally:
            if process.poll() is None:
                process.kill()


def test(server_zip, work, logs, memory, timeout):
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    with zipfile.ZipFile(server_zip) as z:
        z.extractall(work)
    if os.name != "nt":
        (work / "start.sh").chmod(0o755)
    problems, took = start(work, memory, timeout)
    log = work / "logs/latest.log"
    text = log.read_text("utf-8", "replace") if log.exists() else ""
    allowed = read_allowlist()
    problems += log_problems(text, allowed)
    for f in sorted((work / "logs/kubejs").glob("*.log")):
        problems += [f"{f.name}: {x}" for x in log_problems(f.read_text("utf-8", "replace"), allowed, kubejs=True)]
    if text and took:
        pack = work / "packwiz"
        kinds = {d.name.removesuffix("_scripts") for d in pack.glob("kubejs/*_scripts") if any(d.rglob("*.js"))} - {"client"}
        problems += script_problems(text, kinds) + config_problems(pack / "config", work / "config")
        if (work / "crash-reports").exists():
            problems.append("the server wrote a crash report")
    logs.mkdir(parents=True, exist_ok=True)
    for f in [work / "console.txt", *work.glob("logs/**/*.log"), *work.glob("crash-reports/*")]:
        if f.is_file():
            shutil.copyfile(f, logs / f.name)
    if (work / "config").exists():
        shutil.copytree(work / "config", logs / "config", dirs_exist_ok=True)
    return problems, took, len(list((work / "mods").glob("*.jar")))


def run():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("server", type=Path)
    parser.add_argument("--work", type=Path, default=p.ROOT / ".cache/server")
    parser.add_argument("--logs", type=Path, default=p.ROOT / "dist/server-logs")
    parser.add_argument("--memory", default="4G")
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    if not os.environ.get("GITHUB_ACTIONS"):
        raise p.PackError("this starts a Minecraft server with every mod. Run it on GitHub Actions")
    problems, took, jars = test(args.server, args.work.resolve(), args.logs.resolve(), args.memory, args.timeout)
    lines = [f"Server up {took:.0f} s after start.sh, downloads included, with {jars} mod jars. {len(problems)} problems."]
    print(lines[0])
    for line in problems:
        print(f"::error::{line}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines + [f"- `{x}`" for x in problems]) + "\n")
    return 1 if problems else 0


if __name__ == "__main__":
    p.main(run)
