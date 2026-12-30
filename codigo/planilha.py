"""Grava o resultado em Excel: preços, itens a decidir, condições e registro da conferência."""
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

AZUL = "1F3A5F"
CORES = {"Bloqueado": "F6C9C2", "Atenção": "FCE8B2", "Conferido": "DCEBDD"}
SEM_PRECO = {"nao_oferecido": "Não oferecido", "sob_consulta": "Sob consulta", "preco": "Com preço"}
LINHA_FINA = Border(bottom=Side(style="thin", color="D5DAE1"))


def _data(texto: str | None) -> date | None:
    return date.fromisoformat(texto) if texto else None


def _aba(livro: Workbook, titulo: str, colunas: list[tuple[str, int]], linhas: list[list]):
    aba = livro.create_sheet(titulo)
    aba.append([nome for nome, _ in colunas])
    for n, (_, largura) in enumerate(colunas, start=1):
        aba.column_dimensions[get_column_letter(n)].width = largura
        celula = aba.cell(1, n)
        celula.font = Font(name="Calibri", bold=True, color="FFFFFF")
        celula.fill = PatternFill("solid", fgColor=AZUL)
        celula.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    aba.row_dimensions[1].height = 32
    for linha in linhas:
        aba.append(linha)
        for celula in aba[aba.max_row]:
            texto = isinstance(celula.value, str)
            celula.alignment = Alignment(vertical="top", wrap_text=True, indent=1 if texto else 0)
            celula.border = LINHA_FINA
            if texto:
                celula.data_type = "s"  # texto vindo do PDF nunca vira fórmula
            elif isinstance(celula.value, date):
                celula.number_format = "dd/mm/yyyy"
            elif isinstance(celula.value, float):
                celula.number_format = "#,##0.00"
    aba.freeze_panes = "A2"
    return aba


def _numero(v):
    return float(v) if v is not None else None


def variacao(l: dict) -> str:
    return " · ".join(p for p in (l["configuracao"], l["acabamento"]) if p)


def gravar(destino: Path, leitura: dict, linhas: list[dict], paginas: list[dict],
           avisos: list[str], leituras: list[dict]) -> None:
    livro = Workbook()
    livro.remove(livro.active)

    precos = _aba(livro, "Preços", [
        ("Código", 11), ("Produto", 25), ("Variação", 38), ("Preço (R$)", 13), ("Status", 12),
        ("Situação", 14), ("Vale até", 12), ("Preço depois do prazo (R$)", 15),
        ("Preço impresso (R$)", 13), ("Medidas (cm)", 18), ("Página", 10), ("Conferido por", 30)],
        [[l["codigo"], l["produto"], variacao(l), _numero(l["preco"]), l["status"],
          SEM_PRECO[l["situacao"]], _data(l["valido_ate"]), _numero(l["preco_depois"]),
          _numero(l["impresso"]), l["medidas"], l["pagina"], l["origem"]] for l in linhas])
    precos.auto_filter.ref = precos.dimensions
    for n in range(2, precos.max_row + 1):
        status = precos.cell(n, 5)
        status.fill = PatternFill("solid", fgColor=CORES[status.value])

    ordem = {"Bloqueado": 0, "Atenção": 1}
    a_decidir = sorted((l for l in linhas if l["status"] in ordem), key=lambda l: ordem[l["status"]])
    decidir = _aba(livro, "Decidir", [
        ("Status", 12), ("Código", 11), ("Produto", 24), ("Variação", 30), ("Preço na planilha (R$)", 14),
        ("Por que olhar", 62), ("Hipótese (R$)", 13), ("Página", 10),
        ("Decisão", 16), ("Preço decidido (R$)", 14), ("Quem decidiu", 18), ("Data", 12)],
        [[l["status"], l["codigo"], l["produto"], variacao(l), _numero(l["preco"]),
          " ".join(l["bloqueios"] + l["atencoes"]), _numero(l["sugestao"]), l["pagina"],
          None, None, None, None] for l in a_decidir])
    for n in range(2, decidir.max_row + 1):
        decidir.cell(n, 1).fill = PatternFill("solid", fgColor=CORES[decidir.cell(n, 1).value])
    if a_decidir:
        opcoes = DataValidation(type="list", formula1='"Aceitar,Trocar o preço,Não importar"', allow_blank=True)
        decidir.add_data_validation(opcoes)
        opcoes.add(f"I2:I{decidir.max_row}")

    _aba(livro, "Condições", [("Condição informada pelo fornecedor", 110)],
         [[f"{leitura['fornecedor']} · tabela {leitura['tabela']} · vigência a partir de "
           f"{_data(leitura['vigencia_inicio']):%d/%m/%Y}"]]
         + [[c] for c in leitura["condicoes"]] + [[c["texto"]] for c in leitura["correcoes"]])

    contagem = {s: sum(l["status"] == s for l in linhas) for s in CORES}
    registro = [["Itens na planilha", len(linhas), ""],
                ["Itens com preço", sum(l["preco"] is not None for l in linhas), ""]]
    registro += [[f"Status {s}", n, ""] for s, n in contagem.items()]
    for p in paginas:
        if p["ok"] is None:
            registro.append([f"Página {p['pagina']}", "Sem texto",
                             f"Página é imagem. {p['na_leitura']} preços conferidos só entre as duas leituras."])
        else:
            registro.append([f"Página {p['pagina']}", "Bate" if p["ok"] else "NÃO BATE",
                             f"{p['no_pdf']} preços no texto do PDF e {p['na_leitura']} na leitura."])
    for n, r in enumerate(leituras, start=1):
        registro.append([f"Leitura {n}", r["modelo"],
                         f"{r['segundos']} s; custo informado pela ferramenta: US$ {r['custo_usd']:.4f}".replace(".", ",")])
    registro += [["Aviso", "", a] for a in avisos] or [["Avisos", "Nenhum", ""]]
    _aba(livro, "Registro", [("O quê", 24), ("Resultado", 24), ("Detalhe", 90)], registro)

    livro.save(destino)
