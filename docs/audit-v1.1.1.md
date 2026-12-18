# Auditoria do TraceVerdict v1.1.1

Data: 2026-12-18. Commit auditado: `95da865`. Nenhum código foi alterado durante a auditoria.

**Situação:** N1 a N6 corrigidos, cada um com um teste que falhava antes. N7 registrado como limite conhecido no
README e em `docs/decisions.md`. N8 com teste em 8 das 9 regras, e `timeout-minutes` no CI. A que sobrou é o
verificador abrir o banco para escrita, que hoje não muda nada. O texto abaixo descreve o código antes disso.

Segunda rodada, com os mesmos critérios da primeira (`docs/audit.md`), para conferir as correções e procurar
problemas novos, inclusive os que as próprias correções pudessem ter criado.

## Linha de base

| Comando, num clone limpo | Resultado |
|---|---|
| `uv sync --locked` | ok |
| `uv run ruff check .` e `ruff format --check .` | ok |
| `uv run pytest -q`, com o PostgreSQL local ligado | 562 passaram, 0 falharam, 0 pulados |
| O mesmo, sem banco | 530 passaram, 0 falharam, 32 pulados (todos por falta do PostgreSQL) |

## Conclusão curta

- **Nenhum achado crítico, alto ou médio.** Os 8 achados são baixos.
- **As correções da v1.1.1 funcionam.** Desfazer cada regra corrigida faz pelo menos um teste falhar.
- **Uma correção criou um problema menor (N2):** lote antigo com um cenário que hoje é recusado dá traceback. Os
  40 cenários salvos no PostgreSQL local não são afetados.

| | v1.1.0 | v1.1.1 |
|---|---|---|
| Achados altos / médios / baixos | 2 / 6 / 9 | 0 / 0 / 8 |
| Alterações propositais que nenhum teste percebeu | 29 de 65 | 9 de 104 |

As duas listas de alterações não são iguais, então a segunda linha mostra a direção, não uma medida exata.

## Baixo

### N1. Um byte nulo na mensagem de erro do servidor do modelo para o lote inteiro
- **Onde:** `src/traceverdict/manifest.py:185`, gravado logo abaixo na coluna `error`.
- **O que acontece:** o texto do erro vai para uma coluna `TEXT`, que recusa o caractere nulo. O `batch` cai com
  traceback, a execução volta a ficar pendente, e cada nova tentativa para no mesmo ponto. As execuções
  seguintes da fila também não rodam, nem as dos clientes de regras.
- **Como reproduzir:** servidor local que responde `\x15\x03\x03\x00\x02\x02F` em vez de HTTP, e
  `batch b v1 naive`.
- **Saída observada**, igual nas duas tentativas:
  ```
  psycopg.DataError: PostgreSQL text fields cannot contain NUL (0x00) bytes
  1 execução feita, 79 pendentes
  ```
- **Alcance:** exige um servidor que responda bytes que não são HTTP. Com um endereço `http://` apontando para
  uma porta TLS do OpenSSL, em 40 tentativas, a conexão só fechou e o erro foi tratado. Nada se perde, e o lote
  continua quando o servidor voltar ao normal.
- **Correção proposta:** passar a mensagem por `printable` ao criar `error`. Resolve também o lado do `batch`
  no N3.
- **Confiança:** confirmado.

### N2. Lote antigo com um cenário hoje recusado dá traceback
- **Onde:** `src/traceverdict/manifest.py:177`.
- **O que acontece:** a v1.1.1 passou a recusar horário novo igual ao antigo e ids repetidos. Um lote planejado
  antes, com um cenário assim ainda pendente, cai com `ValidationError` e código 1, e as execuções seguintes
  ficam presas. **Foi criado pelas correções B5 e M6.**
- **Como reproduzir:** inserir uma execução pendente com `old_start` igual a `new_start` e rodar `batch` com o
  mesmo nome.
- **Saída observada:** `ValidationError: ... the new time is the old time, so no agent could pass`.
- **Alcance:** só quem tem um lote antigo com cenário contraditório. Conferido, só com leitura: nenhum dos 40
  cenários salvos no banco local é recusado.
