import sqlite3
import sys
from datetime import date
sys.path.insert(0, "..")
import pytest
from inventario import (adicionar, buscar, conectar, garantias_vencendo,
                        listar, mudar_status, resumo)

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
