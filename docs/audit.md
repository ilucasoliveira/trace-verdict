# Auditoria do TraceVerdict v1.1.0

Data: 2026-12-18. Commit auditado: `f89d80f`. Nenhum código foi alterado durante a auditoria.

**Situação:** todos os itens, do A1 ao B9, foram tratados na v1.1.1. O texto abaixo descreve a v1.1.0, com os
números de linha daquele commit. Do M5, quase todas as "outras 10" alterações, de efeito menor, continuam sem
teste. O que foi feito em cada item está em `docs/progress.md`.

## Linha de base

| Comando | Resultado |
|---|---|
| `uv sync` | ok |
| `uv run ruff check .` e `ruff format --check .` | ok |
| `uv run pytest -q`, com o PostgreSQL local ligado | 500 passaram, 0 falharam, 0 pulados |
| O mesmo, num clone limpo e sem banco | 482 passaram, 0 falharam, 18 pulados (todos por falta do PostgreSQL) |

## Conclusão curta

- **Nenhum achado crítico.** O veredito de uma execução está certo: o contrato concordou com um oráculo
  escrito à parte em 43.750 estados finais.
- O maior risco está em volta dele: a comparação de um lote incompleto e a falta de testes que protejam
  `others_unchanged`.

## Alto

### A1. `compare --batch` aprova um lote incompleto sem avisar
- **Onde:** `src/traceverdict/cli.py:204-212`, `src/traceverdict/manifest.py:153-170`.
- **O que acontece:** `results` ignora as linhas `pending`, e `_version` descarta as tentativas sem veredito.
  O `compare` não fica sabendo de nenhuma das duas. Um cenário pendente nos dois lados nem aparece como
  `unpaired`.
- **Como reproduzir:** planejar dois cenários para `reconciling` e `naive`, rodar só as duas primeiras
  execuções e comparar. Depois terminar o lote e comparar de novo.
- **Saída observada:**
  ```
  faltando 2 execuções:  regressed: 0   both passed: 1 (a_ok)   unpaired: 0   código 0
  lote terminado:        regressed: 1 (b_regression)                          código 1
  ```
  Variante: candidata com 1 tentativa julgada e 4 com erro de infraestrutura, contra 5 de 5 na base, dá
  `both passed` e código 0.
- **Decisão registrada?** Em parte. `decisions.md` prevê `unpaired` para cenário julgado só de um lado. Não
  prevê pendências nem tentativas que faltam.
- **Por que não é crítico:** cada rastro está certo, e o `batch` saiu com código 1.
- **Correção proposta:** recusar a comparação (código 2) se uma das versões tiver execução pendente, e
  mostrar quantas tentativas ficaram sem veredito.
- **Confiança:** confirmado.

### A2. Os testes não protegem `others_unchanged`
- **Onde:** `src/traceverdict/contract.py:60`. O único teste direto é
  `test_cancelling_another_event_breaks_others_unchanged`, em `tests/test_contract.py`.
- **O que acontece:** o código atual está certo, mas três versões quebradas dele passam nos 500 testes:
  1. aceitar eventos a mais, como uma cópia com o título errado;
  2. comparar só os ids, sem ver horário, dono ou título;
  3. comparar só a quantidade.
- **Como reproduzir:** trocar a comparação por `all(b in others_after for b in others_before)` numa cópia e
  rodar `pytest`.
- **Saída observada:** `500 passed` nas três.
- **Por que importa:** uma mudança futura poderia aprovar um agente que cria eventos indevidos ou altera os
  de outra pessoa, com o CI verde.
- **Correção proposta:** dois testes em `test_contract.py`: um evento extra com outro título, e o evento de
  Beto com o horário trocado.
- **Confiança:** confirmado.

## Médio

### M1. Contagem de tokens ausente vira custo zero
- **Onde:** `src/traceverdict/agents/model.py:76-83`.
- **O que acontece:** `usage` é obrigatório, mas os campos dentro dele têm valor padrão 0. `"usage": {}` e
  `{"total_tokens": 900}` são aceitos como 0 tokens.
