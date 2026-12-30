# Versões

Este repositório é público. Uma etiqueta gera os arquivos para teste, mas não cria release: isso só acontece à mão.

## Fazer uma versão de teste

1. No `dev`, suba `version` em `pack.toml` e rode `packwiz refresh`.
2. Escreva `docs/changelog/vX.Y.Z.en.md` e `vX.Y.Z.pt-br.md`. Conte só o que o jogador vai notar: a lista de mods que
   entraram, saíram e mudaram é automática.
3. Abra um PR do `dev` para o `main`. Espere Checks e Server ficarem verdes e faça o merge com **Create a merge commit**.
4. Crie a etiqueta no `main`. Só mantenedores conseguem, e etiqueta criada não muda nem some:

   ```
   git switch main && git pull
   git tag v0.1.0 && git push origin v0.1.0
   ```

5. A execução **Version** guarda por 90 dias, no artefato `pack`, o `.mrpack`, o `.zip` do CurseForge, o pack de
   servidor, `SHA256SUMS` e o changelog.
6. Instale e jogue: `tools/instalar-teste.sh v0.1.0`, ou `tools\instalar-teste.ps1 v0.1.0` no Windows.

Se o teste do servidor reprovar, baixe `server-logs` na página da execução. Uma linha inofensiva de outro mod entra em
`tools/log-allowlist.txt` com o motivo. Erro do Forgeweave se corrige no Forgeweave.

## Publicar

Em Actions > Publish > Run workflow, no `main`, escolha a etiqueta e o lugar. A execução usa os arquivos que a etiqueta
já gerou e espera a aprovação de um mantenedor no ambiente `publish`.

| Lugar | O que faz |
|---|---|
| github pre-release | Release pública marcada como pré-release, com "test version" no título |
| github release | Release pública normal |
| modrinth, curseforge | Desligado até a configuração abaixo |

Etiquetas `v0.0.x` testam a pipeline e nunca podem ser publicadas.

## Ligar o Modrinth e o CurseForge

A primeira versão sobe à mão nos dois sites, porque é ali que os projetos nascem. Depois:

1. Em Settings > Secrets and variables > Actions > Variables, crie `MODRINTH_PROJECT_ID` e `CURSEFORGE_PROJECT_ID`.
2. Em Settings > Environments > publish, crie os segredos `MODRINTH_TOKEN` e `CURSEFORGE_TOKEN`. Nunca fora do ambiente. O
   do Modrinth só precisa da permissão de criar versões.
3. Crie a variável `PUBLISH_ENABLED` com o valor `true`.

Se faltar alguma coisa, a execução para antes de enviar e diz o que falta. Esse envio nunca rodou de verdade: na primeira
vez, publique em um site só e confira a página. O pack de servidor sobe à mão no CurseForge, como arquivo adicional.

## PR de fora

Actions de quem não é colaborador só roda depois da aprovação de alguém com escrita. Leia o PR antes, principalmente
`.github/` e `tools/`. Ele roda sem segredos e com permissão só de leitura.
