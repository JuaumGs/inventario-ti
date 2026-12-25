# Inventário de Equipamentos de TI

Controle de parque de equipamentos em **Python + SQLite** (sem dependências): cadastro com número de série único, busca, filtro por setor/status, fluxo de status (estoque → em uso → manutenção → baixado), controle de garantia com alerta de vencimento e relatório com exportação para CSV.

## Como usar

```bash
python inventario.py adicionar --tipo notebook --modelo "Dell Latitude 5420" \
    --serie ABC123 --usuario Maria --setor Financeiro --status em_uso \
    --garantia 2027-06-30
python inventario.py listar --setor Financeiro
python inventario.py buscar ABC123
python inventario.py status 1 manutencao
python inventario.py relatorio --csv equipamentos.csv
python inventario.py relatorio --garantia-dias 60   # vencidas ou vencendo em 60 dias
```

A garantia é opcional (`--garantia AAAA-MM-DD`). O relatório lista, por padrão, os equipamentos não baixados com garantia vencida ou vencendo nos próximos 30 dias — é o aviso para acionar o fornecedor antes de a cobertura acabar. Bancos criados antes desse controle ganham a coluna automaticamente, sem perder os cadastros.

## Testes

```bash
python -m pytest tests/
```

## Contexto

Quem trabalha com suporte sabe: metade dos chamados começa com "qual máquina é essa, de quem é, ainda tem garantia?". Este projeto modela esse controle de forma simples e auditável, com banco relacional de verdade em vez de planilha solta.

**Autor:** João Victor Guedes de Souza — Bacharel em Tecnologia da Informação (UNIVESP), suporte de TI em Osasco/SP.
