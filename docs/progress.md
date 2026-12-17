# Progresso

## Feito
- Fase 1, etapa 1A: base do projeto (uv, ruff, pytest, estrutura de pastas). PR #1 mergeado.
- Fase 1, etapa 1B: contrato com os 5 invariantes (`src/traceverdict/contract.py`) e
  `tests/test_contract.py`. Commit na branch `feat/contract`.
- Fase 1, etapa 1C: simulador SQLite com confirmação perdida e chave de idempotência
  (`src/traceverdict/simulator.py`) e `tests/test_simulator.py`. 13 testes no total.
  Commit na branch `feat/simulator`.

## Em andamento
- Etapa 1C: aguardando o Lucas testar.
- Sem PR por enquanto: os commits se acumulam localmente e só o Lucas faz push. Como a `main`
  ainda não tem o contrato, cada branch nova sai da branch da etapa anterior.

## Próximo passo
- Etapa 1D: os dois clientes em `src/traceverdict/agents/`, o ingênuo (repete a criação) e o que
  reconcilia. Mostrar o plano e esperar o ok antes de codar.
- Ao criar os cenários em `cases/`: validar que o estado inicial contém a reunião original.
