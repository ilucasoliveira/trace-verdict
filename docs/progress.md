# Progresso

## Feito
- Fase 1, etapa 1A: base do projeto (uv, ruff, pytest, estrutura de pastas). PR #1 mergeado.
- Fase 1, etapa 1B: contrato com os 5 invariantes (`src/traceverdict/contract.py`) e
  `tests/test_contract.py`. Commit na branch `feat/contract`.
- Fase 1, etapa 1C: simulador SQLite com confirmação perdida e chave de idempotência
  (`src/traceverdict/simulator.py`) e `tests/test_simulator.py`. Commit na branch `feat/simulator`.
- Fase 1, etapa 1D: cliente ingênuo e cliente que reconcilia (`src/traceverdict/agents/rules.py`)
  e `tests/test_agents.py`. 22 testes no total. Commit na branch `feat/agents`.
- Fase 1, etapa 1E: verificador independente (`src/traceverdict/verifier.py`) e
  `tests/test_verifier.py`. 26 testes no total. Commit na branch `feat/verifier`.
- Fase 1, etapa 1F: formato dos cenários e executor (`src/traceverdict/scenario.py`), cinco
  cenários em `cases/` e `tests/test_scenarios.py`. 39 testes no total. Commit na branch
  `feat/scenarios`.
- Fase 1, etapa 1G: os outros 15 cenários em `cases/`, completando os 20 da fase. O cliente que
  reconcilia passa em todos; o ingênuo passa só nos 4 sem falha. 69 testes no total. Commit na
  branch `feat/more-scenarios`.
- Fase 1, etapa 1H: rastros e replay offline (`src/traceverdict/replay.py`), comandos `record` e
  `replay` (`src/traceverdict/cli.py`), 40 rastros em `traces/` e `tests/test_replay.py`. 115 testes
  no total. Commit na branch `feat/replay`.
- Fase 1, etapa 1I: CI no GitHub Actions (`.github/workflows/ci.yml`) com ruff e pytest. Commit na
  branch `feat/ci`.
- Fase 1: `README.md` em inglês com o diff de estado. Commit na branch `docs/readme`.
- `.gitattributes` fixa fim de linha LF, para o `record` não marcar os rastros como modificados no
  Windows. Commit local na branch `chore/line-endings`, ainda sem push.

- Fase 2, etapa 2A: API com `POST /runs` e `GET /runs/{id}` (`src/traceverdict/api.py`) e
  `tests/test_api.py`. 122 testes no total. Commit local na branch `feat/api`.
- Fase 2, etapa 2B: agente com modelo (`src/traceverdict/agents/model.py`) e
  `tests/test_model_agent.py`, com respostas simuladas e sem rede. 138 testes no total. Commit local
  na branch `feat/model-agent`.
- Fase 2, etapa 2C: classificação das execuções (`src/traceverdict/report.py`), comando
  `traceverdict live` e `tests/test_live.py`. 145 testes no total. Commit local na branch
  `feat/live-report`.
- Fase 2, etapa 2D: `Dockerfile` e `docker-compose.yml`, com o Ollama no perfil opcional `live`.
  Conferido na máquina: a execução sobrevive à recriação do container. Commit local na branch
  `feat/docker`.
- Fase 2, etapa 2E: Qwen3-1.7B rodado nos 20 cenários (1 aprovado, 5 falhas do modelo, 14 falhas
  após erro da ferramenta, 0 erros de infraestrutura), 20 rastros em `traces/live/`, README e versão
  0.2.0. 166 testes no total. Commit local na branch `feat/live-run`.

- Fase 3, etapa 3A: comparação pareada (`src/traceverdict/compare.py`), comando `traceverdict compare`,
  pedidos `v1` e `v2` e uma pasta de rastros por versão. `tests/test_compare.py`. 172 testes no total.
  Commit local na branch `feat/paired-comparison`.
- Fase 3, etapa 3B: tokens e duração no rastro, p95 e tokens por tarefa aprovada
  (`describe_usage` em `src/traceverdict/report.py`) e `tests/test_report.py`. 178 testes no total.
  Commit local na branch `feat/cost-latency`.
