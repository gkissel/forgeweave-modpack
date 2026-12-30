#!/usr/bin/env python3
"""Proves that each check catches what it is there for. Runs without network: python3 tools/tests/test_tools.py"""
import io
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402
import checar_teclas  # noqa: E402
import changelog  # noqa: E402
import check  # noqa: E402
import mods  # noqa: E402
import packlib as p  # noqa: E402
import server_test  # noqa: E402


def jar(**entries):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for k, v in entries.items():
            z.writestr("META-INF/MANIFEST.MF" if k == "manifest" else k, v)
    return out.getvalue()


ONE_SITE = """
[map-extra]
only-on = "curseforge"
other-pack = "embed"
reason = "x"
license = "x"
permission = "yes"
permission-link = "https://example.org"
checked = 2026-01-01

[far-extra]
only-on = "modrinth"
other-pack = "embed"
reason = "x"
license = "x"
permission = "yes"
permission-link = "https://example.org"
approved-link = "https://example.org/list"
checked = 2026-01-01

[key-extra]
only-on = "curseforge"
other-pack = "leave-out"
reason = "x"
license = "x"
checked = 2026-01-01
"""
KEYS = """
[[tecla]]
mod = "Alpha's Mod"
id = "key.alpha.open"
acao = "Abrir"
padrao = "key.keyboard.w"
pack = "key.keyboard.o"
contexto = "jogo"
uso = "apertar"
mudou = true
[[tecla]]
mod = "Beta"
id = "key.beta.*"
acao = "Abrir"
padrao = "key.keyboard.w"
pack = "key.keyboard.p"
contexto = "jogo"
uso = "apertar"
mudou = true
[sem_tecla]
conferidos = ["Gamma"]
"""


