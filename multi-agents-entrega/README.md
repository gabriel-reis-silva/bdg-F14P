# Sistema Multiagente com RAG — Atendimento de Chamados

Sistema 100% em código Python que classifica chamados de clientes via *function calling* para 5 subagentes especializados com RAG (mais rota de fallback `revisao_manual`), registra trace completo em JSONL e entrega uma resposta final estruturada com solução, próximos passos, lacunas e fontes.

> **Segurança:** nunca faça commit ou envie o arquivo `.env` com chaves de API reais.

---

## Estrutura do projeto

```text
multi-agents-entrega/
├── config/settings.py          # Caminhos, variáveis de ambiente e constantes
├── data/                       # Base oficial (44 .md + manifest.json + CSVs)
├── src/
│   ├── schemas.py              # Contratos Pydantic (bloqueia colunas de gabarito)
│   ├── tracing.py              # Rastreio JSONL e callback de ferramentas
│   ├── rag/                    # Loader por seção Markdown, vigência temporal e TF-IDF
│   ├── agents/                 # LLM, prompts, classificador, especialistas e síntese
│   ├── workflow.py             # Grafo LangGraph
│   └── service.py              # Fachada única run_ticket()
├── interfaces/cli.py           # Interface de terminal (CLI)
├── tests/                      # Testes unitários offline + check_openai.py
└── runtime/traces/             # Arquivos JSONL gerados por execução (ignorado no Git)
```

---

## Setup no Terminal

Abra o terminal e entre na pasta do projeto (`multi-agents-entrega`):

### macOS (zsh)

```zsh
cd multi-agents-entrega

# 1. Criar e ativar o ambiente virtual (Python 3.11 ou 3.12)
python3 -m venv .venv
source .venv/bin/activate

# 2. Instalar dependências
pip install --upgrade pip
pip install -r requirements.txt

# 3. Criar o arquivo .env local e preencher OPENAI_API_KEY
cp .env.example .env
```

### Windows (PowerShell)

```powershell
cd multi-agents-entrega

# 1. Criar e ativar o ambiente virtual (Python 3.11 ou 3.12)
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Criar o arquivo .env local e preencher OPENAI_API_KEY
Copy-Item .env.example .env
```

> **Dica (Windows):** se o PowerShell bloquear a ativação do script, rode uma única vez:
> `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`
> ou execute direto sem ativar usando `.\.venv\Scripts\python.exe` no lugar de `python`.

### Variáveis do `.env`

Edite o `.env` criado e preencha sua chave:

```dotenv
OPENAI_API_KEY=sua_chave_aqui
OPENAI_MODEL=gpt-4o-mini
OPENAI_TEMPERATURE=0

RAG_TOP_K=4
RAG_MIN_SCORE=0.05
TRACE_DIR=runtime/traces
```

---

## Como testar

### 1. Testes unitários offline (não consomem API)

- **macOS (zsh):**
  ```zsh
  python -m unittest discover -s tests -v
  ```
- **Windows (PowerShell):**
  ```powershell
  python -m unittest discover -s tests -v
  ```

### 2. Testar a chave da OpenAI

```zsh
# macOS / Windows (com a .venv ativada)
python tests/check_openai.py
```

### 3. Executar a CLI

**Modo interativo (pergunta os dados no terminal):**

```zsh
python -m interfaces.cli
```

Com trace exibido em tempo real:

```zsh
python -m interfaces.cli --trace
```

**Envio único por argumento:**

```zsh
python -m interfaces.cli --texto "Quero devolver minha compra, me arrependi" --data-compra 2026-08-01 --trace
```

**Testar um chamado real do CSV por ID** *(remove automaticamente `documento_referencia`, `trecho_referencia` e `classe`)*:

```zsh
python -m interfaces.cli --ticket-id R00159 --trace
```

**Saída em JSON estruturado:**

```zsh
python -m interfaces.cli --ticket-id R00159 --json
```