- Fase 3, etapa 3C: manifesto no PostgreSQL (`src/traceverdict/manifest.py`), comando
  `traceverdict batch`, `compare --batch`, perfil `batch` no Compose e banco no CI.
  `tests/test_manifest.py`. 184 testes no total. Commit local na branch `feat/manifest`.
- Fase 3, etapa 3D: `batch --workers`, trava por linha e retomada depois de o processo morrer. 188
  testes no total. Commit local na branch `feat/concurrent-batch`.
- Fase 3, etapa 3E: spans do OpenTelemetry (`src/traceverdict/telemetry.py`) e comando
  `traceverdict export` (`src/traceverdict/export.py`). 258 testes no total. Commit local na branch
  `feat/telemetry`.
- Fase 3, etapa 3F: `v1` e `v2` rodados no Qwen3-1.7B (12 e 13 aprovados em 20; 6 corrigidos e 5
  regredidos), rastros em `traces/live/`, README e versão 0.3.0. 298 testes no total. Commit local na
  branch `feat/compare-prompts`.

- Fase 4, etapa 4A: `batch --repeat N`, coluna `attempt` no manifesto com migração da tabela antiga, e
  relatório de cenários sempre aprovados, nunca aprovados e instáveis (`describe_repeats` em
  `src/traceverdict/report.py`). 304 testes no total. Commit local na branch `feat/repeats`.

- Fase 4, etapa 4B: `compare` usa todas as tentativas de um lote. Novo grupo `unstable` com as
  contagens (`x 2/5 -> 4/5`). Sempre aprovado na base e alguma falha na candidata conta como regressão.
  `export` continua recusando lote com repetições. 308 testes. Commit local na branch
  `feat/compare-repeats`.

- Fase 4, etapa 4C: `v1` e `v2` 5 vezes no Qwen3-1.7B, lote `qwen-5x` (32 e 56 aprovados em 100; 1
  corrigido, 0 regredidos, 19 instáveis). O resultado mudou depois que o servidor do modelo reiniciou no
  meio do lote. Só README e docs, 308 testes. Commit local na branch `feat/qwen-repeats`.

- Fase 4, etapa 4D: comando `traceverdict reduce <cenário> <versão> [--batch]` (`src/traceverdict/reduce.py`),
  que tira chamadas do rastro até sobrar só o necessário para quebrar as mesmas invariantes.
  `tests/test_reduce.py`. 347 testes no total. Commit local na branch `feat/reduce-calls`.

- Fase 4, etapa 4E: comando `traceverdict benchmark` com 40 regressões e 40 controles (`benchmark/`),
  clientes com defeito em `agents/defects.py` e 20 cenários novos. Commit local na branch
  `feat/benchmark`.

- Fase 4, etapa 4F: comando `traceverdict package <cenário> <versão> <arquivo.zip> [--batch]`
  (`src/traceverdict/package.py`), e `replay` aceita o `.zip`. `tests/test_reproduction.py`. 495 testes
  no total. Commit local na branch `feat/repro-package`.

- Fase 4, etapa 4G: versão 1.0.0. Num clone limpo com `uv sync --locked`, passaram ruff, os 495 testes
  (com PostgreSQL), `replay`, `benchmark`, `compare`, `reduce` e `package`. README corrigido nas saídas
  de `compare` e `replay`. Commits locais na branch `chore/release-1.0.0`.

- Adaptador MCP, etapa 4H: comando `traceverdict mcp <cenário>` (`src/traceverdict/mcp_server.py`), para um
  agente externo usar a agenda e ser julgado ao desconectar. `tests/test_mcp.py`. 500 testes no total.
  Conferido com o MCP Inspector no modo `--cli`. Commit local na branch `feat/mcp-adapter`.

- Etapa 4I: versão 1.1.0 com o adaptador MCP. Commit local na branch `chore/release-1.1.0`.

- Auditoria, item A2: dois testes novos em `tests/test_contract.py` protegem `others_unchanged` (evento a mais
  e evento de Beto com outro horário). O código não mudou. 502 testes no total. Commit local na branch
  `test/others-unchanged`.

- Auditoria, item A1: `compare --batch` recusa lote com execuções pendentes (código 2) e conta as tentativas
  sem veredito. Três testes novos em `tests/test_manifest.py`. 505 testes no total. Commit local na branch
  `fix/compare-incomplete-batch`, criada a partir de `test/others-unchanged`.

