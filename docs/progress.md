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

## Em andamento
- Etapas 1D, 1E, 1F, 1G e 1H: aguardando o Lucas testar.
- Sem PR por enquanto: os commits se acumulam nas branches e o push só acontece quando o Lucas pede. Como a `main`
  ainda não tem o contrato, cada branch nova sai da branch da etapa anterior.

## Próximo passo
- Merge na `main` e tag v0.1.0, quando o Lucas pedir. A licença do repositório ainda não foi escolhida.
