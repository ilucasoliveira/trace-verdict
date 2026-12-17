# Decisões técnicas

## Python 3.12 fixado em `.python-version`
- Por quê: mesma versão em qualquer máquina e no CI.
- Alternativa descartada: usar o Python do sistema (3.14 na máquina atual).

## `docs/reference/` fora do ruff
- Por quê: é o experimento original, não faz parte do pacote.
- Alternativa descartada: reformatar o arquivo.

## Hypothesis adiado
- Por quê: ainda não há teste que o use.
- Alternativa descartada: instalar já na base.
