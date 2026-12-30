import sqlite3
import sys
from datetime import date
sys.path.insert(0, "..")
import pytest
from inventario import (adicionar, buscar, conectar, garantias_vencendo,
                        importar_csv, listar, mudar_status, resumo)

@pytest.fixture()
def con():
    return conectar(":memory:")

def test_cadastro_e_busca(con):
    id_ = adicionar(con, "notebook", "Dell Latitude 5420", "ABC123", "Maria", "Financeiro", "em_uso")
    assert id_ == 1
    assert buscar(con, "ABC123")[0]["usuario"] == "Maria"
    assert listar(con, setor="Financeiro")[0]["modelo"].startswith("Dell")

def test_serie_duplicada_e_status_invalido(con):
    adicionar(con, "monitor", "LG 24", "XYZ9")
    with pytest.raises(Exception):
        adicionar(con, "monitor", "LG 24", "XYZ9")
    with pytest.raises(ValueError):
        adicionar(con, "mouse", "Logitech", "M1", status="sumiu")

def test_fluxo_de_status_e_resumo(con):
    id_ = adicionar(con, "desktop", "HP ProDesk", "HP001", status="estoque")
    assert mudar_status(con, id_, "manutencao")
    assert resumo(con) == {"manutencao": 1}
    assert not mudar_status(con, 999, "estoque")

def test_garantia_vencendo_e_data_invalida(con):
    hoje = date(2026, 12, 25)
    adicionar(con, "notebook", "Dell Latitude 5420", "G1", status="em_uso", garantia="2026-12-20")
    adicionar(con, "notebook", "Lenovo T14", "G2", status="em_uso", garantia="2027-01-10")
    adicionar(con, "monitor", "LG 24", "G3", status="em_uso", garantia="2027-12-31")
    adicionar(con, "desktop", "HP ProDesk", "G4", status="baixado", garantia="2026-01-01")
    adicionar(con, "mouse", "Logitech", "G5")
    vencendo = garantias_vencendo(con, dias=30, hoje=hoje)
    assert [i["numero_serie"] for i in vencendo] == ["G1", "G2"]
    with pytest.raises(ValueError):
        adicionar(con, "teclado", "ABNT2", "G6", garantia="30/06/2027")
    with pytest.raises(ValueError):
        garantias_vencendo(con, dias=-1, hoje=hoje)

def test_banco_antigo_ganha_coluna_de_garantia(tmp_path):
    banco = str(tmp_path / "antigo.db")
    antigo = sqlite3.connect(banco)
    antigo.execute("""CREATE TABLE equipamentos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        tipo TEXT NOT NULL, modelo TEXT NOT NULL, numero_serie TEXT UNIQUE NOT NULL,
        usuario TEXT, setor TEXT, status TEXT NOT NULL DEFAULT 'estoque',
        data_cadastro TEXT NOT NULL)""")
    antigo.execute("INSERT INTO equipamentos (tipo, modelo, numero_serie, data_cadastro) "
                   "VALUES ('notebook', 'Dell 5420', 'VELHO1', '2025-01-10')")
    antigo.commit(); antigo.close()
    con = conectar(banco)
    assert buscar(con, "VELHO1")[0]["garantia_ate"] is None
    adicionar(con, "monitor", "LG 24", "NOVO1", garantia="2027-06-30")
    assert buscar(con, "NOVO1")[0]["garantia_ate"] == "2027-06-30"

def test_importar_csv_em_massa(con, tmp_path):
    adicionar(con, "notebook", "Dell Latitude 5420", "JA-EXISTE")
    arquivo = tmp_path / "parque.csv"
    arquivo.write_text(
        "tipo,modelo,numero_serie,usuario,setor,status,garantia_ate\n"
        "notebook,Lenovo T14,IMP1,Maria,Financeiro,em_uso,2027-06-30\n"
        "monitor,LG 24,JA-EXISTE,,,estoque,\n"
        "mouse,Logitech M90,IMP2,,,status_errado,\n"
        "teclado,ABNT2,,,,estoque,\n"
        "desktop,HP ProDesk,IMP3,Carlos,Estoque,estoque,\n",
        encoding="utf-8")
    resultado = importar_csv(con, str(arquivo))
    assert resultado["importados"] == 2
    assert resultado["ignorados"] == 1
    assert len(resultado["erros"]) == 2
    assert "linha 4" in resultado["erros"][0] and "linha 5" in resultado["erros"][1]
    importado = buscar(con, "IMP1")[0]
    assert importado["usuario"] == "Maria" and importado["garantia_ate"] == "2027-06-30"
    assert buscar(con, "IMP3")[0]["status"] == "estoque"
    # Reimportar o mesmo arquivo não duplica o que já entrou.
    de_novo = importar_csv(con, str(arquivo))
    assert de_novo["importados"] == 0 and de_novo["ignorados"] == 3

def test_importar_csv_sem_colunas_obrigatorias(con, tmp_path):
    arquivo = tmp_path / "ruim.csv"
    arquivo.write_text("nome,quantidade\nmouse,3\n", encoding="utf-8")
    with pytest.raises(ValueError):
        importar_csv(con, str(arquivo))

def test_transferencia_e_historico(con):
    from inventario import historico, transferir
    id_ = adicionar(con, "notebook", "Dell Latitude 5420", "TR1", "Maria", "Financeiro", "em_uso")
    assert transferir(con, id_, "Carlos", "Suporte")
    item = buscar(con, "TR1")[0]
    assert item["usuario"] == "Carlos" and item["setor"] == "Suporte"
    # Sem --setor, mantém o setor atual.
    assert transferir(con, id_, "Ana")
    assert buscar(con, "TR1")[0]["setor"] == "Suporte"
    descricoes = [r["descricao"] for r in historico(con, id_)]
    assert descricoes[0].startswith("cadastro (em_uso) para Maria")
    assert "Maria (Financeiro) -> Carlos (Suporte)" in descricoes[1]
    assert "Carlos (Suporte) -> Ana (Suporte)" in descricoes[2]
    assert not transferir(con, 999, "Ninguém")
    with pytest.raises(ValueError):
        transferir(con, id_, "  ")

def test_historico_de_status_e_baixado_nao_transfere(con):
    from inventario import historico, transferir
    id_ = adicionar(con, "desktop", "HP ProDesk", "TR2", status="estoque")
    mudar_status(con, id_, "manutencao")
    mudar_status(con, id_, "manutencao")  # mesmo status: não polui o histórico
    descricoes = [r["descricao"] for r in historico(con, id_)]
    assert descricoes == ["cadastro (estoque)", "status: estoque -> manutencao"]
    mudar_status(con, id_, "baixado")
    with pytest.raises(ValueError):
        transferir(con, id_, "Carlos")
    assert historico(con, 999) == []
