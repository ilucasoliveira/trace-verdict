# Progresso

## Feito
- Fase 1, etapa 1A: base do projeto (uv, ruff, pytest, estrutura de pastas). PR #1 mergeado.
- Fase 1, etapa 1B: contrato com os 5 invariantes (`src/traceverdict/contract.py`) e
  `tests/test_contract.py`. 8 testes passando. Commit na branch `feat/contract`.

## Em andamento
- Etapa 1C: simulador SQLite, na branch `feat/simulator` (criada, sem código ainda).
- Sem PR por enquanto: os commits se acumulam localmente e só o Lucas faz push. Como a `main`
  ainda não tem o contrato, cada branch nova sai da branch da etapa anterior.

## Próximo passo
- `src/traceverdict/simulator.py` com `list`, `create`, `cancel` e a falha "confirmação perdida
  após commit". Mostrar o plano e esperar o ok antes de codar.