class PackCase(unittest.TestCase):
    """Works on a copy of this pack, so the pack itself also has to be clean."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        check.copy_tree(p.ROOT, p.git_files(), self.root)
        shutil.rmtree(self.root / "testing", ignore_errors=True)
        self.write(p.ONE_SITE, ONE_SITE)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)

    def problems(self, **kw):
        return check.run_checks(self.root, index=False, **kw)[0]

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())

    def expect(self, fragment, **kw):
        found = self.problems(**kw)
        self.assertTrue(any(fragment in x for x in found), f"{fragment!r} not in {found}")

    def edit(self, name, old, new):
        text = (self.root / name).read_text("utf-8")
        self.assertIn(old, text)
        self.write(name, text.replace(old, new, 1))


class Checks(PackCase):
    def test_pack_is_clean(self):
        self.assertEqual(self.problems(), [])

    def test_jar(self):
        self.write("mods/thing.jar", jar(a="1"))
        subprocess.run(["git", "add", "-f", "mods/thing.jar"], cwd=self.root, check=True)  # .gitignore hides it otherwise
        self.expect("mods/thing.jar")

    def test_renamed_jar(self):
        self.write("config/notes.txt", jar(a="1"))
        self.expect("config/notes.txt")

    def test_broken_toml_and_json(self):
        self.write("config/a.toml", "x = ")
        self.write("config/b.json", '{"a": 1, "a": 2}')
        self.expect("config/a.toml")
        self.expect("repeated key a")

    def test_one_site_only(self):
        self.edit("mods/kubejs.pw.toml", "[update.curseforge]\nfile-id = 9396059\nproject-id = 238086\n", "")
        self.expect("only has a modrinth address")

    def test_other_download_host(self):
        self.edit("mods/forgeweave.pw.toml", "https://cdn.modrinth.com/data/", "https://github.com/")
        self.expect("the download has to come from")

    def test_other_curseforge_file(self):
        self.edit("mods/balm.pw.toml", "file-id = ", "file-id = 9")
        self.expect("does not match tools/mods.lock.json")

    def test_missing_dependency(self):
        (self.root / "mods/rhino.pw.toml").unlink()
        lock = p.load_lock(self.root)
        del lock["rhino"]
        self.write(p.LOCK, json.dumps(lock))
        self.expect("from Modrinth, which is not in the pack")
        self.expect("from CurseForge, which is not in the pack")

    def test_languages(self):
        self.write("kubejs/assets/x/lang/en_us.json", '{"a": "A %s", "b": "B", "c": "C"}')
        self.expect("pt_br.json is missing")
        self.write("kubejs/assets/x/lang/pt_br.json", '{"a": "A", "c": " ", "d": "D"}')
        for text in ("b has no pt_br text", "d has no en_us text", "c is empty in pt_br", "a has different placeholders"):
            self.expect(text)

    def test_quest_languages(self):
        self.write("quests/one.toml", '[[quest]]\ntitle = { en_us = "First iron" }\n')
        self.expect("quest[0].title has no pt_br text")

    def test_release_notes_pair(self):
        self.write("docs/changelog/v9.9.9.en.md", "x")
        self.expect("docs/changelog/v9.9.9: has en but not the other language")

    def test_keys(self):
        self.edit("keys/teclas.toml", 'pack = "key.keyboard.t"', 'pack = "key.keyboard.w"')
        self.expect("key.keyboard.w does Minecraft")

    def test_generated_keys(self):
        self.write(check.KEYS, "key_key.other:key.keyboard.o:NONE\n")
        self.expect("keybindings.txt is out of date")

    def test_keys_only_for_mods_in_the_pack(self):
        data = tomllib.loads(KEYS)
        self.assertEqual(checar_teclas.gerar(data, ["Gamma"]), ("", []))
        self.assertEqual(checar_teclas.gerar(data, ["Alpha’s Mod (NeoForge)", "Beta"]),
                         ("key_key.alpha.open:key.keyboard.o:NONE\n", ["Beta"]))
        self.assertEqual(checar_teclas.sem_registro(data, ["Beta", "Gamma", "Delta"]), ["Delta"])

    def test_one_site_needs_permission(self):
        self.one_site("map-extra")
        self.assertEqual(self.problems(), [])
        (self.root / p.ONE_SITE).unlink()
        self.expect("describe the exception in tools/one-site.toml")

    def test_permission_is_for_the_other_site(self):
        self.edit(p.ONE_SITE, 'only-on = "curseforge"', 'only-on = "modrinth"')
        self.one_site("map-extra")
        self.expect("only has a curseforge address")

    def test_permission_needs_its_words(self):
        self.edit(p.ONE_SITE, "permission = ", "note = ")
        self.expect("map-extra needs permission")

    def test_approved_list_for_a_jar_in_the_curseforge_file(self):
        self.edit(p.ONE_SITE, "approved-link = ", "note = ")
        self.expect("far-extra needs approved-link")

    def test_left_out_of_one_file(self):
        self.one_site("key-extra")
        self.assertEqual(self.problems(), [])
        self.assertNotIn("mods/key-extra.pw.toml", build.mods_for(self.root, "modrinth"))
        self.assertIn("mods/key-extra.pw.toml", build.mods_for(self.root, "curseforge"))
        self.assertIn("(só no pack do CurseForge", (self.root / mods.CREDITS).read_text("utf-8"))
        self.edit("mods/key-extra.pw.toml", 'side = "client"', 'side = "both"')
        self.expect("has to be client only")

    def test_permission_arrives_later(self):
        self.one_site("key-extra")
        self.edit(p.ONE_SITE, 'other-pack = "leave-out"', 'other-pack = "embed"\npermission = "yes"\npermission-link = "https://x"')
        self.expect("Run tools/mods.py credits")
        mods.save(self.root, p.load_lock(self.root))
        self.assertEqual(self.problems(), [])
        self.assertIn("mods/key-extra.pw.toml", build.mods_for(self.root, "modrinth"))

    def test_stand_in(self):
        lock = {"a": {"modrinth": {"project": "A"}, "curseforge": None, "requires": ["fabric"], "requires-curseforge": []}}
        self.assertEqual(len(mods.missing_requirements(lock, {})), 1)
        self.assertEqual(mods.missing_requirements(lock, {"a": ["fabric"]}), [])

    def one_site(self, slug):
        entry = {"name": slug, "version": "1", "match": "one-site", "modrinth": None,
                 "file": {"filename": "x.jar", "url": p.CURSEFORGE_CDN + "1/2/x.jar", "size": 1, "sha1": "a", "sha512": "b"},
                 "curseforge": {"project": 1, "slug": slug, "file": 2, "sha1": "a", "third-party": True},
                 "authors": ["x"], "license": "x", "license-url": None, "requires": [], "requires-curseforge": []}
        self.write(f"mods/{slug}.pw.toml", mods.pw_toml(slug, "client", entry))
        mods.save(self.root, p.load_lock(self.root) | {slug: entry})

    def test_test_build_stops_at_main(self):
        self.write(p.TEST_OVERRIDE, 'source = "public"\n')
        self.assertEqual(self.problems(), [])
        self.expect("a Forgeweave test build cannot go to main", main=True)


class Pairs(unittest.TestCase):
    ours = {"id": "v", "files": [{"primary": True, "filename": "a.jar", "url": "https://m/a.jar", "hashes": {}}]}

    def pair(self, mine, theirs, name="a.jar"):
        self.ours["files"][0]["hashes"] = {"sha1": p.digest(mine, "sha1"), "sha512": p.digest(mine, "sha512")}
        file = {"id": 1, "fileName": name, "isAvailable": True, "downloadUrl": "https://c/a.jar",
                "hashes": [{"algo": 1, "value": p.digest(theirs, "sha1")}]}
        return mods.match(self.ours, [file], {"https://m/a.jar": mine, "https://c/a.jar": theirs}.get)[1]

    def test_same_file_even_with_another_name(self):
        self.assertEqual(self.pair(jar(a="1"), jar(a="1"), "b.jar"), "identical")

    def test_only_the_build_stamp_differs(self):
        self.assertEqual(self.pair(jar(a="1", manifest="10:00"), jar(a="1", manifest="10:01")), "same-content")

    def test_jars_inside(self):
        a, b = jar(x="1", manifest="10:00"), jar(x="1", manifest="10:01")
        self.assertEqual(self.pair(jar(**{"in.jar": a}), jar(**{"in.jar": b})), "same-content")
        self.assertIsNone(self.pair(jar(**{"in.jar": a}), jar(**{"in.jar": jar(x="2")})))

    def test_access_transformer_order(self):
        at = "META-INF/accesstransformer.cfg"
        self.assertEqual(self.pair(jar(**{at: "a\nb\n"}), jar(**{at: "b\na\n"})), "same-content")
        self.assertIsNone(self.pair(jar(**{at: "a\nb\n"}), jar(**{at: "a\nc\n"})))

    def test_same_name_other_content(self):
        self.assertIsNone(self.pair(jar(a="1"), jar(a="2")))

    def test_other_name_other_content(self):
        self.assertIsNone(self.pair(jar(a="1"), jar(a="2"), "b.jar"))


class Exports(unittest.TestCase):
    def test_stray_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, files in (("a", ["x"]), ("b", ["x", "build.txt"])):
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "index.toml").write_text("".join(f'[[files]]\nfile = "{f}"\nhash = "1"\n' for f in files))
            build.check_committed_index(Path(tmp) / "a", Path(tmp) / "a")
            with self.assertRaisesRegex(p.PackError, "build.txt"):
                build.check_committed_index(Path(tmp) / "a", Path(tmp) / "b")

    def test_embedded_jar(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.zip"
            for name in ("overrides/mods/a.jar", "overrides/config/a.txt"):
                with zipfile.ZipFile(path, "w") as z:
                    z.writestr(name, jar(a="1"))
                with self.assertRaisesRegex(p.PackError, "is inside the file"):
                    build.open_zip(path)
                build.open_zip(path, {name})


class Logs(unittest.TestCase):
    def problems(self, line, **kw):
        return server_test.log_problems(line, server_test.read_allowlist(), **kw)

    def test_flagged(self):
        for line in (
            "[12:00:00] [Server thread/ERROR] [minecraft/RecipeManager]: Parsing error loading recipe x:y",
            "[12:00:00] [main/ERROR] [minecraft/TagLoader]: Couldn't load tag c:ores as it is missing following references",
            "[12:00:00] [Server thread/WARN] [x/]: Failed to load loot table a:b",
            "[12:00:00] [main/WARN] [x/]: Configuration file /x/config/create-server.toml is not correct. Correcting",
        ):
            self.assertEqual(len(self.problems(line)), 1, line)
        self.assertEqual(len(self.problems("[12:00:00] [ERROR] server_scripts:main.js#3: x is not defined", kubejs=True)), 1)

    def test_accepted(self):
        for line in (
            "[12:00:00] [Server thread/INFO] [minecraft/RecipeManager]: Loaded 1290 recipes",
            "[12:00:00] [main/ERROR] [net.neoforged.fml.loading.moddiscovery.ModFile/LOADING]: Access transformer file "
            "accesstransformer.cfg provided by mod flywheel does not exist!",
            "[12:00:00] [main/WARN] [x/]: Advanced terminal features are not available in this environment",
            "[12:00:00] [main/WARN] [ne.ne.fm.co.ConfigTracker/CONFIG]: Configuration file "
            "/x/config/forgeweave/general-server.toml is not correct. Correcting",
        ):
            self.assertEqual(self.problems(line), [], line)

    def test_scripts(self):
        self.assertEqual(server_test.script_problems("Loaded 1/1 KubeJS server scripts in 0.1 s", {"server"}), [])
        self.assertEqual(len(server_test.script_problems("Loaded 1/2 KubeJS server scripts", {"server", "startup"})), 2)

    def test_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            ours, server = Path(tmp) / "a", Path(tmp) / "b"
            for folder, text in ((ours, "[x]\na = 1\nb = 2\nc = 3\n"), (server, "[x]\na = 1\nb = 9\n")):
                folder.mkdir()
                (folder / "m-server.toml").write_text(text)
            found = server_test.config_problems(ours, server)
            self.assertEqual(len(found), 2, found)


class Changelog(unittest.TestCase):
    def test_sections(self):
        old = {"a": {"name": "Alpha", "version": "1"}, "b": {"name": "Beta", "version": "1"}}
        new = {"b": {"name": "Beta", "version": "2"}, "c": {"name": "Gamma", "version": "1"}}
        changes = changelog.compare(old, new)
        self.assertEqual(changes, (["Gamma 1"], ["Alpha"], ["Beta: 1 → 2"]))
        text = "\n".join(changelog.section("pt-br", "Notas.", "v0.1.0", changes, ("1", "2")))
        for part in ("Mods desde a v0.1.0", "**Adicionados**", "**Removidos**", "**Atualizados**", "NeoForge 1 para 2"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
