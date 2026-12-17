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

## Em andamento
- Fase 2 com push na branch `feat/live-run`. Falta o Lucas mergear na `main` e publicar a tag `v0.2.0`.
- Fase 3 em commits locais, com as etapas 3A a 3F aprovadas em 2026-12-17.

## Próximo passo
- Etapa 3F: rodar `v1` e `v2` no Qwen, atualizar o README e a versão.
