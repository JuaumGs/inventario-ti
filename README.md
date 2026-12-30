# Inventário de Equipamentos de TI

Controle de parque de equipamentos em **Python + SQLite** (sem dependências): cadastro com número de série único, busca, filtro por setor/status, fluxo de status (estoque → em uso → manutenção → baixado), controle de garantia com alerta de vencimento, importação em massa via CSV, transferência entre usuários/setores com histórico de movimentações e relatório com exportação para CSV.

## Como usar

```bash
python inventario.py adicionar --tipo notebook --modelo "Dell Latitude 5420" \
    --serie ABC123 --usuario Maria --setor Financeiro --status em_uso \
    --garantia 2027-06-30
python inventario.py listar --setor Financeiro
python inventario.py buscar ABC123
python inventario.py status 1 manutencao
python inventario.py importar parque.csv   # cadastro em massa a partir de planilha
python inventario.py transferir 1 --usuario Carlos --setor Suporte
python inventario.py historico 1           # cadastro, transferências e status, com data
python inventario.py relatorio --csv equipamentos.csv
python inventario.py relatorio --garantia-dias 60   # vencidas ou vencendo em 60 dias
```

A importação aceita um CSV com colunas `tipo,modelo,serie` (ou `numero_serie`) e opcionais `usuario,setor,status,garantia` — o mesmo formato que o relatório exporta, então dá para migrar uma planilha de parque existente de uma vez. Série já cadastrada é ignorada (reimportar não duplica) e linha inválida é reportada com o número da linha, sem derrubar o resto da importação.

Toda movimentação fica registrada: cadastro, mudança de status e transferência (de quem para quem, com setor e data/hora) aparecem em `historico <id>` — é a resposta para "essa máquina era de quem antes?". Equipamento baixado não pode ser transferido sem antes voltar a um status ativo, para um bem fora do parque não aparecer "em uso" com alguém.

A garantia é opcional (`--garantia AAAA-MM-DD`). O relatório lista, por padrão, os equipamentos não baixados com garantia vencida ou vencendo nos próximos 30 dias — é o aviso para acionar o fornecedor antes de a cobertura acabar. Bancos criados antes desse controle ganham a coluna automaticamente, sem perder os cadastros.

## Testes

```bash
python -m pytest tests/
```

## Contexto

Quem trabalha com suporte sabe: metade dos chamados começa com "qual máquina é essa, de quem é, ainda tem garantia?". Este projeto modela esse controle de forma simples e auditável, com banco relacional de verdade em vez de planilha solta.

**Autor:** João Victor Guedes de Souza — Bacharel em Tecnologia da Informação (UNIVESP), suporte de TI em Osasco/SP.
