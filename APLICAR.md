# Como aplicar esta atualização no repositório

Os arquivos deste zip têm os mesmos caminhos do seu repositório. Descompacte **por cima** da pasta do projeto (substituindo quando perguntar).

## 1. Limpar o repositório (comandos no terminal, dentro da pasta do projeto)
```
git rm -r --cached node_modules
git rm netlify/functions/ru-menu.mjs
git add -A
git commit -m "Cardápio do RU via GitHub Actions, push com janela de 15 min, limpa node_modules"
git push
```
- `node_modules` não deve ficar no GitHub: o Netlify instala as dependências sozinho a partir do `package.json`. O `.gitignore` novo impede que volte.
- `ru-menu.mjs` fica de fora porque o leitor dele erra as colunas quando uma célula ou um título quebra em duas linhas (veja o relatório). O robô novo o substitui.

## 2. GitHub
1. **Settings → Actions → General → Workflow permissions → Read and write permissions → Save.**
2. **Actions → Atualizar cardápio do RU → Run workflow.** Abra o log: ele lista os PDFs achados e marca `OK` ou `FALHA` para cada um.

## 3. Netlify
Nada novo. As variáveis das notificações continuam as mesmas: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`.

## O que cada arquivo faz
| Arquivo | Mudança |
|---|---|
| `site/index.html` | Página e cartão do Cardápio do RU (lê `cardapio.json`); abre a página pedida em `?page=ru` / `?page=cal` (links das notificações) |
| `site/sw.js` | Mostra notificações push e abre o painel ao tocar nelas; `cardapio.json` sempre vem da rede primeiro |
| `site/cardapio.json` | Dados de exemplo (Gama, 7 a 11/12). O robô substitui |
| `scripts/atualizar_cardapio.py` | Lê a página oficial `ru.unb.br/cardapio-refeitorio/`, baixa os PDFs e monta o JSON |
| `.github/workflows/cardapio.yml` | Roda o robô todo dia às 06:30 e faz o commit se algo mudou |
| `netlify/functions/push-dispatch.mjs` | Janela de 15 min nos horários (antes só funcionava se o relógio marcasse o minuto exato) |
| `package.json` | Sem `pdfjs-dist` |
| `.gitignore` | Ignora `node_modules` |

## Ainda não existe no painel
A tela para **ativar as notificações** (pedir permissão, inscrever o aparelho em `push-subscribe` e escolher preferências). Sem ela, o envio já está pronto no servidor, mas nenhum aparelho recebe.