- Auditoria, item M1: resposta do modelo sem uma das contagens de tokens vira erro de infraestrutura, e não
  custo zero. Um teste novo com quatro casos em `tests/test_model_agent.py`. 509 testes no total. Commit local
  na branch `fix/missing-token-count`, criada a partir de `fix/compare-incomplete-batch`.

- Auditoria, item M2: `batch` recusa acrescentar execuções de um cenário editado depois que o lote começou
  (código 2, nada é gravado). Retomar continua usando a cópia guardada. Um teste novo com dois casos em
  `tests/test_manifest.py`. 511 testes no total. Commit local na branch `fix/edited-scenario-in-batch`,
  criada a partir de `fix/missing-token-count`.

- Auditoria, item M3: `batch` e `live` param com código 2 se a versão já é de outro modelo, como `org/qwen` e
  `org:qwen`. Três testes novos, com cinco casos, em `tests/test_manifest.py` e `tests/test_live.py`. 516
  testes no total. Commit local na branch `fix/version-name-collision`, criada a partir de
  `fix/edited-scenario-in-batch`.

- Auditoria, item M4: `reduce` só aceita um rastro menor se a reunião continuar presente no horário novo, ou
  continuar ausente dele, além das mesmas invariantes. Sem chamadas, o texto é "same result as doing
  nothing". Três casos novos em `tests/test_reduce.py`. 519 testes no total. Commit local na branch
  `fix/reduce-keeps-reason`, criada a partir de `fix/version-name-collision`.

- Auditoria, item M5: oito testes novos, com nove casos, em `tests/test_manifest.py`, `tests/test_compare.py`,
  `tests/test_benchmark.py` e `tests/test_agents.py`. Pegam 13 alterações propositais que antes passavam
  em todos os testes. O código não mudou. 528 testes no total. Commit local na branch `test/central-rules`,
  criada a partir de `fix/reduce-keeps-reason`.
  - Ficaram sem teste as "outras 10" da auditoria, de efeito menor, menos o nome do modelo enviado.

- Auditoria, item M6: um `.zip` pequeno não trava nem derruba mais o `replay`. Cada rastro do pacote tem no
  máximo 100 reservas iniciais, 1.000 chamadas e 1 MB, e o `package` respeita as mesmas quantidades. `Scenario`
  recusa ids repetidos ou fora de 64 bits. Nove casos novos em `tests/test_scenarios.py` e
  `tests/test_reproduction.py`. 537 testes no total. Commit local na branch `fix/package-limits`, criada a
  partir de `test/central-rules`.

- Auditoria, item B7: textos do rastro não controlam mais o terminal no `reduce` nem no erro de leitura de um
  `.zip` (achado do M6). A limpeza fica em `printable` (`src/traceverdict/report.py`), que o `replay` também usa.
  Três casos novos em `tests/test_reduce.py` e `tests/test_reproduction.py`. 540 testes no total. Commit local
  na branch `fix/printable-text`, criada a partir de `fix/package-limits`.

- Auditoria, os outros itens baixos, um commit local por branch, cada uma criada a partir da anterior. 562
  testes no total, com PostgreSQL. Os testes novos falham no código antigo.
  - `fix/invalid-input` (B6 e B4): arquivo inválido sai com código 2 e o nome do arquivo, sem traceback. URL
    malformada do modelo é erro de infraestrutura, e a do banco não aparece na mensagem.
  - `fix/contradictory-scenario` (B5): cenário com horário novo igual ao antigo é recusado.
  - `fix/reused-key` (B2): chave repetida com outros dados dá `KeyReused`. Gravar, repetir e anonimizar a
    chave agora têm teste.
  - `fix/unknown-api-field` (B3): `POST /runs` recusa campo desconhecido com 422.
  - `fix/benchmark-roles` (B8): regressão sem `expected`, ou controle com ele, sai com código 2.
  - `fix/concurrent-setup` (B1): uma trava do PostgreSQL protege criar a tabela, migrar e planejar.
  - `docs/readme-facts` (B9): três frases do README corrigidas.

- Versão 1.1.1 com as correções da auditoria, e o relatório dela em `docs/audit.md`. Commit local na branch
  `chore/release-1.1.1`, criada a partir de `docs/readme-facts`.

