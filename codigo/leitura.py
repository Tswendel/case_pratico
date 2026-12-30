"""Envia as páginas do PDF a um modelo Claude e recebe os itens em formato fixo."""
import base64
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf

PASTA = Path(__file__).parent
MAX_PAGINAS = 30
RESOLUCAO_DPI = 130
TEMPO_LIMITE_S = 600


def paginas_como_imagem(pdf: Path) -> list[bytes]:
    with pymupdf.open(pdf) as doc:
        if doc.page_count > MAX_PAGINAS:
            raise ValueError(f"PDF com {doc.page_count} páginas; o limite é {MAX_PAGINAS}.")
        return [pagina.get_pixmap(dpi=RESOLUCAO_DPI).tobytes("png") for pagina in doc]


def ler_com_modelo(imagens: list[bytes], modelo: str) -> dict:
    """Faz uma leitura completa. Devolve {'modelo', 'custo_usd', 'segundos', 'dados'}."""
    executavel = shutil.which("claude")
    if not executavel:
        raise RuntimeError("Claude Code não encontrado. Instale-o ou use --leituras-salvas.")

    conteudo = []
    for numero, png in enumerate(imagens, start=1):
        conteudo.append({"type": "text", "text": f"Página {numero}:"})
        conteudo.append({"type": "image", "source": {
            "type": "base64", "media_type": "image/png",
            "data": base64.b64encode(png).decode("ascii")}})
    conteudo.append({"type": "text", "text": "Transcreva todos os itens destas páginas."})
    mensagem = {"type": "user", "message": {"role": "user", "content": conteudo}}

    comando = [
        executavel, "-p", "--model", modelo,
        "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
        "--system-prompt", (PASTA / "instrucoes.md").read_text(encoding="utf-8"),
        "--json-schema", json.dumps(json.loads((PASTA / "esquema.json").read_text(encoding="utf-8"))),
        # O modelo só lê e responde: sem ferramentas, sem configurações locais, sem histórico.
        "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
    ]
    with tempfile.TemporaryDirectory() as pasta_vazia:
        processo = subprocess.run(
            comando, input=json.dumps(mensagem) + "\n", capture_output=True, text=True,
            encoding="utf-8", cwd=pasta_vazia, timeout=TEMPO_LIMITE_S)

    for linha in reversed(processo.stdout.splitlines()):
        evento = json.loads(linha)
        if evento.get("type") == "result":
            if evento.get("is_error") or not evento.get("structured_output"):
                raise RuntimeError(f"Leitura com {modelo} falhou: {evento.get('subtype')}")
            # modelUsage pode listar também um modelo auxiliar; fica o que mais escreveu.
            usado = max(evento["modelUsage"], key=lambda m: evento["modelUsage"][m]["outputTokens"])
            return {"modelo": usado, "custo_usd": evento["total_cost_usd"],
                    "segundos": round(evento["duration_ms"] / 1000),
                    "dados": evento["structured_output"]}
    raise RuntimeError(f"Leitura com {modelo} não terminou: {processo.stderr[:300]}")