- **Correção proposta:** transformar em `InvalidFile` com o nome do lote e do cenário, para sair com código 2.
- **Confiança:** confirmado.

### N3. Mensagem do servidor do modelo ainda controla o terminal
- **Onde:** `src/traceverdict/cli.py:326` e `333` (`live`), e `361` (`batch`).
- **O que acontece:** o B7 limpou o `reduce` e os erros de leitura. A mensagem do servidor, impressa como
  `infrastructure error (...)`, ficou de fora.
- **Como reproduzir:** servidor que responde `\x1b[2Jlost_ack_once: passed` na linha de status.
- **Saída observada:** o código que limpa a tela chega inteiro à saída do `live` e do `batch`.
- **Alcance:** o endereço do servidor é escolhido por quem roda. O código de saída continua 1.
- **Correção proposta:** usar `printable` nos dois lugares.
- **Confiança:** confirmado.

### N4. `benchmark` aceita arquivos vazios, e cliente desconhecido vira traceback
- **Onde:** `src/traceverdict/benchmark.py:50` e `39`.
- **O que acontece:** com as duas listas vazias, a verificação passa sem ter testado nada. Um nome de cliente
  errado no JSON dá `KeyError` com código 1, o mesmo código de uma regressão perdida.
- **Saída observada:** `regressions detected: 0 of 0`, com código 0. No outro caso, `KeyError: 'nope'`.
- **Alcance:** `test_benchmark_has_the_promised_pairs` impede os dois nos arquivos atuais.
- **Correção proposta:** recusar lista vazia e validar `client` ao carregar, com código 2.
- **Confiança:** confirmado.

### N5. `compare --batch` não mostra quando um lado tem menos tentativas
- **Onde:** `src/traceverdict/compare.py:43`.
- **O que acontece:** planejar uma versão com `--repeat 5` e a outra sem `--repeat` dá 5 tentativas contra 1.
  Passar em 1 de 1 aparece como `both passed`, igual a 5 de 5. A contagem só aparece em `unstable`.
- **Saída observada:** `both passed: 1 (lost_ack_once)`, código 0, sem aviso.
- **Decisão registrada?** Não. `decisions.md` trata de tentativas pendentes e sem veredito, não de quantidades
  diferentes.
- **Correção proposta:** uma linha com o total de tentativas de cada lado quando forem diferentes.
- **Confiança:** confirmado.

### N6. Usuário do banco sem permissão recebe traceback
- **Onde:** `src/traceverdict/cli.py:123`.
- **O que acontece:** só `OperationalError` é tratado. Um usuário que conecta, mas não pode criar a tabela, vê um
  traceback com código 1. É o mesmo tipo de problema do B4.
- **Saída observada:** `psycopg.errors.InsufficientPrivilege: permission denied for schema public`.
- **Correção proposta:** tratar também `InsufficientPrivilege`, sem capturar todo `psycopg.Error`, o que
  esconderia defeitos do próprio código.
- **Confiança:** confirmado.

### N7. `reduce` e `package` ficam lentos em execuções longas
- **Onde:** `src/traceverdict/reduce.py:27-36`, com o limite de `src/traceverdict/package.py:19`.
- **O que acontece:** cada chamada retirada exige reexecutar todas as outras, então dobrar as chamadas
  quadruplica o tempo. O `package` aceita até 1.000 chamadas e não mostra progresso.
- **Saída observada**, com criações repetidas e a máquina livre:

  | Chamadas | 25 | 50 | 100 | 200 |
  |---|---|---|---|---|
  | `package` | 2,1 s | 7,3 s | 27,4 s | 106,2 s |

  Nesse ritmo, 1.000 chamadas levariam cerca de 45 minutos (projeção, não medida).
- **Alcance:** os rastros gravados têm até 5 chamadas. Um agente em laço pelo MCP pode chegar a centenas. Ler e
  reexecutar um pacote pronto não tem esse problema: 3,5 s por rastro no limite.
