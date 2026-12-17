# Progresso

## Feito
- Fase 1, etapa 1A: base do projeto (uv, ruff, pytest, estrutura de pastas). PR #1 mergeado.

## Em andamento
- Etapa 1B: contrato com os 5 invariantes, na branch `feat/contract` (criada, sem código ainda).

## Próximo passo
- `src/traceverdict/contract.py`: `Booking` (id, dono, título, início, status) e `RescheduleContract`
  (dono, título, horário antigo, horário novo). Recebe estado inicial e final como listas de
  reservas e devolve os invariantes violados. Não lê banco nem resposta do agente.
- Invariantes, só reservas ativas:
  1. Exatamente uma reserva da reunião no horário novo.
  2. Nenhuma da reunião no horário antigo.
  3. No máximo uma reserva da reunião no total.
  4. Todo outro evento igual ao inicial (inclui outros eventos do próprio dono).
  5. Toda reserva da reunião pertence ao dono.
- `tests/test_contract.py`: 1 controle correto, 1 falha por invariante e o caso da confirmação
  perdida (duas às 11h). Esperado no total: 8 testes passando.