- **Como reproduzir:** servidor local que responde com `"usage": {}`.
- **Saída observada:** `usage: 0 tokens per passed run, failures included`.
- **Decisão registrada?** Contraria uma: "custo desconhecido não pode aparecer como zero". O teste só cobre o
  campo `usage` ausente por inteiro.
- **Correção proposta:** exigir os dois campos na resposta do servidor e manter o zero só no acumulador.
- **Confiança:** confirmado.

### M2. Aumentar `--repeat` depois de editar um cenário mistura dois testes
- **Onde:** `src/traceverdict/manifest.py:87-102`.
- **O que acontece:** as tentativas antigas guardam o cenário antigo, e as novas recebem o editado. O resumo do
  `batch` soma tudo como o mesmo cenário.
- **Como reproduzir:** `batch e naive --repeat 1`, trocar `lost_create_acks` de 1 para 0 em
  `lost_ack_once`, `batch e naive --repeat 2`.
- **Saída observada:** `flaky lost_ack_once: 1 of 2`, para um cliente determinístico.
- **Decisão registrada?** Contraria uma: "Editar `cases/` no meio não mistura dois testes no mesmo lote". O
  `compare` percebe e para com erro. O resumo do `batch` não.
- **Correção proposta:** em `plan`, recusar se o lote já tem esse cenário com outro conteúdo.
- **Confiança:** confirmado.

### M3. Dois modelos diferentes podem virar a mesma versão
- **Onde:** `src/traceverdict/replay.py:96-100`.
- **O que acontece:** símbolos viram `-`, então `org/qwen` e `org:qwen` são ambos `org-qwen-v1`. O mesmo vale
  para `qwen3:1.7b` e `qwen3-1.7b`. No lote, o segundo modelo nunca roda, e o relatório mostra o resultado do
  primeiro. No `live`, um sobrescreve os rastros do outro.
- **Como reproduzir:** `plan` do mesmo lote com `TRACEVERDICT_MODEL=org/qwen` e depois `org:qwen`.
- **Saída observada:** uma linha só: `{'version': 'org-qwen-v1', 'model': 'org/qwen'}`.
- **Correção proposta:** em `plan` e no `live`, parar com erro se a versão já existe com outro `model`.
- **Confiança:** confirmado.

### M4. `reduce` pode trocar o motivo da falha e descrever errado o que o agente fez
- **Onde:** `src/traceverdict/reduce.py:30-33`, `src/traceverdict/report.py:81-82`.
- **O que acontece:** a redução exige as mesmas invariantes quebradas, mas a mesma invariante cobre motivos
  opostos. `one_at_new_time` quebra com zero reservas e também com duas.
- **Como reproduzir:** 2.439 sequências aleatórias que falham, reduzidas e comparadas com o estado original.
- **Saída observada:**
  - em 62, o agente criou uma reserva, mas a redução chega a zero chamadas. Exemplo: criar às 11h e cancelar
    a reserva nova. O texto afirma `(no calls: the agent never did the task)`, o que é falso;
  - em 7, o motivo mudou: 6 passaram de "duas reservas às 11h" para "nenhuma às 11h", e 1 fez o contrário.
- **Alcance:** nas 15 falhas gravadas do modelo, as 3 que chegam a zero não criaram nem cancelaram nada, então
  o texto está certo nelas.
- **Decisão registrada?** Exigir só as mesmas invariantes é uma decisão. O efeito de trocar o motivo não está
  entre os limites. Importa porque o pacote anexado ao PR traz essa redução como explicação.
- **Correção proposta:** comparar também quantas reservas da reunião ficam no horário novo, e trocar o texto
  por algo verdadeiro, como "same result as doing nothing".
- **Confiança:** confirmado.

### M5. Outras regras centrais não têm teste que perceba a quebra
- **Como foi medido:** 65 alterações propositais, uma por vez, em cópias temporárias. 36 foram detectadas e 29
  passaram em todos os testes, contando as três do A2 e as três do B2. O código atual está certo em todas.
