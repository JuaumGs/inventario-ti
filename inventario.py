#!/usr/bin/env python3
"""Inventário de equipamentos de TI em SQLite — controle de parque para suporte.

Uso:
    python inventario.py adicionar --tipo notebook --modelo "Dell Latitude 5420" --serie ABC123 --usuario Maria --setor Financeiro
    python inventario.py listar [--setor Financeiro] [--status em_uso]
    python inventario.py buscar ABC123
    python inventario.py status 1 manutencao
    python inventario.py relatorio [--csv equipamentos.csv]
"""
import argparse, csv, sqlite3, sys
from datetime import date

STATUS = ["em_uso", "estoque", "manutencao", "baixado"]

def conectar(banco="inventario.db"):
    con = sqlite3.connect(banco)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS equipamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL, modelo TEXT NOT NULL, numero_serie TEXT UNIQUE NOT NULL,
        usuario TEXT, setor TEXT, status TEXT NOT NULL DEFAULT 'estoque',
        data_cadastro TEXT NOT NULL)""")
    return con

def adicionar(con, tipo, modelo, serie, usuario=None, setor=None, status="estoque"):
    if status not in STATUS:
        raise ValueError(f"status deve ser um de: {', '.join(STATUS)}")
    cur = con.execute(
        "INSERT INTO equipamentos (tipo, modelo, numero_serie, usuario, setor, status, data_cadastro) VALUES (?,?,?,?,?,?,?)",
        (tipo, modelo, serie, usuario, setor, status, date.today().isoformat()))
    con.commit()
    return cur.lastrowid

def listar(con, setor=None, status=None):
    sql, params = "SELECT * FROM equipamentos WHERE 1=1", []
    if setor: sql += " AND setor = ?"; params.append(setor)
    if status: sql += " AND status = ?"; params.append(status)
    return [dict(l) for l in con.execute(sql + " ORDER BY id", params)]

def buscar(con, termo):
    like = f"%{termo}%"
    return [dict(l) for l in con.execute(
        "SELECT * FROM equipamentos WHERE numero_serie LIKE ? OR modelo LIKE ? OR usuario LIKE ? ORDER BY id",
        (like, like, like))]

def mudar_status(con, id_, status):
    if status not in STATUS:
        raise ValueError(f"status deve ser um de: {', '.join(STATUS)}")
    cur = con.execute("UPDATE equipamentos SET status = ? WHERE id = ?", (status, id_))
    con.commit()
    return cur.rowcount > 0

def resumo(con):
    return {linha[0]: linha[1] for linha in con.execute(
        "SELECT status, COUNT(*) FROM equipamentos GROUP BY status")}

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", default="inventario.db")
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("adicionar")
    for campo in ("tipo", "modelo", "serie"): p.add_argument(f"--{campo}", required=True)
    p.add_argument("--usuario"); p.add_argument("--setor"); p.add_argument("--status", default="estoque")
    p = sub.add_parser("listar"); p.add_argument("--setor"); p.add_argument("--status")
    p = sub.add_parser("buscar"); p.add_argument("termo")
    p = sub.add_parser("status"); p.add_argument("id", type=int); p.add_argument("novo_status")
    p = sub.add_parser("relatorio"); p.add_argument("--csv")
    args = parser.parse_args(argv)
    con = conectar(args.banco)
    try:
        if args.comando == "adicionar":
            print(f"Equipamento cadastrado com id {adicionar(con, args.tipo, args.modelo, args.serie, args.usuario, args.setor, args.status)}")
        elif args.comando in ("listar", "buscar"):
            itens = listar(con, args.setor, args.status) if args.comando == "listar" else buscar(con, args.termo)
            for i in itens:
                print(f"#{i['id']} {i['tipo']} {i['modelo']} | série {i['numero_serie']} | {i['usuario'] or '-'} ({i['setor'] or '-'}) | {i['status']}")
            print(f"Total: {len(itens)}")
        elif args.comando == "status":
            print("Status atualizado." if mudar_status(con, args.id, args.novo_status) else "Equipamento não encontrado.")
        elif args.comando == "relatorio":
            print("Resumo por status:", resumo(con))
            if args.csv:
                itens = listar(con)
                with open(args.csv, "w", newline="", encoding="utf-8") as f:
                    escritor = csv.DictWriter(f, fieldnames=list(itens[0].keys()) if itens else
                        ["id","tipo","modelo","numero_serie","usuario","setor","status","data_cadastro"])
                    escritor.writeheader(); escritor.writerows(itens)
                print(f"CSV exportado: {args.csv} ({len(itens)} equipamentos)")
    except (ValueError, sqlite3.IntegrityError) as erro:
        print(f"Erro: {erro}", file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