- Segunda auditoria, sobre a 1.1.1: nada crítico, alto ou médio, e 8 itens baixos. Relatório em
  `docs/audit-v1.1.1.md`. Um commit local por branch, cada uma criada a partir da anterior, começando em
  `chore/release-1.1.1`. 578 testes no total, com PostgreSQL.
  - `fix/null-byte-in-error` (N1): um byte nulo na resposta do servidor do modelo não para mais o lote.
  - `fix/printable-server-error` (N3): a mensagem do servidor não controla mais o terminal no `live`.
  - `fix/refused-scenario-in-batch` (N2): lote antigo com cenário hoje recusado sai com código 2 e explica.
  - `fix/benchmark-empty-or-unknown` (N4): arquivo sem pares ou cliente desconhecido sai com código 2.
  - `fix/uneven-attempts` (N5): `compare --batch` lista os cenários com números diferentes de tentativas.
  - `fix/database-permission` (N6): usuário do banco sem permissão recebe a mensagem, com código 2.
  - `docs/reduce-time-limit` (N7): o tempo do `reduce` em execuções longas virou limite documentado.
  - `test/minor-rules` (N8): testes para 8 das 9 regras, e limite de 15 minutos no CI.
  - `docs/second-audit-done`: fecha a segunda auditoria. Contém todas as anteriores.

- Depois da v1.1.1, um commit local por branch:
  - `test/verifier-read-only`: teste de que o verificador não consegue gravar no banco. Fecha o N8, com as 9
    regras testadas. 579 testes no total.
  - `docs/prompt-cache-cause`, criada a partir da anterior: a causa do `cancel 123` do `v1` é o cache de pedidos
    do servidor do modelo, reproduzida de propósito. README e `docs/decisions.md` atualizados.

## Em andamento
- Fases 1 a 4, o adaptador MCP e as correções das duas auditorias na `main`, com as tags `v0.1.0`,
  `v0.2.0`, `v0.3.0`, `v1.0.0`, `v1.1.0`, `v1.1.1` e `v1.1.2` publicadas. O release v1.1.1 saiu em 2026-12-18,
  com o CI verde na `main`.
- v1.1.2 na `main` (PRs #10, #11 e #12), com a tag e o release do GitHub publicados (o release está como Latest).
- `docs/prompt-cache-cause` está no GitHub desde 2026-12-18 e contém também `test/verifier-read-only`. Falta o
  Lucas abrir o PR e fazer o merge na `main`.
- Vídeo de 12 min no YouTube (https://youtu.be/fjS0ZBY9MoI), com legenda em inglês, ainda como não listado. O
  link e a miniatura estão no README, na branch `docs/video`. Falta o push e o PR. O vídeo mostra
  `examples/mcp_agent.py` (8:33), então o PR de `docs/agent-example` deve entrar na `main` antes de o vídeo
  ficar público.

## Próximo passo
- Preparação para entrevista, uma parte por vez. O contrato já foi explicado; faltam as respostas do Lucas, uma
  pergunta por vez. Depois, o verificador.
  1. Por que o contrato olha a agenda, e não a mensagem de sucesso do agente?
  2. Duas reservas às 11h quebram quais regras? E uma às 11h com outra às 14h?
  3. Se `no_duplicates` já existe, por que `one_at_new_time` também é necessária?
- Nenhuma etapa de código planejada. Os limites conhecidos estão no README e nos dois relatórios de auditoria.
- O `mcp` foi testado pelo Lucas na tela do Inspector em 2026-12-18:
  repetir o `create` deu `FAIL (one_at_new_time, no_duplicates)` e criar uma vez e cancelar a antiga
  deu `PASS`.

## Teste como usuário novo (2026-12-19)
- Feito: clone limpo, `replay` e um agente próprio ligado por MCP (um `PASS` e um `FAIL`).
- Achados: falta um agente de exemplo e o passo de clonar no README; falta dizer quando Docker ou
  Ollama são necessários; a linha `verdict:` do `mcp` não apareceu no terminal (causa não apurada).
- Feito depois: `examples/mcp_agent.py`, requisitos e seção no README e teste com modelo falso, na branch
  `docs/agent-example`.
- Próximo passo: o Lucas rodar o exemplo com o modelo real, fazer o push e abrir o PR.