- **As que mais importam:**

| Onde | Alteração que passa nos testes | Efeito se acontecesse |
|---|---|---|
| `manifest.py:137` | gravar o resultado em todas as tentativas do cenário | `--repeat 5` rodaria uma vez e mostraria 5 resultados iguais |
| `manifest.py:131` | usar sempre o pedido `v1` | o `v2` seria medido com o texto do `v1` |
| `manifest.py:131` | usar o modelo do ambiente, não o da linha | um lote retomado poderia trocar de modelo |
| `manifest.py:79,116,162,174` | ignorar o nome do lote (4 alterações) | resultados de lotes diferentes misturados |
| `cli.py:343` | ignorar pendências no código de saída | um lote incompleto sairia com 0 |
| `compare.py:38` | não conferir todas as tentativas | cenários editados comparados entre si |
| `compare.py:46` | tratar "às vezes" para "sempre" como correção | contraria a regra registrada |
| `benchmark.py:54,58` | aceitar qualquer falha, ou ignorar instabilidade | o "40 of 40" perderia o sentido |
| `agents/rules.py:43` | reconciliar sem conferir o horário | o controle aceitaria uma reserva errada |

- **As outras 10:** ordem da fila por tentativa, número de rodadas do benchmark, saída do `mcp` sem chamadas,
  custo fora dos pares, primeira falha no pacote, versão no relatório, timeout, nome do modelo enviado,
  `HTTPException` e leitura `rw` no verificador.
- **Correção proposta:** testes com dois lotes no mesmo banco, com `v2` num lote, e com tentativas de
  resultados diferentes. Depois, os do benchmark e do `compare`.
- **Confiança:** confirmado.

### M6. Um pacote `.zip` pequeno pode travar o `replay` por horas ou derrubá-lo
- **Onde:** `src/traceverdict/package.py:38-55`, `src/traceverdict/replay.py:130-155`.
- **O que acontece:** o limite é de 10 MB por arquivo, mas o trabalho cresce com reservas vezes chamadas `list`.
  Além disso, ids repetidos ou grandes demais no cenário não são recusados ao carregar.
- **Saída observada:**
  - um zip de 406 kB, com 75.000 reservas e 290.000 chamadas, é aceito em 0,9 s;
  - o replay levou 0,5 s, 2,0 s e 8,0 s em três tamanhos menores. A projeção para o zip acima é de cerca de
    15 horas (projeção, não medida até o fim);
  - id repetido: traceback de `IntegrityError`. Id `2**70`: traceback de `OverflowError`. Os dois saem com 1.
- **Alcance:** exige que alguém abra um zip hostil. Nada é gravado fora da pasta temporária.
- **Correção proposta:** limitar o número de reservas e de chamadas ao ler o pacote, e recusar ids repetidos ou
  fora de 64 bits em `Scenario`.
- **Confiança:** confirmado.

## Baixo

### B1. Dois processos no mesmo instante podem falhar ao preparar o banco
- **Onde:** `src/traceverdict/manifest.py:51-59` e `76-102`.
- **O que acontece:** criar a tabela, migrar e planejar não toleram concorrência entre processos. Nada se
  perde, e repetir o comando funciona. Os workers de um mesmo `batch` não são afetados, porque a tabela já
  existe quando eles começam.
- **Saída observada**, em 10 rodadas cada:
  - 4 primeiras conexões juntas: 30 de 40 com `UniqueViolation`;
  - 4 migrações juntas: 28 de 40 com `DuplicateColumn`;
  - 2 planos do mesmo lote em ordem oposta: `DeadlockDetected` nas 10 rodadas.

  Os dois primeiros aparecem como traceback, porque a CLI só trata `OperationalError`.
- **Correção proposta:** `pg_advisory_xact_lock` no começo das duas transações.
- **Confiança:** confirmado.

