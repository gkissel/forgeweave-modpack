# Mods

## Preparar o PC

Python 3.11 ou mais novo e o packwiz. Com o Go instalado:

```
go install github.com/packwiz/packwiz@170b22d785959dda5876b54b7f16e1b807a57fb6
```

Se o comando `packwiz` não aparecer, ponha `~/go/bin` no PATH ou o caminho do programa na variável `PACKWIZ`.

## Pôr, atualizar e tirar

```
python3 tools/mods.py add nome
python3 tools/mods.py add nome --cf outro-nome          # nome diferente no CurseForge
python3 tools/mods.py update                           # todos
python3 tools/mods.py update kubejs
python3 tools/check.py
```

O nome é o do endereço no Modrinth. O script avisa quais dependências faltam; ponha cada uma com `add`.
Para tirar um mod, apague `mods/<nome>.pw.toml` e a entrada dele em `tools/mods.lock.json`, depois rode
`python3 tools/mods.py credits` e `packwiz refresh`.

Para segurar um mod na versão atual, escreva `pin = true` abaixo de `side` no arquivo dele e rode `packwiz refresh`.

Não use `packwiz update` nem `packwiz modrinth add`: eles gravam um site só.

## Como o par é conferido

O packwiz não procura o mesmo arquivo no outro site. O nosso script procura, e aceita em dois casos:

1. O sha1 é igual nos dois sites.
2. O nome é igual e todo o conteúdo do jar também, menos `META-INF/MANIFEST.MF` e a ordem das linhas de
   `accesstransformer.cfg`. É o caso do KubeJS e do Rhino, que sobem uma compilação para cada site: só a hora no
   manifesto muda.

Se a versão mais nova só existe em um site, o script usa a anterior que existe nos dois. O resultado fica em
`tools/mods.lock.json`.

Com os dois endereços no arquivo, o `.mrpack` aponta para o Modrinth e o `.zip` para o CurseForge. O `tools/build.py`
abre os arquivos prontos e reprova se achar um jar que `tools/one-site.toml` não permite.

## Mod que só existe em um site

Descreva o caso em `tools/one-site.toml` antes. Sem isso, a checagem reprova. No outro pack há duas saídas:

| `other-pack` | O que acontece no arquivo do outro site | O que precisa |
|---|---|---|
| `embed` | O jar vai dentro, sem alteração | A frase do autor que permite e o link dela |
| `leave-out` | O arquivo sai sem o mod | O mod rodar só no cliente, para os dois packs entrarem no mesmo servidor |

Jar dentro do arquivo do CurseForge também precisa estar na lista de mods aprovados deles (`approved-link`). Confira a
lista antes de cada versão.

```
python3 tools/mods.py add nome-do-mod --only curseforge --side client
python3 tools/mods.py add nome-do-mod --only modrinth --version ID_DA_VERSAO
```

- Se o autor pede crédito ou link, cumpra também nas páginas do pack.
- Quando um autor autorizar um mod que estava de fora, troque `leave-out` por `embed`, preencha `permission` e
  `permission-link` e rode `python3 tools/mods.py credits` e `packwiz refresh`.
- Se um mod do pack faz o papel de outro que alguém pede, escreva em `[stands-in-for]` o nome dele e o id do outro.

`--version` também trava o mod: `update` passa por ele. Para destravar, tire `pin = true` do arquivo em `mods/`.

## Teclas

O mapa é `keys/teclas.toml`. O `tools/mods.py` gera o arquivo do Default Options a partir dele, só com os mods do pack.
Quando um mod entrar, ponha as teclas dele no mapa. Depois de mudar o mapa, rode `python3 tools/mods.py credits` e
`packwiz refresh`. Se um mod tem outro nome no Modrinth, ponha no mapa:

```toml
[nomes]
"Nome no Modrinth" = "Nome no mapa"
```
