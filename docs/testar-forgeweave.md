# Testar o pack com outro Forgeweave

`mods/forgeweave.pw.toml` fica sempre na versão lançada nos dois sites. O jar de teste entra por outro caminho.

Este repositório é público. Um jar que ainda não pode ser visto por todos fica no seu PC.

## Jar do seu PC

```
python3 tools/build.py --test --jar ~/forgeweave/build/libs/forgeweave-1.3.5.jar
```

Os três arquivos saem em `dist/` com `-test` no nome e o jar dentro. Nada é enviado. Importe o `.mrpack` no Prism ou mande
para quem vai testar. O script recusa jar de outro mod ou de outra versão do Minecraft.

## Pré-versão que já está no GitHub do mod

1. No `dev`:

   ```
   python3 tools/testjar.py set --tag mc1.21.1-v1.3.5-beta.1
   ```

2. Faça commit de `testing/forgeweave.toml` e push. O Actions monta o pack e sobe um servidor com ele. A checagem do
   `main` reprova enquanto esse arquivo existir.
3. Instale com `tools/instalar-teste.sh dev`, ou `tools\instalar-teste.ps1 dev` no Windows. O pack fica guardado por
   7 dias.
4. Quando a versão sair nos dois sites:

   ```
   python3 tools/testjar.py clear
   python3 tools/mods.py update forgeweave
   ```
