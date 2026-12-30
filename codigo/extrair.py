"""Lê a tabela de preços de um fornecedor em PDF e gera a planilha.

Uso:  python extrair.py tabela.pdf [--saida planilha.xlsx] [--leituras-salvas]
"""
import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import auditoria
import leitura
import planilha

MODELOS = ("sonnet", "opus")  # dois leitores diferentes, que não veem a resposta um do outro


def obter_leituras(pdf: Path, usar_salvas: bool) -> list[dict]:
    impressao = hashlib.sha256(pdf.read_bytes()).hexdigest()
    arquivo = leitura.PASTA / "leituras" / f"{impressao[:16]}.json"
    if usar_salvas:
        if not arquivo.exists():
            raise FileNotFoundError("Não há leitura salva para este PDF. Rode sem --leituras-salvas.")
        return json.loads(arquivo.read_text(encoding="utf-8"))
    imagens = leitura.paginas_como_imagem(pdf)
    print(f"Lendo {len(imagens)} páginas com dois modelos. Isso leva alguns minutos.")
    with ThreadPoolExecutor(max_workers=2) as executor:
        leituras = list(executor.map(lambda m: leitura.ler_com_modelo(imagens, m), MODELOS))
    arquivo.parent.mkdir(exist_ok=True)
    arquivo.write_text(json.dumps(leituras, ensure_ascii=False, indent=1), encoding="utf-8")
    return leituras


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    opcoes = argparse.ArgumentParser(description="Tabela de preços em PDF para planilha")
    opcoes.add_argument("pdf", type=Path)
    opcoes.add_argument("--saida", type=Path)
    opcoes.add_argument("--leituras-salvas", action="store_true",
                        help="reaproveita a última leitura deste PDF, sem chamar os modelos")
    args = opcoes.parse_args()

    leituras = obter_leituras(args.pdf, args.leituras_salvas)
    primeira, segunda = leituras[0]["dados"], leituras[1]["dados"]
    divergencias, avisos = auditoria.comparar_leituras(primeira, segunda)
    paginas, avisos_texto = auditoria.comparar_com_texto(args.pdf, primeira)
    linhas, avisos_correcoes = auditoria.montar_linhas(primeira, divergencias, paginas)
    avisos += avisos_texto + avisos_correcoes

    saida = args.saida or args.pdf.with_name(args.pdf.stem + "_precos.xlsx")
    planilha.gravar(saida, primeira, linhas, paginas, avisos, leituras)

    print(f"\n{len(linhas)} itens, {sum(l['preco'] is not None for l in linhas)} com preço.")
    for status in planilha.CORES:
        print(f"  {status}: {sum(l['status'] == status for l in linhas)}")
    for l in linhas:
        if l["status"] == "Bloqueado":
            print(f"  BLOQUEADO {l['codigo']} {planilha.variacao(l)}: {' '.join(l['bloqueios'])}")
    for aviso in avisos:
        print(f"  AVISO: {aviso}")
    print(f"Planilha: {saida}")
    return 1 if avisos else 0


if __name__ == "__main__":
    raise SystemExit(main())
