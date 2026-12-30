"""Confere a leitura dos modelos. Aqui não há IA: são contas e comparações."""
import re
import unicodedata
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import median

import pymupdf

PRECO = re.compile(r"(?<![\d.,])\d{1,3}(?:\.\d{3})+(?:,\d{2})?(?![\d,/]|\.\d)|(?<![\d.,])\d+,\d{2}(?!\d)")
DESVIO_ATENCAO = 0.12   # 12% fora do padrão da tabela: avisar
DESVIO_BLOQUEIO = 0.40  # 40% fora do padrão da tabela: bloquear


def valor(texto: str) -> Decimal:
    if not PRECO.fullmatch(texto.strip()):
        raise ValueError(f"Preço em formato inesperado: {texto!r}")
    return Decimal(texto.strip().replace(".", "").replace(",", "."))


def reais(v: Decimal | float) -> str:
    return f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def simples(texto: str | None) -> str:
    """Tira acento, caixa e pontuação para comparar nomes."""
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).strip()


def chave(item: dict) -> tuple:
    return simples(item["codigo"]), simples(item["acabamento"])


def comparar_leituras(a: dict, b: dict) -> tuple[dict, list[str]]:
    """Compara as duas leituras item a item. Devolve divergências por chave e avisos gerais."""
    divergencias, avisos = defaultdict(list), []
    por_chave_b = {chave(i): i for i in b["itens"]}
    for nome, leitura in (("primeira", a), ("segunda", b)):
        for k, n in Counter(chave(i) for i in leitura["itens"]).items():
            if n > 1:
                avisos.append(f"A {nome} leitura repetiu o item {' / '.join(k)} ({n} vezes).")
    for item in a["itens"]:
        outro = por_chave_b.pop(chave(item), None)
        if outro is None:
            divergencias[chave(item)].append("Só a primeira leitura encontrou este item.")
            continue
        for campo in ("produto", "configuracao", "medidas", "situacao", "preco", "preco_riscado", "valido_ate"):
            if simples(item[campo]) != simples(outro[campo]):
                divergencias[chave(item)].append(
                    f"Leituras diferentes em {campo}: “{item[campo]}” e “{outro[campo]}”.")
    for item in por_chave_b.values():
        avisos.append(f"Só a segunda leitura encontrou {item['codigo']} / {item['acabamento']}: {item['preco']}.")

    def resumo(leitura):
        return sorted((c["tipo"], simples(c["codigo"]), simples(c["acabamento"]), c["preco"] or "", c["data"] or "")
                      for c in leitura["correcoes"])
    if resumo(a) != resumo(b):
        avisos.append("As duas leituras entenderam as correções do fornecedor de formas diferentes.")
    return divergencias, avisos


def comparar_com_texto(pdf: Path, leitura: dict) -> tuple[list[dict], list[str]]:
    """Todo preço que existe no texto do PDF tem de estar na leitura, na mesma quantidade."""
    lidos = defaultdict(Counter)
    for i in leitura["itens"]:
        lidos[i["pagina"]].update(p for p in (i["preco"], i["preco_riscado"]) if p)
    for c in leitura["correcoes"]:
        lidos[c["pagina"]].update([c["preco"]] if c["preco"] else [])

    paginas, avisos = [], []
    with pymupdf.open(pdf) as doc:
        for numero, pagina in enumerate(doc, start=1):
            texto = pagina.get_text()
            if not texto.strip():
                paginas.append({"pagina": numero, "no_pdf": None, "na_leitura": lidos[numero].total(), "ok": None})
                continue
            impressos = Counter(PRECO.findall(texto))
            faltam, sobram = impressos - lidos[numero], lidos[numero] - impressos
            paginas.append({"pagina": numero, "no_pdf": impressos.total(),
                            "na_leitura": lidos[numero].total(), "ok": not faltam and not sobram})
            if faltam:
                avisos.append(f"Página {numero}: no PDF e fora da leitura: {dict(faltam)}.")
            if sobram:
                avisos.append(f"Página {numero}: na leitura e fora do PDF: {dict(sobram)}.")
    return paginas, avisos


