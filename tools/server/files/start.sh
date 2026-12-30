#!/usr/bin/env bash
# @NAME@ @VERSION@: downloads the mods and NeoForge on the first run, then starts the server.
set -euo pipefail
cd "$(dirname "$0")"

java="${JAVA:-java}"
major=$("$java" -version 2>&1 | sed -n 's/.*version "\([0-9]*\).*/\1/p' | head -1)
if [ "${major:-0}" -lt 21 ]; then
  echo "Java 21 is needed (found: ${major:-none}). Precisa do Java 21." >&2
  exit 1
fi

sha256() {
  if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1
}

# get <url> <file> <sha256>
get() {
  if [ -f "$2" ] && [ "$(sha256 "$2")" = "$3" ]; then return; fi
  echo "Downloading $2"
  curl -fsSL --retry 3 -o "$2.part" "$1"
  if [ "$(sha256 "$2.part")" != "$3" ]; then
    rm -f "$2.part"
    echo "$2: the download is damaged or was changed. Try again." >&2
    exit 1
  fi
  mv "$2.part" "$2"
}

get "@PACKWIZ_URL@" packwiz-installer.jar "@PACKWIZ_SHA256@"
"$java" -cp packwiz-installer.jar link.infra.packwiz.installer.Main -g -s server packwiz/pack.toml

# Written once, so an update never replaces the owner's own settings.
[ -f user_jvm_args.txt ] || printf '%s\n' "# Memory for the server." "-Xmx6G" > user_jvm_args.txt
[ -f server.properties ] || echo "motd=@NAME@" > server.properties

args="libraries/net/neoforged/neoforge/@NEOFORGE@/unix_args.txt"
if [ ! -f "$args" ]; then
  get "@NEOFORGE_URL@" neoforge-installer.jar "@NEOFORGE_SHA256@"
  "$java" -jar neoforge-installer.jar --installServer
  rm -f neoforge-installer.jar neoforge-installer.jar.log run.sh run.bat
fi

if ! grep -qs '^eula=true' eula.txt; then
  echo "Read https://aka.ms/MinecraftEULA and, if you agree, write eula=true in eula.txt. Then start again."
  echo "Leia https://aka.ms/MinecraftEULA e, se concordar, escreva eula=true em eula.txt. Depois inicie de novo."
  [ -f eula.txt ] || echo "eula=false" > eula.txt
  exit 1
fi

exec "$java" @user_jvm_args.txt @"$args" nogui "$@"