### B2. Chave de idempotência repetida com outros dados devolve a reserva errada
- **Onde:** `src/traceverdict/simulator.py:53-69`.
- **O que acontece:** `create("Beto", "Budget", 15h, key="k")` depois de `create("Ana", "Planning", 11h, key="k")`
  devolve a reserva da Ana, sem erro. Se ela foi cancelada, a chave devolve a reserva cancelada e nada fica
  ativo.
- **Alcance:** nenhum agente usa a chave hoje, e nenhum veredito muda. Pelo mesmo motivo, gravar, repetir e
  anonimizar a chave não têm teste: os três mutantes que a ignoram passam nos 500 testes.
- **Decisão registrada?** "Chave repetida devolve a reserva já gravada" está registrada. O caso de dados
  diferentes não.
- **Correção proposta:** erro quando a chave existe com dono, título ou horário diferentes, e um teste de
  gravação e replay com chave.
- **Confiança:** confirmado.

### B3. `POST /runs` ignora campos desconhecidos
- **Onde:** `src/traceverdict/api.py:21-23`.
- **O que acontece:** quem envia `"prompt": "v2"` recebe 201 e uma execução do `v1`, sem aviso. O resto do
  projeto recusa campo desconhecido.
- **Saída observada:** `201`, com `prompt` igual a `v1` no rastro.
- **Correção proposta:** `extra="forbid"` em `RunRequest`.
- **Confiança:** confirmado.

### B4. Configuração inválida vira traceback
- **Onde:** `src/traceverdict/cli.py:104-107`, `src/traceverdict/agents/model.py:184-188`.
- **O que acontece:** `TRACEVERDICT_MODEL_URL=foo` gera `ValueError`, e um `TRACEVERDICT_DATABASE_URL`
  malformado gera `ProgrammingError`. Nenhum é tratado. No segundo, uma senha com `%` mal escrito aparece na
  mensagem: `invalid percent-encoded token: "p%zzSECRET"`.
- **Correção proposta:** tratar os dois e não repetir o texto da URL do banco.
- **Confiança:** confirmado.

### B5. Cenário com horário antigo igual ao novo reprova qualquer agente
- **Onde:** `src/traceverdict/scenario.py:28-38`.
- **O que acontece:** `none_at_old_time` e `one_at_new_time` se contradizem, e o cenário é aceito ao carregar.
  Nenhum dos 40 cenários atuais tem esse problema.
- **Saída observada:** `[none_at_old_time]` para a agenda correta.
- **Correção proposta:** recusar no mesmo validador que já confere a reunião original.
- **Confiança:** confirmado.

### B6. Arquivo inválido vira traceback com código 1
- **Onde:** `src/traceverdict/cli.py:201` (`replay`), `248`, `268`, `288`, e `src/traceverdict/benchmark.py:47`.
- **O que acontece:** um rastro ou cenário com JSON inválido derruba `replay`, `live`, `record` e `mcp` com
  traceback. Para o README, o código 1 do `replay` significa "o resultado diverge da gravação", então um
  script confunde arquivo quebrado com divergência. O `compare` trata o mesmo caso com código 2.
- **Saída observada:** `ValidationError` nos quatro, e `FileNotFoundError` no `benchmark` fora da raiz.
- **Correção proposta:** tratar `ValidationError` e `OSError` num ponto só da `main`, com código 2.
- **Confiança:** confirmado.

### B7. `reduce` imprime texto do rastro sem limpar caracteres de controle
- **Onde:** `src/traceverdict/report.py:79-91`.
- **O que acontece:** um título escrito pelo modelo, ou vindo do rastro de outra pessoa, pode limpar a tela e
  imprimir uma linha falsa. O `replay` já limpa a resposta do agente. Os títulos no `reduce` ficaram de fora.
- **Saída observada:** o título imprimiu `run 1 of 1: PASS, nothing to reduce` no meio de um `FAIL`.
- **Correção proposta:** aplicar a mesma limpeza em `describe_calls`.
- **Confiança:** confirmado.