def montar_linhas(leitura: dict, divergencias: dict, paginas: list[dict]) -> tuple[list[dict], list[str]]:
    """Aplica as correções do fornecedor e decide o status de cada linha."""
    sem_texto = {p["pagina"] for p in paginas if p["ok"] is None}
    linhas, avisos = [], []
    for i in leitura["itens"]:
        impresso = valor(i["preco"]) if i["situacao"] == "preco" else None
        linha = {**i, "impresso": impresso, "preco": impresso, "preco_depois": None,
                 "bloqueios": list(divergencias.get(chave(i), [])), "atencoes": [], "sugestao": None}
        if i["preco"] and "," not in i["preco"]:
            linha["atencoes"].append(f"Impresso sem centavos (“{i['preco']}”). Lido como {reais(impresso)}.")
        linhas.append(linha)

    indice = {chave(l): l for l in linhas}
    for c in leitura["correcoes"]:
        linha = indice.get((simples(c["codigo"]), simples(c["acabamento"])))
        completo = {"preco_corrigido": c["preco"], "fim_de_linha": c["data"],
                    "preco_futuro": c["preco"] and c["data"]}.get(c["tipo"])
        if linha is None or not completo:
            avisos.append(f"Correção não aplicada, tratar à mão: {c['texto']}")
            for l in linhas:
                if simples(l["codigo"]) in simples(c["texto"]):
                    l["bloqueios"].append(f"Há uma correção do fornecedor que não foi aplicada: {c['texto']}")
            continue
        if c["tipo"] == "preco_corrigido":
            linha["preco"] = valor(c["preco"])
            linha["atencoes"].append(f"O fornecedor corrigiu {reais(linha['impresso'])} para {reais(linha['preco'])} (pág. {c['pagina']}).")
        elif c["tipo"] == "fim_de_linha":
            linha["valido_ate"] = c["data"]
            linha["atencoes"].append(f"Sai de linha. Aviso do fornecedor (pág. {c['pagina']}): {c['texto']}")
        else:
            linha["valido_ate"], linha["preco_depois"] = c["data"], valor(c["preco"])
            linha["atencoes"].append(f"Preço promocional. Depois do prazo, vale {reais(linha['preco_depois'])}.")

    _procurar_fora_do_padrao(linhas)
    for l in linhas:
        if l["pagina"] in sem_texto:
            l["origem"] = "Duas leituras (página é imagem)"
            l["atencoes"].append("Página escaneada: não há texto no PDF para confirmar. Comparar com a página.")
        else:
            l["origem"] = "Texto do PDF + duas leituras"
        l["status"] = "Bloqueado" if l["bloqueios"] else "Atenção" if l["atencoes"] else "Conferido"
    return linhas, avisos


def _procurar_fora_do_padrao(linhas: list[dict]) -> None:
    """Nos móveis com colunas de tecido, compara cada preço com o tecido de base do mesmo código.

    Exemplo: se a Grade 2 costuma custar 1,07 vez a Grade 1, um valor de 0,11 vez está fora.
    """
    grupos = defaultdict(list)
    for l in linhas:
        if l["preco"]:
            grupos[l["codigo"]].append(l)
    razoes = defaultdict(list)
    for grupo in grupos.values():
        base = grupo[0]
        for l in grupo[1:]:
            l["razao"] = float(l["preco"] / base["preco"])
            razoes[(base["acabamento"], l["acabamento"])].append((l, base))
    for (nome_base, nome), pares in razoes.items():
        if len(pares) < 5:  # poucos casos não formam um padrão
            continue
        padrao = median(l["razao"] for l, _ in pares)
        for l, base in pares:
            desvio = l["razao"] / padrao - 1
            if abs(desvio) < DESVIO_ATENCAO:
                continue
            texto = (f"{nome} costuma custar {reais(padrao)} vezes a {nome_base}; "
                     f"aqui custa {reais(l['razao'])}.")
            if abs(desvio) < DESVIO_BLOQUEIO:
                l["atencoes"].append(texto)
                continue
            l["bloqueios"].append(texto)
            if abs(l["razao"] * 10 / padrao - 1) < DESVIO_ATENCAO:
                l["sugestao"] = l["preco"] * 10
                l["bloqueios"].append(f"Pode faltar um algarismo: {reais(l['sugestao'])} caberia no padrão. Confirmar com o fornecedor.")
