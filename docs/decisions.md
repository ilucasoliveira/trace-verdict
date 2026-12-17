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
- Limite: repetir a chave com outros dados devolve a reserva antiga, sem erro.

## Hypothesis adiado
- Por quê: ainda não há teste que o use.
- Alternativa descartada: instalar já na base.
