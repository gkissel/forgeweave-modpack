# Configuração do Forgeweave no pack

Os arquivos em `config/forgeweave/` têm só as opções que o pack decide. O resto fica com o padrão do mod. O teste do
servidor confere se cada valor continuou lá depois de ligar, então uma opção com nome errado reprova.

| Opção | Arquivo | Valor | Por quê |
|---|---|---|---|
| `classic` | `general-server.toml` | desligado | Ligado, tira armadura, Casters e níveis |
| `enableClayCasts` | `general-server.toml` | ligado | O molde de argila é o caminho antes do ouro |
| `craftCastableMaterials` | `general-server.toml` | desligado | Metal passa pela fundição |
| `spawnWithBook` | `general-server.toml` | ligado | O primeiro guia do jogador |
| `oreToIngotRatio` | `general-server.toml` | 2 | 1,5, 2, 2,5 e 3 lingotes, um passo por núcleo |
| `allowVanillaEnchanting` | `general-server.toml` | desligado | O pack melhora ferramentas com modificadores |
| `maximumLevels` | `content-server.toml` | -1 (sem limite) | Padrão do mod |
| `apotheosisAffixes` | `compat-server.toml` | ligado | Padrão do mod. O loot com ferramenta montada depende dele |
| `cobaltRate`, `arditeRate` | `worldgen-server.toml` | 20 | Padrão do mod |
| `oreProcessing` | `forms-startup.toml` | desligado | Só o Mekanism usa |
| `smallDusts` | `forms-startup.toml` | desligado | Lista de itens menor |

As duas de `forms-startup.toml` apagam itens de mundos que já existem. Depois da primeira versão jogável, não mudam mais.
