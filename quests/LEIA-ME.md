# Quests

Aqui fica a fonte das quests, em um formato nosso. Um script vai gerar daqui os arquivos do mod de quests, dentro de
`kubejs/` ou `config/`. A pasta não vai para o jogador.

Vazia por enquanto.

Todo texto leva as duas línguas lado a lado, em TOML ou JSON:

```toml
title = { en_us = "First iron", pt_br = "Primeiro ferro" }
```

A checagem de todo push reprova texto que só tem uma das duas, texto vazio e `%s` que só aparece em uma delas.
