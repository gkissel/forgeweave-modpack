#!/usr/bin/env bash
# Baixa uma versão do pack e abre no launcher. Linux e macOS. No Windows use instalar-teste.ps1.
#
#   tools/instalar-teste.sh v0.1.0             uma versão, no Prism
#   tools/instalar-teste.sh dev                pack do ramo dev com uma pré-versão do Forgeweave
#   tools/instalar-teste.sh v0.1.0 curseforge
#
# Precisa do gh (https://cli.github.com) com qualquer conta do GitHub: versão de teste fica nos artefatos do Actions,
# que só abrem para quem entrou.
set -euo pipefail

repo="gkissel/forgeweave-modpack"
version="${1:-}"
launcher="${2:-prism}"
folder="${XDG_DOWNLOAD_DIR:-$HOME/Downloads}/forgeweave-modpack"

fail() { echo "$1" >&2; exit 1; }

case "$launcher" in
  prism) pattern="*.mrpack" ;;
  curseforge) pattern="*-curseforge.zip" ;;
  *) fail "Launcher desconhecido: $launcher. Use prism ou curseforge." ;;
esac
[ -n "$version" ] || fail "Diga a versão, por exemplo v0.1.0, ou dev."
command -v gh > /dev/null || fail "Falta o gh. Instale por https://cli.github.com e rode: gh auth login"

# artifact <workflow> <ramo ou etiqueta> <nome>: baixa o artefato da última execução verde
artifact() {
  local run
  run=$(gh run list -R "$repo" --workflow "$1" --branch "$2" --status success --limit 1 --json databaseId --jq '.[0].databaseId // empty')
  [ -n "$run" ] || fail "Não há execução verde de $version. Os arquivos também somem depois do prazo."
  folder="$folder/$version-$run"
  [ -f "$folder/SHA256SUMS" ] || gh run download "$run" -R "$repo" --name "$3" --dir "$folder"
}

if [ "$version" = dev ]; then
  artifact test-pack.yml dev test-pack
elif gh release view "$version" -R "$repo" > /dev/null 2>&1; then
  folder="$folder/$version"
  gh release download "$version" -R "$repo" --dir "$folder" --clobber --pattern "$pattern" --pattern SHA256SUMS
else
  artifact version.yml "$version" pack
fi

file=$(find "$folder" -maxdepth 1 -name "$pattern" | head -1)
[ -n "$file" ] || fail "Não achei $pattern em $folder."
want=$(awk -v f="$(basename "$file")" '$2 == f { print $1 }' "$folder/SHA256SUMS")
got=$( (command -v sha256sum > /dev/null && sha256sum "$file" || shasum -a 256 "$file") | cut -d' ' -f1)
[ "$want" = "$got" ] || fail "O arquivo baixado veio com defeito. Apague $folder e tente de novo."
echo "Baixado: $file"

if [ "$launcher" = curseforge ]; then
  echo "No CurseForge app: Minecraft > Create Custom Profile > Import, e escolha esse arquivo."
elif command -v prismlauncher > /dev/null; then
  prismlauncher --import "$file" > /dev/null 2>&1 &
  echo "O Prism vai abrir a janela de importação."
elif command -v flatpak > /dev/null && flatpak info org.prismlauncher.PrismLauncher > /dev/null 2>&1; then
  flatpak run --file-forwarding org.prismlauncher.PrismLauncher --import @@ "$file" @@ > /dev/null 2>&1 &
  echo "O Prism vai abrir a janela de importação."
elif [ -d "/Applications/Prism Launcher.app" ]; then
  open -a "Prism Launcher" --args --import "$file"
else
  echo "Não achei o Prism. Abra o seu, clique em Adicionar instância > Importar e escolha esse arquivo."
fi
