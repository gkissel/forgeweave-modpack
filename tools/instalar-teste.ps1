<#
Baixa uma versão do pack e abre no launcher. Windows.

  powershell -ExecutionPolicy Bypass -File tools\instalar-teste.ps1 v0.1.0                 uma versão, no Prism
  powershell -ExecutionPolicy Bypass -File tools\instalar-teste.ps1 dev                    pack do ramo dev
  powershell -ExecutionPolicy Bypass -File tools\instalar-teste.ps1 v0.1.0 curseforge

Precisa do gh (https://cli.github.com) com qualquer conta do GitHub: versão de teste fica nos artefatos do Actions, que
só abrem para quem entrou. O arquivo funciona sozinho, sem clonar o repositório.
#>
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [ValidateSet("prism", "curseforge")][string]$Launcher = "prism"
)
$ErrorActionPreference = "Stop"
$repo = "gkissel/forgeweave-modpack"
$folder = Join-Path $HOME "Downloads\forgeweave-modpack"
$pattern = if ($Launcher -eq "prism") { "*.mrpack" } else { "*-curseforge.zip" }

function Fail($message) { Write-Host $message -ForegroundColor Red; exit 1 }

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    Fail "Falta o gh. Instale por https://cli.github.com e rode: gh auth login"
}

# Baixa o artefato da última execução verde
function Get-Artifact($workflow, $branch, $name) {
    $run = gh run list -R $repo --workflow $workflow --branch $branch --status success --limit 1 --json databaseId --jq '.[0].databaseId'
    if (-not $run) { Fail "Não há execução verde de $Version. Os arquivos também somem depois do prazo." }
    $script:folder = Join-Path $folder "$Version-$run"
    if (-not (Test-Path (Join-Path $script:folder "SHA256SUMS"))) { gh run download $run -R $repo --name $name --dir $script:folder }
}

$releases = @(gh release list -R $repo --json tagName --jq '.[].tagName')
if ($Version -eq "dev") {
    Get-Artifact "test-pack.yml" "dev" "test-pack"
} elseif ($releases -contains $Version) {
    $folder = Join-Path $folder $Version
    gh release download $Version -R $repo --dir $folder --clobber --pattern $pattern --pattern SHA256SUMS
} else {
    Get-Artifact "version.yml" $Version "pack"
}
if ($LASTEXITCODE -ne 0) { Fail "O download falhou." }

$file = Get-ChildItem -Path $folder -Filter $pattern | Select-Object -First 1
if (-not $file) { Fail "Não achei $pattern em $folder." }
$line = Get-Content (Join-Path $folder "SHA256SUMS") | Where-Object { $_.EndsWith("  " + $file.Name) }
if (-not $line -or $line.Split(" ")[0] -ne (Get-FileHash $file.FullName -Algorithm SHA256).Hash) {
    Fail "O arquivo baixado veio com defeito. Apague $folder e tente de novo."
}
Write-Host "Baixado: $($file.FullName)"

if ($Launcher -eq "curseforge") {
    Write-Host "No CurseForge app: Minecraft > Create Custom Profile > Import, e escolha esse arquivo."
    exit 0
}
$prism = @((Join-Path "$env:LOCALAPPDATA" "Programs\PrismLauncher\prismlauncher.exe"),
           (Join-Path "$env:ProgramFiles" "PrismLauncher\prismlauncher.exe")) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($prism) {
    Start-Process $prism -ArgumentList "--import", "`"$($file.FullName)`""
    Write-Host "O Prism vai abrir a janela de importação."
} else {
    Write-Host "Não achei o Prism. Abra o seu, clique em Adicionar instância > Importar e escolha esse arquivo."
}