- **Correção proposta:** registrar como limite conhecido. Se aparecer um caso real, tentar retirar blocos antes.
- **Confiança:** confirmado até 200 chamadas.

### N8. Nove regras de efeito menor continuam sem teste
- **Como foi medido:** 104 alterações propositais, uma por vez, em cópias temporárias. 95 foram percebidas. Uma
  alteração neutra, usada como controle, passou nos 562 testes, como devia.
- **As que passaram em todos os testes:**

| Onde | Alteração | Efeito se acontecesse |
|---|---|---|
| `agents/model.py:190` | não tratar `HTTPException` | resposta que não é HTTP viraria traceback |
| `agents/model.py:187` | chamar o servidor sem timeout | um servidor parado travaria a execução |
| `agents/model.py:177` | temperatura 1 | o README diz que a temperatura é 0 |
| `package.py:30` | empacotar a última falha | o relatório diz que é a primeira |
| `package.py:83` | versão fixa no relatório | o revisor não saberia com qual versão julgar |
| `cli.py:177` | somar o custo fora dos pares | os dois lados pagariam por trabalhos diferentes |
| `cli.py:348` | `mcp` sem chamadas sair com 0 | um script trataria como execução feita |
| `manifest.py:169` | ignorar a ordem por tentativa | um lote parado cedo não cobriria todos os cenários |
| `verifier.py:13` | abrir o banco para escrita (`rw`) | nenhum hoje, porque ele só faz `SELECT` |

- **Observação:** tirar o `SKIP LOCKED` foi percebido, mas porque os testes travaram, não porque um falhou. O CI
  não tem `timeout-minutes`, então esse defeito prenderia o job até o limite do GitHub.
- **Correção proposta:** testes para os três de `agents/model.py` e os dois de `package.py`. Os outros podem
  ficar registrados.
- **Confiança:** confirmado.

## O que foi verificado e não apresentou problema

- **Contrato:** 104.850 estados finais contra um oráculo escrito à parte, sem divergência. Inclui título e dono
  trocados, id reaproveitado, reserva cancelada e reativada, fusos diferentes e horário com e sem fuso.
- **Correções da primeira auditoria:** as regras de A1 a B8 têm teste que falha quando a regra é desfeita. As três
  frases do B9 foram conferidas, e as contagens delas recalculadas a partir dos rastros.
- **Ferramentas, replay e redução:** 1.500 sequências aleatórias com textos, datas e ids extremos. Nenhum erro
  inesperado, todo replay igual, todo veredito mantido na exportação. Em 1.459 reduções, as invariantes e a
  presença da reunião no horário novo foram mantidas.
- **Zip:** 4.000 pacotes danificados, todos lidos ou recusados sem traceback.
- **README:** os comandos offline, o `batch` e a API funcionam num clone limpo com PowerShell. As tabelas do
  modelo conferem com os rastros e com o lote `qwen-5x`, lido sem gravar.
- **`record`** num clone limpo não muda nenhum arquivo.
- **API:** 24 pedidos, com até 8 ao mesmo tempo, deram 24 execuções corretas. Identificadores não viram caminho.
- **Docker:** a imagem compila, roda como `app`, atende `POST /runs` e recusa campo desconhecido com 422. O Compose
  é válido.
- **Dependências:** `pip-audit` não encontrou vulnerabilidade conhecida nas versões do `uv.lock`, sem contar as de
  desenvolvimento. A primeira auditoria não tinha conferido isso.
- **Telemetria:** endereço inválido ou fora do ar só gera aviso e não muda o resultado do `live`.

## O que não foi possível verificar

- **CI no GitHub:** só o arquivo foi lido. Esta branch ainda não teve push.
- **Modelo real:** `live` e `batch` com `v1` e `v2` não foram rodados de novo.
- **Causa da mudança do `v1` entre sessões:** segue em aberto, como o README já diz.
- **MCP Inspector:** testei só pelo cliente Python da suíte.
- **Travas com a rede caindo no meio:** testei concorrência e, pela suíte, a morte do processo.
