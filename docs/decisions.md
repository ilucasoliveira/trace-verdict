# Decisões técnicas

## Python 3.12 fixado em `.python-version`
- Por quê: mesma versão em qualquer máquina e no CI.
- Alternativa descartada: usar o Python do sistema (3.14 na máquina atual).

## `docs/reference/` fora do ruff
- Por quê: é o experimento original, não faz parte do pacote.
- Alternativa descartada: reformatar o arquivo.

## Contrato identifica a reunião por título e id, não por dono
- O que: no estado final, uma reserva é "da reunião" se tem o título do contrato e o id dela
  não pertencia a outro evento ativo no estado inicial.
- Por quê: se o dono entrasse no filtro, uma reserva criada para a pessoa errada sumiria da
  checagem de dono. O id evita confundir a reunião com outro evento de mesmo título.
- Alternativa descartada: filtrar por dono e título.

## Contrato devolve todos os invariantes violados
- Por quê: uma falha pode quebrar mais de uma regra (a duplicata às 11h quebra "uma no horário
  novo" e "sem duplicata"), e a lista completa ajuda no diagnóstico.
- Alternativa descartada: devolver só `True`/`False` ou parar na primeira violação.

## Simulador grava em arquivo, não em `:memory:`
- Por quê: o verificador precisa ler o estado por uma conexão própria, sem usar o simulador.
- Alternativa descartada: `:memory:`, que só é visível para a conexão que o criou.

## A falha acontece depois do commit
- O que: nas primeiras `lost_create_acks` chamadas de `create`, o simulador grava e só então
  lança `AcknowledgementLost`.
- Por quê: é o caso ambíguo real. Quem chamou recebe um erro, mas a reserva existe.
- Alternativa descartada: falhar antes do commit, em que repetir a criação seria seguro.

## Idempotência garantida por `UNIQUE` no banco
- O que: `create` aceita uma chave opcional. Chave repetida devolve a reserva já gravada.
- Por quê: o banco decide de forma atômica, sem intervalo entre consultar e inserir.
- Alternativa descartada: consultar se a chave existe e depois inserir.
- Repetir a chave com outro dono, título ou horário dá `KeyReused`, e nada é gravado. Antes, o simulador
  devolvia a reserva de outra pessoa como se fosse a pedida.
- Limite: se a reserva foi cancelada depois, a chave devolve a reserva cancelada, e nada fica ativo.

## Cliente correto reconcilia consultando o estado
- O que: quando a confirmação se perde, ele lista a agenda e procura uma reserva nova com o
  dono, o título e o horário pedidos. Ids que já existiam antes não contam como prova.
- Por quê: funciona mesmo quando a ferramenta não aceita chave de idempotência.
- Alternativa descartada: repetir com a mesma chave. É mais segura com chamadas simultâneas,
  mas depende do suporte da ferramenta.
- Limite: se a reserva não aparece na consulta, ele devolve o erro em vez de tentar de novo.

## Reunião antiga só é cancelada depois que a nova foi confirmada
- Por quê: se a criação falhar, a pessoa ainda tem a reunião original.
- Alternativa descartada: cancelar primeiro, o que poderia deixar a pessoa sem reunião.

## Verificador lê o banco por conexão própria, só de leitura
- O que: `verify` recebe o contrato, o estado inicial e o caminho do banco. Não importa o
  simulador nem os clientes e não recebe a mensagem do agente.
- Por quê: só enxerga o que teve commit, não altera o que julga e dá erro se o banco não existe.
- Alternativa descartada: usar `Calendar.list()`. Um defeito na agenda poderia esconder a
  falha que o verificador procura.
- Limite: ainda compartilha com o simulador o modelo `Booking` e o formato da tabela.

## Verificador devolve a lista de violações
- Por quê: é o mesmo formato do contrato e basta para os testes atuais.
- Alternativa descartada: um objeto com veredito e estados antes e depois. Quem junta tudo isso é
  o rastro (`Trace`), e o verificador continua simples.

## Cenário em JSON declara o esperado de cada cliente
- O que: cada arquivo traz pedido, estado inicial, quantas confirmações se perdem e as violações
  esperadas do cliente ingênuo e do que reconcilia.
- Por quê: o mesmo caso mostra o defeito e o controle correto, e um caso novo não exige código.
- Alternativa descartada: um arquivo por cliente, que repetiria o pedido e o estado inicial.

## Cenário inválido é recusado ao carregar
- O que: campo desconhecido é erro, e a reunião original precisa existir uma única vez, ativa.
- Por quê: um `status` digitado errado viraria "active" sem aviso e mudaria o caso testado.
- Alternativa descartada: aceitar e descobrir o problema pelo resultado.

## Estado inicial do veredito vem do JSON, não do banco
- Por quê: se a carga gravar algo diferente do declarado, a diferença aparece como violação.
- Alternativa descartada: reler o banco depois da carga, o que esconderia esse erro.

## Estado é julgado mesmo quando o cliente desiste
- O que: a execução captura só `AcknowledgementLost`. Qualquer outro erro interrompe a execução.
- Por quê: desistir no meio também deixa estado gravado, e é esse estado que importa.
- Alternativa descartada: capturar qualquer erro, o que esconderia defeitos do próprio código.

## Cada cenário novo muda uma condição do caso de referência
- O que: os 15 cenários da etapa 1G variam dono, título, data, histórico, fuso, texto com acento
  ou quantidade de confirmações perdidas. Três deles não têm falha e o ingênuo também passa.
- Por quê: quando um cenário falha, a condição que mudou aponta a causa. Os casos sem falha
  mostram que o verificador não acusa à toa.
- Alternativa descartada: gerar combinações automaticamente, com casos repetidos e difíceis de
  explicar.
- Limite: nenhum cenário viola `others_unchanged` nem `correct_owner`, porque os dois clientes não
  cometem esses erros. Esses invariantes são cobertos só por `tests/test_contract.py`.

## Replay repete as chamadas gravadas, não o agente
- O que: o rastro guarda as chamadas às ferramentas em ordem. O replay repete todas em um banco novo,
  com as mesmas falhas, e pede um veredito novo ao verificador.
- Por quê: um modelo real pode responder diferente a cada vez e precisa de rede. As chamadas gravadas
  sempre reproduzem o mesmo caso.
- Alternativa descartada: rodar o agente de novo, o que testaria o agente e não o caso gravado.
- Limite: o replay não mostra se uma versão nova do agente corrigiu o defeito. Para isso, é preciso
  gravar de novo.

## Veredito gravado é comparado, nunca reaproveitado
- O que: o replay monta um rastro novo e compara todos os campos com o gravado. Qualquer diferença é
  divergência, com código de saída 1. Reproduzir um defeito é sucesso, com código 0.
- Por quê: um rastro adulterado ou desatualizado não pode se aprovar sozinho.
- Alternativa descartada: sair com 1 sempre que houver violação. Os rastros do cliente ingênuo têm
  violações de propósito.
- Limite: a resposta do agente é copiada do rastro, porque o agente não roda. Mudar só esse texto
  não aparece como divergência.

## Rastro guarda o cenário inteiro e só aceita ferramentas conhecidas
- O que: o rastro não lê `cases/`. Ferramenta ou campo desconhecido é erro ao carregar.
- Por quê: o arquivo se reproduz sozinho, e o conteúdo dele é dado, não instrução.
- Alternativa descartada: guardar só o nome do cenário. Editar o cenário mudaria o rastro antigo.
- Limite: mudar um cenário ou cliente exige rodar `traceverdict record`. Um teste avisa se faltar.

## Hypothesis adiado
- Por quê: ainda não há teste que o use.
- Alternativa descartada: instalar já na base.

## CI em um único job no Ubuntu
- O que: a cada push e pull request, instala pelo `uv.lock` e roda ruff (lint e formatação) e pytest.
- Por quê: o desenvolvimento é no Windows, então o Linux é a segunda plataforma conferida.
- Alternativa descartada: matriz com Windows e várias versões do Python. O projeto fixa o 3.12.

## Fim de linha LF em todas as plataformas
- O que: `.gitattributes` com `* text=auto eol=lf`.
- Por quê: com `core.autocrlf=true`, o `record` fazia o git mostrar 40 rastros modificados sem
  mudança de conteúdo.
- Alternativa descartada: pedir para cada pessoa mudar a configuração do próprio git.

## `POST /runs` responde só quando a execução termina
- O que: a chamada roda o cenário, grava o resultado e devolve o id com o rastro completo.
- Por quê: não existe estado "em andamento" para explicar, gravar ou recuperar.
- Alternativa descartada: responder na hora e rodar em segundo plano. Fila e retomada são da Fase 3.
- Limite: com um modelo lento, quem chama espera a execução inteira.

## Execução da API vira um arquivo JSON em `runs/`
- O que: o arquivo tem o mesmo formato dos rastros. O nome é um UUID gerado pelo servidor.
- Por quê: sobrevive a reinício e o replay lê o mesmo arquivo, sem um segundo formato.
- Alternativa descartada: guardar em memória (perde no reinício) ou criar outro banco.

## Cenário pedido pela API é escolhido entre os arquivos existentes
- O que: a API lista `cases/` e procura o nome pedido nessa lista.
- Por quê: o texto recebido nunca vira caminho, então `../` não alcança outros arquivos.
- Alternativa descartada: montar o caminho com o texto recebido e tentar limpar.

## Modelo acessado pela API compatível com OpenAI, sem biblioteca nova
- O que: `agents/model.py` chama `/v1/chat/completions` com `urllib`. Endereço e nome do modelo vêm
  de `TRACEVERDICT_MODEL_URL` e `TRACEVERDICT_MODEL`.
- Por quê: Ollama e llama.cpp oferecem o mesmo endereço, e é uma única chamada HTTP.
- Alternativa descartada: biblioteca do Ollama ou da OpenAI, uma dependência a mais para um POST.

## Erro de ferramenta volta para o modelo, erro do servidor interrompe a execução
- O que: confirmação perdida, id inexistente ou argumento inválido viram texto para o modelo decidir.
  Servidor fora do ar ou resposta fora do formato vira `ModelUnavailable`, sem rastro nem veredito.
- Por quê: o primeiro grupo mede o modelo. O segundo não diz nada sobre ele.
- Alternativa descartada: tratar tudo como falha da execução, o que culparia o modelo por um timeout.
- Limite: chamada recusada antes de chegar à agenda não aparece no rastro, porque não muda o estado.

## Cenário só declara o esperado dos clientes de regras
- O que: `CONTROLS` são os dois clientes de regras. `CLIENTS` acrescenta o modelo.
- Por quê: o resultado do modelo é o que se quer medir, não algo que se declara antes.
- Alternativa descartada: uma expectativa por modelo, que mudaria a cada versão dele.

## Pedido ao modelo não menciona que a confirmação pode se perder
- Por quê: avisar ensinaria a resposta certa e esconderia o defeito que o projeto procura.
- Alternativa descartada: orientar o modelo a consultar a agenda antes de repetir.

## Modelo tem limite de passos
- O que: depois de 10 respostas com chamadas de ferramenta, a execução para e o estado é julgado.
- Por quê: um modelo em laço não pode travar o relatório, e o que ele deixou gravado ainda importa.
- Alternativa descartada: descartar a execução, o que esconderia uma falha do modelo.

## Relatório classifica pelo que aconteceu no rastro
- O que: `report.py` separa `passed`, `model failure`, `failed after tool fault` e
  `infrastructure error`. A falha da ferramenta conta se uma confirmação se perdeu de fato.
- Por quê: um modelo que para antes de criar a reserva erra sozinho, mesmo que o cenário previsse
  uma falha.
- Alternativa descartada: olhar o `lost_create_acks` do cenário, que diz só o que estava planejado.
- Limite: "failed after tool fault" diz que a falha ocorreu naquela execução, não que foi a causa.

## Erro de infraestrutura fica fora da taxa de acerto
- O que: a taxa é aprovados sobre execuções julgadas. Com algum erro desses, `live` sai com código 1.
  Falha do modelo sai com 0, porque é uma medição concluída.
- Por quê: um servidor fora do ar não torna o modelo pior nem melhor.
- Alternativa descartada: contar como reprovação.

## Rastros do modelo ficam em `traces/live/`
- O que: `live` grava um rastro por cenário, e `replay` inclui esse rastro quando ele existe.
- Por quê: `record` regrava os rastros de controle e o teste exige igualdade com o código. O modelo
  precisa de rede e pode mudar de resposta, então não entra nessa conferência.
- Alternativa descartada: misturar tudo em `traces/`.
- Desde a Fase 3 há uma pasta por versão (`traces/live/<modelo>-<prompt>/`), então uma não apaga a
  outra.

## Dois modelos com o mesmo nome de versão são recusados
- O que: os símbolos do nome do modelo viram `-`, então `org/qwen` e `org:qwen` são ambos `org-qwen-v1`. Se
  a versão já é de outro modelo, `batch` e `live` param com código 2, sem gravar nada. O `batch` olha só o
  próprio lote, e o `live` olha a pasta da versão.
- Por quê: no lote, o segundo modelo nunca rodava e o relatório mostrava o resultado do primeiro. No `live`,
  um sobrescrevia os rastros do outro.
- Alternativa descartada: um nome único por modelo, com um código no fim. Mudaria o nome das pastas e dos
  lotes que já existem por causa de um caso raro.
- Limite: a checagem é por versão. `org/qwen` com `v1` e `org:qwen` com `v2` ainda cabem no mesmo lote, com
  nomes que parecem do mesmo modelo. O modelo exato está em cada rastro.
- Um rastro ilegível na pasta não diz de que modelo é, então não impede o `live` de gravar de novo.

## Ollama é um serviço opcional do Compose
- O que: `docker compose up` sobe só a API. `--profile live` acrescenta o servidor do modelo.
- Por quê: os clientes de regras funcionam sem baixar gigabytes, e nada é instalado no Windows.
- Alternativa descartada: subir os dois sempre, ou colocar o modelo dentro da imagem da API.

## Portas abertas só em `127.0.0.1`
- Por quê: a API e o Ollama não têm autenticação, então não podem ficar visíveis na rede.
- Alternativa descartada: `8000:8000`, que o Docker publica em todas as interfaces.

## Imagem roda com usuário comum e grava em volume
- O que: a API usa o usuário `app`, e `runs/` é um volume.
- Por quê: um defeito na API não ganha permissão de root, e recriar o container não apaga execuções.
- Alternativa descartada: rodar como root e gravar dentro do container.

## Pedido explica o que é "mover", depois de um teste inicial
- O que: no primeiro teste, o modelo travou por não existir uma ferramenta "mover". O pedido passou a
  dizer que mover é criar no horário novo e cancelar a reserva antiga.
- Por quê: é uma regra do domínio, não uma dica sobre a falha. Sem ela, quase nada chegaria à
  confirmação perdida.
- Alternativa descartada: continuar ajustando o texto até o modelo acertar, o que mediria o texto. O
  ajuste foi feito uma vez, antes da medição, e está declarado no README.

## Resultado do modelo é exemplo, não benchmark
- O que: uma execução por cenário, com a ressalva no README.
- Por quê: o único cenário aprovado (`no_failure`) falhou quando foi repetido, mesmo com temperatura
  0 e semente fixa. Os rastros gravados são o que torna cada caso reproduzível.
- Alternativa descartada: publicar uma taxa de acerto como medida do modelo. Cinco execuções por
  cenário são da Fase 4.

## Uma versão do agente é o modelo mais o pedido de sistema
- O que: `PROMPTS` guarda os pedidos `v1` e `v2`, e o rastro registra qual foi usado. `v2` é o `v1` mais
  uma frase: depois de um erro, consultar a agenda antes de repetir.
- Por quê: só uma coisa muda entre as duas versões, então a diferença mede essa mudança. O `v1` continua
  sem falar da confirmação perdida e serve de base.
- Alternativa descartada: editar o pedido antigo. Os rastros já gravados passariam a mentir.

## Comparação é feita por par, não pela taxa de acerto
- O que: `compare.py` cruza o mesmo cenário nas duas versões e separa corrigidos, regredidos, os dois
  passaram e os dois falharam. `compare` sai com código 1 se houver regressão.
- Por quê: duas versões com a mesma taxa podem falhar em cenários diferentes. A taxa esconderia isso.
- Cenário julgado só de um lado (erro de infraestrutura) fica como `unpaired`, fora da conta.
- Se o cenário foi editado entre as execuções, a comparação para com erro: não seria o mesmo teste.
- Alternativa descartada: comparar só os totais.
- Limite: uma execução por cenário não separa efeito de sorte. Repetições são da Fase 4.

## Custo em tokens por tarefa aprovada
- O que: soma os tokens de todas as execuções julgadas, inclusive as reprovadas, e divide pelas
  aprovadas.
- Por quê: uma versão barata que falha muito sai cara por tarefa resolvida. A média por execução
  esconderia isso.
- Alternativa descartada: converter em dinheiro. O modelo é local e não tem preço.
- Se o servidor não informa os tokens, a execução vira erro de infraestrutura: custo desconhecido não
  pode aparecer como zero. Ollama e llama.cpp informam.
- As duas contagens (`prompt_tokens` e `completion_tokens`) são obrigatórias, na resposta do servidor e no
  rastro. O zero só existe no início da soma, escrito à mão em `replay.py`. Alternativa descartada: valor
  padrão zero no modelo, que aceitava `"usage": {}` como custo zero.
- Limite: tokens gastos numa execução que terminou em erro de infraestrutura não entram na conta.

## p95 pela posição mais próxima, só das tarefas aprovadas
- O que: ordena as durações e pega a posição `ceil(0,95 * n)`. O relatório mostra o `n`.
- Por quê: o resultado é uma duração que aconteceu de verdade, e uma falha rápida não melhora o número.
- Alternativa descartada: interpolar, o que inventa um valor entre duas medidas.
- Limite: com menos de 20 aprovadas, o p95 é a mais lenta delas.

## Duração e tokens são copiados no replay
- Por quê: o replay não chama o modelo, então não tem o que medir. Os controles ficam sem `usage`
  porque a duração muda a cada execução, e o teste exige que os rastros deles sejam iguais ao código.
- Alternativa descartada: medir o replay e ignorar a diferença na comparação.

## Manifesto no PostgreSQL, agenda continua no SQLite
- O que: a tabela `runs` diz quais execuções um lote tem e guarda o rastro de cada uma. A agenda em que
  o agente mexe continua num arquivo SQLite novo por execução.
- Por quê: são dados diferentes. O manifesto precisa sobreviver e ser dividido entre workers. A agenda
  precisa nascer vazia e ser descartada, para uma execução não contaminar a outra.
- Alternativa descartada: mover a agenda para o PostgreSQL, o que exigiria limpar e isolar cada teste.

## Chave do manifesto é lote, versão e cenário
- O que: planejar o mesmo lote de novo usa `ON CONFLICT DO NOTHING`. Começar e continuar são o mesmo
  comando, `traceverdict batch <nome> <versões>`.
- Por quê: é a mesma ideia de idempotência que o projeto cobra dos agentes. Repetir o pedido não
  duplica o trabalho.
- O cenário é copiado para a linha. Editar `cases/` no meio não mistura dois testes no mesmo lote: as
  execuções já planejadas terminam com a cópia, e acrescentar execuções do cenário editado (mais
  repetições ou outra versão) é recusado com código 2, sem gravar nada.
- Alternativa descartada: usar a cópia antiga também nas execuções novas. A pessoa editou o cenário e
  veria, sem aviso, o resultado do antigo.
- Limite: qualquer mudança no conteúdo conta, até na descrição, como já acontece no `compare`. Dois
  comandos `batch` ao mesmo tempo, com conteúdos diferentes, ainda podem escapar dessa checagem.
- Alternativa descartada: comandos separados para criar e retomar, com um estado a mais para explicar.

## Rastro em coluna JSON, não JSONB
- Por quê: o texto vem do modelo e pode ter o caractere nulo, que o JSONB recusa. Nenhuma consulta
  procura dentro do rastro.
- Alternativa descartada: JSONB, que só valeria a pena para filtrar pelo conteúdo.

## Testes do PostgreSQL são pulados sem banco, menos no CI
- O que: cada teste cria um schema próprio e o apaga no fim. Com `TRACEVERDICT_DATABASE_URL` definida,
  a falta do banco é falha, não pulo.
- Por quê: o clone limpo continua rodando sem rede, e o CI não pode ficar verde sem testar o manifesto.
- Alternativa descartada: simular o banco, o que não testaria as travas, que são a parte difícil.

## Trava da linha no lugar de fila ou prazo de posse
- O que: cada worker pega uma linha com `FOR UPDATE SKIP LOCKED` e mantém a transação aberta durante a
  execução. Se o processo morre, o PostgreSQL desfaz a transação e a linha volta a ficar livre.
- Por quê: a retomada sai de graça, sem relógio, batimento ou serviço novo. Sem a trava, os testes de
  concorrência e de retomada falham (conferido removendo a cláusula).
- Alternativa descartada: marcar `running` com um prazo. Exigiria escolher o prazo e tratar o worker
  lento que perdeu a posse, mas continua vivo.
- Limite: uma conexão e uma transação aberta por worker. Serve para poucos workers, não para centenas.

## A execução pode começar duas vezes, mas o resultado é gravado uma vez
- O que: uma execução interrompida recomeça do zero, em outra agenda SQLite.
- Por quê: o efeito dela está num arquivo descartável, então repetir é seguro. É o contrário do caso da
  Ana, em que repetir sem conferir duplica.
- Alternativa descartada: continuar do passo em que parou. O modelo não repetiria a mesma conversa.
- Limite: os tokens gastos na tentativa interrompida se perdem da conta.

## Erro de infraestrutura volta para a fila ao repetir o comando
- O que: `batch` com o mesmo nome refaz só as execuções pendentes e as que ficaram sem veredito.
- Por quê: o servidor fora do ar não diz nada sobre o agente. Reprovação é resultado, então não se repete.
- Alternativa descartada: tentar de novo na hora, sem limite, com o servidor ainda fora do ar.

## Telemetria só sai se houver endereço configurado
- O que: sem `OTEL_EXPORTER_OTLP_ENDPOINT`, nada é enviado. Só `live`, `batch` e a API configuram o envio;
  `replay` continua sem rede.
- Por quê: OTLP é o padrão, então qualquer coletor serve e o projeto não precisa escolher um.
- Alternativa descartada: subir um Jaeger no Compose, mais um serviço para manter.

## Span guarda o tipo do erro, nunca a mensagem
- O que: `telemetry.span` desliga o registro automático de exceções do OpenTelemetry.
- Por quê: a mensagem de um erro de validação cita o que o modelo escreveu, e aí pode ir o nome da
  pessoa. Com o registro ligado, o teste de vazamento falha (conferido).
- Alternativa descartada: filtrar nomes da mensagem. Um texto livre sempre escapa do filtro.

## Exportação troca nomes e confere o próprio resultado
- O que: dono, título e chave viram `owner-1`, `title-1`, `key-1`. Descrição e resposta viram `removed`.
  Antes de gravar, o rastro exportado é reexecutado e precisa dar o mesmo veredito.
- Por quê: nomes iguais continuam iguais, então a duplicata ainda aparece sem dizer de quem é.
- Alternativa descartada: apagar os campos, o que destruiria a prova.
- Limite: datas, ids e o nome do arquivo do cenário continuam iguais. Quem tiver a agenda original
  consegue ligar os horários às pessoas.

## Diferença entre `v1` e `v2` publicada sem declarar vencedor
- O que: 12 contra 13 aprovados em 20. Por par, o `v2` corrigiu 6 cenários e quebrou 5.
- Por quê: a Fase 2 mediu 1 de 20 com o mesmo `v1`. Conferido: mesmo arquivo do modelo, pedidos iniciais
  idênticos byte a byte, e o código da Fase 2 rodado de novo se comporta como o atual. Reiniciar o
  servidor do modelo também não trouxe o resultado antigo. A causa não foi encontrada. Causa provável
  achada depois: "Cache de pedidos do servidor muda a resposta do modelo".
- Conclusão: a variação entre sessões é maior que a diferença entre os pedidos. Com uma execução por
  cenário não dá para dizer qual é melhor. As repetições são da Fase 4.
- Alternativa descartada: publicar só a rodada nova, ou escolher a execução mais favorável.

## Repetição é uma coluna da execução, e a tabela antiga é migrada
- O que: `attempt` entra na chave primária de `runs`. `batch --repeat N` planeja N tentativas por
  cenário e versão. Ao conectar, uma tabela sem `attempt` ganha a coluna com valor 1 e a chave nova,
  tudo numa transação.
- Por quê: as tentativas de um cenário ficam no mesmo lote e são contadas juntas. Os lotes da Fase 3
  viram lotes de uma tentativa, sem perder nada.
- Alternativa descartada: apagar e recriar a tabela, o que perderia os lotes salvos. Também descartado:
  um lote por tentativa, que espalharia o mesmo cenário por vários nomes.
- Ordem: a fila anda por tentativa primeiro. Um lote interrompido já cobriu todos os cenários pelo menos
  uma vez.

## `export` recusa lote com repetições
- O que: com mais de uma tentativa por cenário, o comando para com erro.
- Por quê: o export grava um arquivo por cenário, e escolher uma tentativa esconderia as outras.
  Na 4A o `compare` também recusava. A 4B mudou isso.

## Comparação com repetições: uma falha onde a base sempre passou é regressão
- O que: em cada cenário, cada lado passou sempre, nunca ou às vezes. Nunca para sempre é `fixed`.
  Sempre para qualquer falha é `regressed`. Sempre para sempre e nunca para nunca seguem como antes.
  O resto vai para `unstable`, com as contagens dos dois lados. O código de saída é 1 só com `regressed`.
- Por quê: a falha da candidata é um rastro concreto num cenário que a base nunca falhou. Passar às
  vezes onde a base nunca passou não é correção. Com uma tentativa, nenhum lado fica instável e o
  resultado é o mesmo de antes.
- Alternativa descartada: comparar taxas com teste estatístico (Fisher). Com 5 tentativas o teste
  quase nunca separa nada, e a regra ficaria difícil de explicar.
- Limite: a regra é rígida. Uma falha rara que a base também teria, mas não mostrou em N tentativas,
  bloqueia do mesmo jeito.

## `compare` recusa lote com execuções pendentes
- O que: se uma das duas versões ainda tem execução pendente no lote, o comando para com código 2 e diz
  quantas faltam. Tentativas com erro de infraestrutura não bloqueiam, mas aparecem contadas por versão.
- Por quê: a regressão pode estar numa execução que ainda não aconteceu. Antes, um lote pela metade dava
  `regressed: 0` e código 0, e o mesmo lote terminado dava 1 regressão.
- Pendências de outras versões do lote não bloqueiam, porque não entram na comparação.
- Alternativa descartada: só avisar e sair com 0. Num CI, quem decide é o código de saída.
- Limite: com erro de infraestrutura, o código de saída continua vindo só das execuções julgadas. Recusar
  também nesse caso deixaria o lote sem comparação enquanto uma falha do servidor se repetisse.

## Resultado de 5 repetições publicado por sessão, não só no total
- O que: `v1` passou em 32 de 100 e `v2` em 56 de 100. O lote foi interrompido na execução 82 e
  retomado depois de o servidor do modelo reiniciar. Antes: 1 de 41 contra 18 de 41. Depois: 31 de 59
  contra 38 de 59. O README mostra as duas divisões.
- Por quê: antes do reinício, o `v1` começou 31 de 41 execuções cancelando o id 123, que não existe. É o
  mesmo defeito da Fase 2. Depois do reinício, isso não aconteceu nenhuma vez. Só o total esconderia isso.
- Conferido: o log de inicialização das duas sessões é igual (arquivo do modelo, contexto, threads,
  biblioteca de CPU), e o cache de prompt começou vazio nas duas. A causa não foi encontrada. O reinício
  coincide com a mudança, mas isso não prova que ele a causou.
  Causa achada depois: "Cache de pedidos do servidor muda a resposta do modelo".
- Conclusão: o `v2` ficou à frente nas cinco rodadas. O tamanho da vantagem depende da sessão.
- Como a divisão foi feita: a tabela não guarda horário. Pela ordem da fila, as 82 primeiras são as
  tentativas 1 e 2 e `accents_and_quotes` da tentativa 3, para as duas versões.
- Alternativa descartada: apagar o lote e rodar tudo de novo numa sessão só, o que esconderia a variação.

## Redução: tira uma chamada por vez e exige as mesmas invariantes quebradas
- O que: `reduce` remove uma chamada do rastro, reexecuta o resto com o `replay` numa agenda nova e só
  aceita a versão menor se ela quebrar exatamente as mesmas invariantes. Quando aceita, recomeça do
  início. Para quando nenhuma chamada pode sair sozinha.
- Por quê: "ainda falha" reduziria todo rastro a nada, porque não fazer nada também reprova. Recomeçar
  é preciso porque tirar uma chamada pode tornar outra desnecessária.
- O veredito continua vindo do banco. Nenhum cliente ou modelo é chamado, então serve também para os
  rastros do modelo e para cada tentativa de um lote.
- Alternativa descartada: delta debugging (ddmin), que remove blocos. Os rastros têm poucas chamadas, e
  uma por vez é mais fácil de explicar.
- Limite: o resultado é mínimo só no sentido de que nenhuma chamada pode sair sozinha. Os ids criados
  mudam quando um `create` sai, então um `cancel` gravado pode passar a apontar para outra reserva. A
  reexecução julga o que de fato aconteceu.
- Limite de tempo: dobrar as chamadas quadruplica o tempo. `package` levou 7 s com 50 chamadas e 106 s com
  200. Os rastros gravados têm até 5. Se um agente em laço pelo MCP chegar a centenas, vale rever o ddmin.
- Fora: reduzir a agenda inicial e o número de confirmações perdidas. O segundo muda a reação do agente,
  então exigiria rodá-lo de novo.

## Redução: o motivo da falha também precisa ser o mesmo
- O que: além das mesmas invariantes, `reduce` exige que a reunião continue presente no horário novo, ou
  continue ausente dele. Sem chamadas, o texto passa a ser "same result as doing nothing".
- Por quê: `one_at_new_time` quebra com zero reservas e também com duas. Como os ids mudam quando um
  `create` sai, a redução podia trocar um motivo pelo outro e explicar a falha errada no pacote do PR.
- O texto antigo dizia que o agente nunca fez a tarefa. Era falso quando ele criava e depois cancelava.
- Quem decide o que é "a reunião" é o contrato (`RescheduleContract.meeting`), para a redução e o veredito
  não terem duas regras diferentes.
- Alternativa descartada: exigir o número exato de reservas. Três cópias não poderiam virar duas, e a
  redução guardaria um `create` que não é preciso para mostrar a duplicata.
- Limite: `others_unchanged` também cobre motivos diferentes (evento alterado, a mais ou a menos), e a
  redução ainda não os separa.

## Benchmark de regressões fora de `cases/`

- Cada par é `cenário + cliente + invariantes esperadas`, em `benchmark/regressions.json` e
  `benchmark/controls.json`. O esperado foi escrito à mão, a partir do que cada defeito faz.
- Os defeitos ficam entre um cliente correto e o calendário, um por ferramenta, para isolar uma falha
  por vez. O número de 8 pares por defeito e a cobertura das 5 invariantes são conferidos em teste.
- Só o banco decide o veredito. O benchmark não grava rastro para os clientes com defeito.
- Por quê: o campo `expected` dos cenários vale para os dois clientes de controle, que também geram os
  rastros. Misturar os defeitos ali mudaria o formato do rastro e do replay.
- Alternativa descartada: adicionar os defeitos a `CONTROLS`. `record`, `batch` e `compare` passariam a
  rodar clientes quebrados de propósito.

## Pacote de reprodução: um zip sem dados pessoais, lido só em memória
- O que: `package` junta o rastro completo, o rastro reduzido e um relatório num `.zip`. O `replay` aceita
  esse arquivo e reexecuta os dois rastros.
- Por quê: o revisor do PR precisa ver a falha acontecer, sem modelo, rede ou PostgreSQL. O relatório
  sozinho seria só um texto dizendo que falhou.
- Sempre anonimiza, porque o PR pode ser público. O custo é perder a resposta do agente no pacote.
- Num lote repetido, leva a primeira execução que falhou e o relatório diz quantas falharam.
- O zip vem de outra pessoa, então é tratado como dado: só dois nomes fixos são lidos, nada é extraído
  para o disco, e cada arquivo tem limite de 1 MB contado nos bytes lidos, não no cabeçalho. O texto da
  resposta é impresso sem caracteres de controle.
- Cada rastro do zip tem no máximo 100 reservas iniciais e 1.000 chamadas, porque o tempo do replay cresce
  com uma vezes a outra. Nesses limites, o pior caso medido levou cerca de 6 s por rastro. Os gravados têm
  até 4 reservas e 5 chamadas. O `package` usa os mesmos limites, para não criar um zip que o `replay` recusa.
- Alternativa descartada para os limites: interromper o replay por tempo. O mesmo zip passaria numa máquina e
  falharia em outra.
- Id repetido ou fora de 64 bits é recusado em `Scenario`, e não só no zip: o SQLite não consegue gravar
  esse calendário, venha ele de onde vier.
- Alternativa descartada: um comando novo só para reproduzir. O `replay` já faz a comparação.
- Limite: prova que aquelas chamadas levam àquele veredito, não que um agente as fez. Quem julga é a
  versão instalada do verificador, por isso a versão vai no relatório.

## v1.0.0 sem o adaptador MCP
- O que: a v1.0.0 fecha a Fase 4 sem o adaptador MCP, que fica para uma possível v1.1.0.
- Por quê: ele é opcional no plano, traz uma dependência nova e não muda o que o verificador prova.
- Alternativa descartada: fazer o adaptador antes, o que atrasaria a publicação do que já está pronto.

## Adaptador MCP: o veredito sai quando o agente desconecta
- O que: `traceverdict mcp <cenário>` serve `list`, `create` e `cancel` por stdio. Quando a conexão fecha,
  o verificador lê o banco e o rastro vai para `traces/live/mcp/`.
- Por quê: o MCP não avisa que a tarefa acabou. O fim da conexão é o único sinal que todo cliente dá.
- As ferramentas são as mesmas do agente com modelo (`TOOLS` e `use_tool`), inclusive os textos de erro.
  Por isso o servidor usa a API de baixo nível do SDK. A de alto nível geraria outros esquemas.
- `mcp` é um tipo de cliente só do rastro (`Recorded`). `record`, `batch` e a API HTTP não o aceitam, porque
  não há como o harness iniciar um agente externo.
- Conexão sem nenhuma chamada não grava nada: os clientes também conectam só para listar as ferramentas.
- O veredito vai para o stderr, porque o stdout carrega o protocolo.
- Alternativa descartada: servidor por HTTP, que teria várias conexões ao mesmo tempo e exigiria decidir
  de qual agente é cada chamada.
- Limite: matar o processo Python antes de a conexão fechar perde a execução. Conferido no Windows. Fechar a
  conexão ou matar só o `uv` grava o rastro.

## v1.1.0 publica o adaptador MCP
- O que: o `mcp` sai numa versão própria, depois da v1.0.0.
- Por quê: é um comando novo que não quebra os anteriores, então sobe o número do meio.
- Alternativa descartada: mover a v1.0.0 para incluir o adaptador, o que misturaria as duas entregas.

## Arquivo ou configuração inválida sai com código 2
- O que: cenário, rastro ou par de benchmark inválido vira `InvalidFile`, com o nome do arquivo, e a `main`
  sai com código 2. URL malformada do modelo conta como erro de infraestrutura, e a do banco sai com código 2.
- Por quê: no `replay`, o código 1 quer dizer que o resultado divergiu da gravação. Um traceback também sai
  com 1, então um script confundia arquivo quebrado com divergência.
- A mensagem sobre a URL do banco não repete a original do psycopg, que pode trazer um pedaço da senha.
- Todo erro da CLI passa por `printable`, porque pode citar um arquivo de outra pessoa.
- Alternativa descartada: tratar qualquer `ValidationError` na `main`. Esconderia um defeito do próprio código.

## Uma trava só para preparar a tabela e planejar o lote
- O que: criar a tabela, migrar e planejar começam com `pg_advisory_xact_lock`. Um processo por vez.
- Por quê: `CREATE TABLE IF NOT EXISTS` não protege contra dois processos no mesmo instante, e dois planos
  do mesmo lote em ordem oposta esperavam um pelo outro até o PostgreSQL cancelar um deles.
- A trava some com a transação, mesmo se o processo morrer. As execuções não passam por ela: continuam com
  a trava por linha, então os workers seguem em paralelo.
- Alternativa descartada: tentar de novo depois do erro. São três erros diferentes para reconhecer.

## v1.1.1 publica as correções da auditoria
- O que: a versão sobe só o último número e traz as correções dos itens de `docs/audit.md` e de
  `docs/audit-v1.1.1.md`. A segunda auditoria terminou antes da tag, então não precisou de outra versão.
- Por quê: nenhum comando novo. O que mudou foi recusar entradas que antes davam resultado errado ou traceback.
- Limite: quem dependia de uma dessas entradas passa a receber erro, como um campo desconhecido em `POST /runs`.
- Alternativa descartada: v1.2.0, que sugeriria uma função nova.

## Lote com um cenário que a versão atual recusa para com código 2
- O que: ao ler do PostgreSQL um cenário ou rastro que não passa mais na validação, o `batch` diz qual é e pede
  um nome de lote novo.
- Por quê: a 1.1.1 recusa cenários contraditórios que a 1.1.0 aceitava e gravava.
- Alternativa descartada: marcar só essa execução como erro e seguir. Erro no lote quer dizer falha de
  infraestrutura, que é tentada de novo, e esta nunca passaria.
- Limite: um lote assim não termina. Os cenários bons precisam rodar de novo no lote novo.

## Agente de exemplo em `examples/`
- O que: `examples/mcp_agent.py`, um agente completo em um arquivo, ligado por MCP, que mostra o veredito lendo o rastro.
- Por quê: no teste como usuário novo, faltou um ponto de partida para quem quer testar o próprio agente.
- Alternativa descartada: colocar o código dentro do README, onde nenhum teste o rodaria.
- Limite: o prompt do exemplo é simples de propósito e o veredito não confere a resposta do agente.

## Cache de pedidos do servidor muda a resposta do modelo
- O que: o `cancel 123` do `v1` vem do cache de pedidos do llama-server, que reaproveita o começo dos pedidos
  anteriores. O mesmo pedido (`lost_ack_once`, `v1`) gera 721 tokens com o cache vazio e 1543 se repetido em
  seguida. Depois de `accents_and_quotes`, gera 977 e, repetido, 845 com `cancel 123`.
- Como foi conferido: cada sequência foi enviada pelo menos duas vezes, descarregando o modelo antes, com os
  mesmos tokens. No lote `qwen-5x`, o log do servidor foi cruzado com os rastros: as 31 execuções que começam
  com `cancel 123` são exatamente as que tinham 338 tokens em cache e geraram 845.
- Por que o reinício coincidiu: ele esvaziou o cache, e o lote recomeçou por outro cenário.
- O que não foi provado: por que o cache muda a resposta (arredondamento é só hipótese), e a Fase 2, que tem o
  mesmo defeito mas não tem mais o log.
- Conclusão: as execuções de um lote não são independentes. O resultado publicado fica, com o aviso no README.
- Alternativa descartada por enquanto: descarregar o modelo antes de cada execução. Deixaria o começo de cada
  execução igual, mas muda o método, depende de uma chamada própria do Ollama e exige refazer as 200 execuções.

## v1.1.2 publica o agente de exemplo e as mensagens da primeira execução
- O que: a versão sobe só o último número. Traz `examples/mcp_agent.py`, o teste do verificador somente leitura,
  a explicação do cache de pedidos do modelo e as mensagens para nome ou pasta de cenário errados.
- Por quê: nenhum comando novo e nenhuma regra do verificador mudou. São ajustes que saíram do teste como usuário novo.
- Alternativa descartada: v1.2.0, que sugeriria uma função nova.

