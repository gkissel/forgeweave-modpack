#!/usr/bin/env python3
"""Confere teclas.toml. Sai com 1 se uma tecla abrir duas coisas no mesmo lugar.

  checar_teclas.py teclas.toml                      confere o mapa do pack
  checar_teclas.py teclas.toml --padrao             mostra os conflitos de fabrica (nao falha)
  checar_teclas.py teclas.toml --gerar [SAIDA]      escreve o keybindings.txt do Default Options, so com os mods que
                                                    estao no pack
  checar_teclas.py teclas.toml --jogo ARQUIVO       compara com o keybindings.txt salvo pelo jogo
"""
import fnmatch, os, re, sys, tomllib

import packlib

SEM = "key.keyboard.unknown"
SAIDA = "config/defaultoptions/keybindings.txt"

# telas_de_inventario, no mapa, acrescenta as telas de cada mod.
INVENTARIO = {"jogo", "ambos", "tela", "tela:item", "tela:bau", "tela:jei-lista"}

def junto(a, b, telas):
    inventario = INVENTARIO | set(telas)
    a, b = a["contexto"], b["contexto"]
    if a == b:
        return True
    if "ambos" in (a, b):
        return a in inventario and b in inventario
    return "tela" in (a, b) and a in inventario - {"jogo"} and b in inventario - {"jogo"}

def conflitos(dados, campo):
    teclas, telas = dados["tecla"], dados.get("telas_de_inventario", [])
    achados = []
    vivas = [t for t in teclas if t[campo] != SEM]
    for i, a in enumerate(vivas):
        for b in vivas[i + 1:]:
            if a[campo] != b[campo] or a.get(campo + "_mod", "") != b.get(campo + "_mod", ""):
                continue
            # Dois mods alternativos nunca entram juntos.
            if a.get("condicao") and b.get("condicao") and a["condicao"] != b["condicao"]:
                continue
            modificador = a[campo].split(".")[-1] in ("shift", "control", "alt")
            if modificador and "segurar" in (a["uso"], b["uso"]):
                continue
            if junto(a, b, telas):
                achados.append((a, b))
    return achados

def simples(nome):
    """So letras e numeros, para o mesmo nome com outro apostrofo ou espaco ainda bater."""
    return re.sub(r"[^a-z0-9]", "", nome.lower())

def nome_no_mapa(dados, nome):
    """Como o mapa chama um mod do pack. A tabela [nomes] resolve os que tem outro nome no Modrinth."""
    return simples(dados.get("nomes", {}).get(nome) or re.sub(r"\(.*", "", nome))

def gerar(dados, mods):
    """(texto do keybindings.txt, mods com id que ainda tem *). mods: nomes dos mods que estao no pack."""
    presentes = {nome_no_mapa(dados, m) for m in mods} | {simples("Minecraft")}
    minhas = [t for t in dados["tecla"] if t.get("mudou") and simples(t["mod"]) in presentes]
    linhas = [f"key_{t['id']}:{t['pack']}:{t.get('pack_mod') or 'NONE'}\n" for t in minhas if "*" not in t["id"]]
    return "".join(linhas), sorted({t["mod"] for t in minhas if "*" in t["id"]})

def sem_registro(dados, mods):
    """Mods do pack que o mapa nao cita, nem na lista dos que nao tem tecla."""
    sem = dados.get("sem_tecla", {})
    citados = {simples(t["mod"]) for t in dados["tecla"]} | {simples(n) for n in sem.get("conferidos", [])}
    citados |= {simples(re.sub(r"\(.*", "", n)) for n in sem.get("nao_conferidos", [])}
    return sorted(m for m in mods if nome_no_mapa(dados, m) not in citados)

def main():
    dados = tomllib.load(open(sys.argv[1], "rb"))
    teclas = dados["tecla"]
    args = sys.argv[2:]
    if args[:1] == ["--gerar"]:
        saida = args[1] if len(args) > 1 else str(packlib.ROOT / SAIDA)
        texto, incertos = gerar(dados, [e["name"] for e in packlib.load_lock().values()])
        os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
        with open(saida, "w", encoding="utf-8") as f:
            f.write(texto)
        for mod in incertos:
            print(f"FALTA o id certo de {mod}: ainda tem * no mapa")
        print(f"{len(texto.splitlines())} teclas em {saida}")
        return 0
    campo = "padrao" if args[:1] == ["--padrao"] else "pack"
    achados = conflitos(dados, campo)
    for a, b in achados:
        print(f"CONFLITO {a[campo]}: {a['mod']} / {a['acao']}  x  {b['mod']} / {b['acao']}")
    erro = bool(achados) and campo == "pack"
    if args[:1] == ["--jogo"]:
        for linha in open(args[1], encoding="utf-8"):
            partes = linha.strip().removeprefix("key_").split(":")
            if len(partes) < 2:
                continue
            nome, tecla = partes[0], partes[1]
            meu = next((t for t in teclas if fnmatch.fnmatch(nome, t["id"])), None)
            if meu is None and tecla != SEM:
                print(f"TECLA NOVA fora da tabela: {nome} em {tecla}"); erro = True
            elif meu and "*" not in meu["id"] and tecla != meu["pack"]:
                print(f"DIFERENTE do esperado: {nome} esta em {tecla}, a tabela diz {meu['pack']}"); erro = True
    print(f"{len(teclas)} teclas, {len(achados)} conflitos em '{campo}'")
    return 1 if erro else 0

if __name__ == "__main__":
    sys.exit(main())
