#!/usr/bin/env python3
"""Inventário de equipamentos de TI em SQLite — controle de parque para suporte.

Uso:
    python inventario.py adicionar --tipo notebook --modelo "Dell Latitude 5420" --serie ABC123 --usuario Maria --setor Financeiro [--garantia 2027-06-30]
    python inventario.py listar [--setor Financeiro] [--status em_uso]
    python inventario.py buscar ABC123
    python inventario.py status 1 manutencao
    python inventario.py importar equipamentos.csv   # cadastro em massa via CSV
    python inventario.py transferir 1 --usuario Carlos --setor Suporte
    python inventario.py historico 1                 # movimentações do equipamento
    python inventario.py relatorio [--csv equipamentos.csv] [--garantia-dias 30]
"""
import argparse, csv, sqlite3, sys
from datetime import date, datetime, timedelta

STATUS = ["em_uso", "estoque", "manutencao", "baixado"]

def conectar(banco="inventario.db"):
    con = sqlite3.connect(banco)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS equipamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL, modelo TEXT NOT NULL, numero_serie TEXT UNIQUE NOT NULL,
        usuario TEXT, setor TEXT, status TEXT NOT NULL DEFAULT 'estoque',
        data_cadastro TEXT NOT NULL, garantia_ate TEXT)""")
    # Bancos criados antes do controle de garantia ganham a coluna sem perder dados.
    colunas = {linha[1] for linha in con.execute("PRAGMA table_info(equipamentos)")}
    if "garantia_ate" not in colunas:
        con.execute("ALTER TABLE equipamentos ADD COLUMN garantia_ate TEXT")
    # Trilha de auditoria: quem ficou com o equipamento e quando mudou de status.
    con.execute("""CREATE TABLE IF NOT EXISTS movimentacoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        equipamento_id INTEGER NOT NULL REFERENCES equipamentos(id),
        descricao TEXT NOT NULL, data TEXT NOT NULL)""")
    con.commit()
    return con

def _registrar(con, equipamento_id, descricao):
    con.execute("INSERT INTO movimentacoes (equipamento_id, descricao, data) VALUES (?,?,?)",
                (equipamento_id, descricao, datetime.now().isoformat(timespec="seconds")))

def _validar_garantia(garantia):
    if garantia is None:
        return None
    try:
        return date.fromisoformat(garantia).isoformat()
    except (TypeError, ValueError):
        raise ValueError("garantia deve ser uma data no formato AAAA-MM-DD")

def adicionar(con, tipo, modelo, serie, usuario=None, setor=None, status="estoque", garantia=None):
    if status not in STATUS:
        raise ValueError(f"status deve ser um de: {', '.join(STATUS)}")
    cur = con.execute(
        "INSERT INTO equipamentos (tipo, modelo, numero_serie, usuario, setor, status, data_cadastro, garantia_ate) VALUES (?,?,?,?,?,?,?,?)",
        (tipo, modelo, serie, usuario, setor, status, date.today().isoformat(), _validar_garantia(garantia)))
    _registrar(con, cur.lastrowid,
               f"cadastro ({status})" + (f" para {usuario}" if usuario else "")
               + (f" no setor {setor}" if setor else ""))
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
    atual = con.execute("SELECT status FROM equipamentos WHERE id = ?", (id_,)).fetchone()
    if atual is None:
        return False
    if atual[0] != status:
        con.execute("UPDATE equipamentos SET status = ? WHERE id = ?", (status, id_))
        _registrar(con, id_, f"status: {atual[0]} -> {status}")
        con.commit()
    return True

def transferir(con, id_, usuario, setor=None):
    """Passa o equipamento para outra pessoa (e setor, se informado).

    Equipamento baixado não é transferido: baixa é fim de vida no parque,
    então reaproveitar exige mudar o status antes — assim o histórico
    não mostra um bem baixado "em uso" com alguém.
    """
    if not (usuario or "").strip():
        raise ValueError("usuário é obrigatório na transferência")
    atual = con.execute("SELECT usuario, setor, status FROM equipamentos WHERE id = ?",
                        (id_,)).fetchone()
    if atual is None:
        return False
    if atual[2] == "baixado":
        raise ValueError("equipamento baixado não pode ser transferido; mude o status antes")
    novo_setor = setor if setor is not None else atual[1]
    con.execute("UPDATE equipamentos SET usuario = ?, setor = ? WHERE id = ?",
                (usuario.strip(), novo_setor, id_))
    _registrar(con, id_,
               f"transferência: {atual[0] or '-'} ({atual[1] or '-'}) -> "
               f"{usuario.strip()} ({novo_setor or '-'})")
    con.commit()
    return True

def historico(con, id_):
    return [dict(l) for l in con.execute(
        "SELECT * FROM movimentacoes WHERE equipamento_id = ? ORDER BY id", (id_,))]

def resumo(con):
    return {linha[0]: linha[1] for linha in con.execute(
        "SELECT status, COUNT(*) FROM equipamentos GROUP BY status")}

def garantias_vencendo(con, dias=30, hoje=None):
    """Equipamentos (fora os baixados) com garantia vencida ou vencendo em `dias`."""
    if dias < 0:
        raise ValueError("dias não pode ser negativo")
    limite = ((hoje or date.today()) + timedelta(days=dias)).isoformat()
    return [dict(l) for l in con.execute(
        "SELECT * FROM equipamentos WHERE garantia_ate IS NOT NULL "
        "AND garantia_ate <= ? AND status != 'baixado' ORDER BY garantia_ate, id",
        (limite,))]

def importar_csv(con, caminho):
    """Cadastra equipamentos em massa a partir de um CSV.

    Colunas obrigatórias: tipo, modelo e serie (ou numero_serie). Opcionais:
    usuario, setor, status e garantia (ou garantia_ate). Série já cadastrada
    é ignorada e linha inválida vira erro reportado — uma linha ruim não
    derruba a importação inteira, que é como planilha de parque chega.
    """
    with open(caminho, newline="", encoding="utf-8-sig") as arquivo:
        leitor = csv.DictReader(arquivo)
        colunas = {c.strip().lower() for c in (leitor.fieldnames or [])}
        if not {"tipo", "modelo"} <= colunas or not ({"serie", "numero_serie"} & colunas):
            raise ValueError("CSV precisa das colunas tipo, modelo e serie (ou numero_serie)")
        resultado = {"importados": 0, "ignorados": 0, "erros": []}
        for numero, linha in enumerate(leitor, start=2):
            dados = {(chave or "").strip().lower(): (valor or "").strip()
                     for chave, valor in linha.items() if chave}
            try:
                if not dados.get("tipo") or not dados.get("modelo") or not (dados.get("serie") or dados.get("numero_serie")):
                    raise ValueError("tipo, modelo e serie são obrigatórios")
                adicionar(con, dados["tipo"], dados["modelo"],
                          dados.get("serie") or dados["numero_serie"],
                          dados.get("usuario") or None, dados.get("setor") or None,
                          dados.get("status") or "estoque",
                          dados.get("garantia") or dados.get("garantia_ate") or None)
                resultado["importados"] += 1
            except sqlite3.IntegrityError:
                con.rollback()
                resultado["ignorados"] += 1
            except ValueError as erro:
                resultado["erros"].append(f"linha {numero}: {erro}")
        return resultado

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--banco", default="inventario.db")
    sub = parser.add_subparsers(dest="comando", required=True)
    p = sub.add_parser("adicionar")
    for campo in ("tipo", "modelo", "serie"): p.add_argument(f"--{campo}", required=True)
    p.add_argument("--usuario"); p.add_argument("--setor"); p.add_argument("--status", default="estoque")
    p.add_argument("--garantia", help="fim da garantia no formato AAAA-MM-DD")
    p = sub.add_parser("listar"); p.add_argument("--setor"); p.add_argument("--status")
    p = sub.add_parser("buscar"); p.add_argument("termo")
    p = sub.add_parser("status"); p.add_argument("id", type=int); p.add_argument("novo_status")
    p = sub.add_parser("importar"); p.add_argument("arquivo", help="CSV com tipo, modelo, serie e opcionais")
    p = sub.add_parser("transferir"); p.add_argument("id", type=int)
    p.add_argument("--usuario", required=True); p.add_argument("--setor")
    p = sub.add_parser("historico"); p.add_argument("id", type=int)
    p = sub.add_parser("relatorio"); p.add_argument("--csv")
    p.add_argument("--garantia-dias", type=int, default=30,
                   help="alertar garantias vencidas ou vencendo neste prazo (padrão: 30)")
    args = parser.parse_args(argv)
    con = conectar(args.banco)
    try:
        if args.comando == "adicionar":
            print(f"Equipamento cadastrado com id {adicionar(con, args.tipo, args.modelo, args.serie, args.usuario, args.setor, args.status, args.garantia)}")
        elif args.comando in ("listar", "buscar"):
            itens = listar(con, args.setor, args.status) if args.comando == "listar" else buscar(con, args.termo)
            for i in itens:
                garantia = f" | garantia até {i['garantia_ate']}" if i.get("garantia_ate") else ""
                print(f"#{i['id']} {i['tipo']} {i['modelo']} | série {i['numero_serie']} | {i['usuario'] or '-'} ({i['setor'] or '-'}) | {i['status']}{garantia}")
            print(f"Total: {len(itens)}")
        elif args.comando == "status":
            print("Status atualizado." if mudar_status(con, args.id, args.novo_status) else "Equipamento não encontrado.")
        elif args.comando == "transferir":
            print("Transferência registrada." if transferir(con, args.id, args.usuario, args.setor)
                  else "Equipamento não encontrado.")
        elif args.comando == "historico":
            registros = historico(con, args.id)
            for r in registros:
                print(f"{r['data']}  {r['descricao']}")
            if not registros:
                print("Sem movimentações registradas para este equipamento.")
        elif args.comando == "importar":
            resultado = importar_csv(con, args.arquivo)
            print(f"Importados: {resultado['importados']} | ignorados (série duplicada): {resultado['ignorados']}")
            for erro in resultado["erros"]:
                print(f"  {erro}", file=sys.stderr)
            if resultado["erros"]:
                return 1
        elif args.comando == "relatorio":
            print("Resumo por status:", resumo(con))
            vencendo = garantias_vencendo(con, args.garantia_dias)
            if vencendo:
                print(f"Garantias vencidas ou vencendo em até {args.garantia_dias} dias:")
                for i in vencendo:
                    print(f"  #{i['id']} {i['tipo']} {i['modelo']} | série {i['numero_serie']} | garantia até {i['garantia_ate']} | {i['status']}")
            else:
                print(f"Nenhuma garantia vencendo em até {args.garantia_dias} dias.")
            if args.csv:
                itens = listar(con)
                with open(args.csv, "w", newline="", encoding="utf-8") as f:
                    escritor = csv.DictWriter(f, fieldnames=list(itens[0].keys()) if itens else
                        ["id","tipo","modelo","numero_serie","usuario","setor","status","data_cadastro","garantia_ate"])
                    escritor.writeheader(); escritor.writerows(itens)
                print(f"CSV exportado: {args.csv} ({len(itens)} equipamentos)")
    except (ValueError, OSError, sqlite3.IntegrityError) as erro:
        print(f"Erro: {erro}", file=sys.stderr); return 1
    return 0

if __name__ == "__main__":
    sys.exit(main())