### B8. `benchmark` sai com código 0 se uma regressão estiver sem `expected`
- **Onde:** `src/traceverdict/benchmark.py:57-65`.
- **O que acontece:** o papel do par é decidido por `expected`, não pelo arquivo de onde ele veio. Uma regressão
  com lista vazia que passa não conta como perdida.
- **Saída observada:** `regressions detected: 0 of 1`, com código 0.
- **Alcance:** o teste `test_benchmark_has_the_promised_pairs` impede isso nos arquivos atuais.
- **Correção proposta:** recusar `expected` vazio em `regressions.json` e preenchido em `controls.json`.
- **Confiança:** confirmado.

### B9. Três frases do README não batem
- `README.md:207`: "even in the 5 where the meeting had another id". São **6**: `cancelled_meeting_in_history`,
  `no_failure_cancelled_history`, `no_failure_other_owner_at_both_times`, `other_owner_at_old_time`,
  `other_title_at_old_time` e `weekly_meeting`. O 5 é o número de cenários que o `v2` quebrou.
- `README.md:281`: "It shares no code with the clients". Os dois importam `Booking` de `contract.py`.
  `decisions.md` já admite isso em relação ao simulador.
- `README.md:277`: "the model results below". Os resultados estão acima.
- **Confiança:** confirmado.

## O que foi verificado e não apresentou problema

- **Contrato:** 43.750 estados finais contra um oráculo escrito à parte, sem divergência. Inclui título e dono
  trocados, id reaproveitado, reserva cancelada e reativada, e títulos iguais de pessoas diferentes.
- **Datas:** o mesmo instante em fusos diferentes conta como igual. Horário sem fuso não é igual a horário com
  fuso, então um agente que acrescenta `Z` a uma agenda sem fuso é reprovado. Considero correto, porque muda o
  significado do horário. Não ocorreu em nenhum rastro gravado.
- **Reservas canceladas de outras pessoas:** mudanças nelas não são conferidas. O README diz "active", e as
  ferramentas não permitem alterá-las.
- **Cada invariante** tem um caso que falha e um controle que passa. O A2 trata da qualidade desses casos.
- **Simulador:** o commit acontece antes da falha injetada, e os agentes de regras cancelam a reserva certa.
- **Replay:** os 120 rastros se reproduzem, o replay não chama o modelo e devolver o veredito gravado é detectado.
- **Zip:** 6.000 pacotes corrompidos ao acaso, todos lidos ou recusados sem traceback. Nada é extraído.
- **Modelo:** JSON inválido, resposta vazia, ferramenta inexistente, id gigante, data extrema, 500 chamadas numa
  resposta e caractere Unicode inválido. Nenhum erro do servidor virou reprovação do modelo.
- **Contas:** a posição do p95 está exata para 1 a 200.000 execuções, sem divisão por zero.
- **Manifesto:** consultas parametrizadas, trava e retomada detectadas por testes.
- **API:** identificadores não viram caminho, e 24 pedidos simultâneos deram 24 execuções corretas.
- **README:** os comandos offline funcionam num clone limpo com PowerShell. As tabelas dos modelos conferem com os
  rastros, com o lote `qwen-5x` (lido sem gravar) e com o commit `684400d`, menos o item B9.
- **`record`** num clone limpo não muda nenhum arquivo.
- **Docker:** a imagem compila, roda como `app` e atende `POST` e `GET`. O Compose é válido.

## O que não foi possível verificar

- **CI no GitHub:** o `gh` não está instalado. Só o arquivo foi lido. Ele liga o PostgreSQL de verdade, mas não
  compila a imagem Docker nem roda no Windows (a segunda parte é decisão registrada).
- **Modelo real:** `live` e `batch` com `v1` e `v2` não foram rodados de novo.
- **MCP Inspector:** testei só pelo cliente Python da suíte.
- **Causa da mudança do `v1` entre sessões:** segue em aberto, como o README já diz.
- **Travas com a rede caindo no meio:** testei concorrência e, pela suíte, a morte do processo.
- **Vulnerabilidades conhecidas das dependências:** nenhuma base foi consultada.
