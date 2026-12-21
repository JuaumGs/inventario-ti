import sys
sys.path.insert(0, "..")
import pytest
from inventario import adicionar, buscar, conectar, listar, mudar_status, resumo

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
