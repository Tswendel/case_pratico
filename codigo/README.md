# Tabela de preços em PDF para planilha

Lê a tabela de preços de um fornecedor e gera um Excel com produto, variação e preço. Dois modelos
de IA leem o PDF sem ver a resposta um do outro. Depois, um programa sem IA compara as leituras
entre si e com o texto do próprio PDF. O que não bate, ou parece errado, vai para uma pessoa.

## Como rodar

Precisa de Python 3.12 ou mais novo.

```
pip install -r requirements.txt
python extrair.py tabela.pdf --leituras-salvas
```

`--leituras-salvas` usa as respostas já gravadas em `leituras/` para o PDF do case. Roda em
segundos, sem conta de IA. O PDF não está no repositório: use o que veio no e-mail do case.

Para ler de novo com os modelos, ou ler outro PDF, instale o
[Claude Code](https://claude.com/claude-code), entre na sua conta e rode sem a opção:

```
python extrair.py tabela.pdf
```

Essa leitura envia as páginas do PDF à Anthropic, empresa que fornece os modelos.

## O que sai

| Aba | Conteúdo |
|---|---|
| Preços | Um item por linha, com status: Conferido, Atenção ou Bloqueado |
| Decidir | Só os itens que precisam de uma pessoa, com o motivo e espaço para a decisão |
| Condições | Regras do fornecedor que mudam o preço final (IPI, frete, desconto) |
| Registro | O que foi conferido em cada página, modelos usados e custo |

O programa termina com código 1 quando há algum aviso geral, para que uma automação saiba parar.

## Arquivos

| Arquivo | Função |
|---|---|
| `extrair.py` | Comando principal, encadeia as etapas |
| `leitura.py` | Transforma as páginas em imagem e chama os modelos |
| `instrucoes.md` | O que é pedido aos modelos |
| `esquema.json` | Formato obrigatório da resposta |
| `auditoria.py` | Conferências e correções do fornecedor, sem IA |
| `planilha.py` | Grava o Excel |
| `leituras/` | Respostas dos modelos, guardadas para reprocessar e auditar |

## Limites

- Testado com um único PDF, o do case.
- Página escaneada não tem texto para comparar. Por isso, todos os itens dela pedem conferência.
- Limite de 30 páginas por PDF, ajustável em `leitura.py`.
