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

## Hypothesis adiado
- Por quê: ainda não há teste que o use.
- Alternativa descartada: instalar já na base.
