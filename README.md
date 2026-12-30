# Forgeweave Modpack

The official modpack for [Forgeweave](https://modrinth.com/mod/forgeweave), for Minecraft 1.21.1 on NeoForge.

**In development, with no release date.** There is nothing to download and play yet. The mods in here now are the ones
that test the build, and they do not say what the pack will be.

**Em desenvolvimento, sem data de lançamento.** Ainda não há nada para baixar e jogar. Os mods daqui só testam a
montagem e não dizem como o pack vai ser.

## Working on it

The guides are in Portuguese: [mods](docs/mods.md), [test versions](docs/testar-forgeweave.md),
[versions and releases](docs/release.md), [Forgeweave settings](docs/config-forgeweave.md).

| Folder | What is in it |
|---|---|
| `mods/` | One file per mod, with its address on Modrinth and on CurseForge. No jars |
| `config/` | Only the options the pack decides |
| `kubejs/` | Recipes, loot, tags and texts |
| `keys/` | The key map that the default keys come from |
| `quests/`, `resourcepacks/` | Empty for now |
| `tools/` | Our scripts, for Python 3.11 or newer |

`dev` takes all the work. `main` takes pull requests from `dev` that pass the checks and start a dedicated server.

## License

The files in this repository are under the [MIT license](LICENSE). The mods are not ours to license: each one keeps its
own, listed in [docs/credits.md](docs/credits.md).
