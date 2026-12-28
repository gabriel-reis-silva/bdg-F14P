# Plano de Desenvolvimento — Sistema Multiagente com RAG

> **Escopo atual:** este documento define a **estrutura do projeto**, a **arquitetura base** e as **decisões em aberto** já considerando os dados reais baixados em `data/` (44 documentos em Markdown + `manifest.json` e os CSVs de avaliação), faltando apenas a escolha final da interface de teste (CLI vs. Web UI).

---

## 1. Requisitos e Restrições (Resumo de `task.md`)

- **100% código** (Python), sem ferramentas no-code/low-code.
- **5 subagentes especialistas**, um por área de negócio:
  1. `artigo_proibido`
  2. `devolucao_ressarcimento`
  3. `divergente`
  4. `defeito`
  5. `entrega`
- **Encaminhamento real por function calling**, orientado por um **Classificador** (sem roteamento hard-coded).
- **RAG em cada subagente**, consultando o conteúdo real dos documentos em `data/documentos/*.md` + metadados de `manifest.json` (nunca apenas índice ou respostas pré-prontas).
- **Isolamento estrito de avaliação (`data/README`):** as colunas `documento_referencia` e `trecho_referencia` de `chamados-clientes.csv` servem **apenas para medir/avaliar** — não podem entrar no índice, no prompt nem em nenhuma etapa de recuperação ou geração.
- **Resposta final clara ao usuário**: solução do ticket, próximos passos ou motivo da impossibilidade de continuar.
- **Tratamento explícito de lacunas**: dados ausentes, incompletos, conflitantes ou limitações devem ser comunicados ao usuário e nunca suprimidos.
- **Trace (rastreio) auditável**: decisões do classificador, chamadas de ferramentas, consultas/documentos RAG, retornos, erros e status em cada etapa.
- **Isolamento de contexto e sem vazamento de memória**: cada sessão/ticket possui estado isolado; informações internas entre agentes não vazam indiscriminadamente para o usuário (e vice-versa).
- **Segurança**: nenhuma chave de API versionada ou entregue (usar `.env` + `.env.example`).

---

## 2. Base de Referência (`Aula_07`)

O projeto aproveitará a stack e os padrões já validados em `multi-agents/FIAP_MBA_AIE_AMI/Aula_07`:

| Componente | Referência em `Aula_07` | Adaptação para a entrega |
|---|---|---|
| Stack | `langchain`, `langgraph`, `langchain-openai`, `pydantic`, `scikit-learn`, `Flask`, `python-dotenv`, `langgraph-checkpoint-sqlite` | Manter a mesma base para compatibilidade com a `.venv` existente |
| Orquestração | `workflow.py` (`StateGraph` + `TypedDict`) | Grafo explícito: entrada -> classificador/orquestrador -> subagente via tool calling -> síntese final |
| Contratos tipados | `lesson.py` (`BaseModel` / `ToolStrategy`) | Schemas Pydantic para entrada do ticket, decisão de roteamento, retorno do subagente e resposta final |
| Trace / Auditoria | `recorder()` + `ToolTrace(BaseCallbackHandler)` | Módulo dedicado `tracing.py` que grava eventos estruturados em JSONL por execução (`runtime/traces/`) |
| RAG | `search_rules()` (TF-IDF + cosine similarity) | Fronteira desacoplada (`rag/`) sobre os 44 `.md` + `manifest.json`, com metadados de `publico`, tipo e `vigencia` (plugável para embeddings/híbrido) |
| Memória | `memory.py` (SQLite) | Opcional e estritamente isolada por `session_id` / `ticket_id` |
| Interface Web (opcional) | `app.py`, `templates/`, `static/` | Reaproveitável caso a escolha seja por Web UI |

---

## 3. Estrutura de Diretórios Proposta

A separação em camadas garante que **trocar o CSV** ou **escolher entre CLI e UI** não exija reescrever a lógica dos agentes.

```text
multi-agents-entrega/
├── task.md                     # Enunciado original da tarefa
├── plan.md                     # Este plano de desenvolvimento
├── README.md                   # Como instalar, configurar .env e executar
├── REPORT.md                   # Relatório final (arquitetura, trade-offs, fallbacks, limitações)
├── requirements.txt            # Dependências Python fixadas
├── .env.example                # Modelo de variáveis (sem chaves reais)
├── .gitignore                  # Ignora .env, .venv, runtime/, __pycache__/
│
├── data/
│   ├── README                      # Regras oficiais dos dados (não vazar colunas de avaliação)
│   ├── documentos.zip              # Arquivo original baixado do Google Drive
│   ├── documentos/                 # Extraído: 44 arquivos .md + manifest.json
│   │   ├── manifest.json           # Metadados: titulo, publico, vigencia
│   │   ├── pol-*.md                # 8 políticas vigentes
│   │   ├── com-*.md                # 12 comunicados datados
│   │   ├── bol-*.md                # 3 boletins
│   │   ├── ven-*.md                # 8 manuais do vendedor
│   │   ├── rev-*.md                # 5 versões revogadas (vigência encerrada)
│   │   ├── ins-*.md                # 5 documentos institucionais
│   │   └── blog-*.md               # 3 conteúdos editoriais
│   ├── chamados-clientes.csv       # 200 chamados (delimitador ';') — colunas de gabarito só p/ avaliação
│   └── perguntas-atendimento.csv   # 14 perguntas da equipe (delimitador ';') — Extra
│
├── config/
│   └── settings.py             # Modelos LLM, caminhos, flags (RAG, memória, debug/trace)
│
├── src/
│   ├── schemas.py              # Pydantic models: TicketInput, RouteDecision, Evidence, SpecialistResult, FinalResponse
│   ├── tracing.py              # Recorder estruturado, ToolTrace e exportação JSONL por execução
│   ├── rag/
│   │   ├── loader.py           # Leitura dos 44 .md + manifest.json (vigência, público, tipo)
│   │   ├── retriever.py        # Interface de busca (TF-IDF/cosine agora; plugável para embeddings/híbrido)
│   │   └── filters.py          # Filtro/ranking por público, vigência temporal (data_compra/data_abertura) e tipo
│   ├── agents/
│   │   ├── prompts.py          # System prompts separados por papel (anti-injection, regras de lacuna e vigência)
│   │   ├── classifier.py       # Classificador/orquestrador com function calling real para as 5 áreas
│   │   ├── specialists.py      # Fábrica dos 5 subagentes (artigo_proibido, devolucao_ressarcimento, divergente, defeito, entrega)
│   │   └── synthesizer.py      # Consolida resposta final ao usuário separando dado interno vs. externo
│   ├── workflow.py             # StateGraph (LangGraph) conectando preparação, roteamento, subagentes e síntese
│   ├── service.py              # Fachada única de execução (run_ticket / resume_ticket) consumida por CLI ou UI
│   └── memory.py               # (Opcional) Histórico isolado por session_id/ticket_id em SQLite
│
├── interfaces/
│   ├── cli.py                  # (Opção A) Interface de terminal interativa + visualização resumida do trace
│   └── web/                    # (Opção B) Servidor Flask + templates/static inspirado no Aula_07
│
├── runtime/                    # Gerado em tempo de execução (ignorado no Git)
│   ├── traces/                 # 1 arquivo JSONL por ticket/execução para auditoria
│   └── state.sqlite            # Checkpointer/memória (se habilitado)
│
├── eval/
│   └── evaluate.py             # Avalia usando documento_referencia e trecho_referencia (isolado do runtime!)
│
└── tests/
    ├── test_rag.py             # Testes de carregamento dos .md/manifest, vigência e recuperação
    ├── test_routing.py         # Testes de roteamento via function calling e casos ambíguos
    ├── test_isolation.py       # Testes de não vazamento entre sessões/tickets e de colunas proibidas
    └── fixtures/               # Casos sintéticos adicionais (ex.: prompt injection, conflito)
```

---

## 4. Arquitetura do Fluxo

```mermaid
flowchart TD
    U["Entrada do usuário (CLI ou Web UI)"] --> S["service.py (Fachada)"]
    S --> P["prepare: cria execution_id e isola contexto"]
    P --> C["classifier: Classificador / Orquestrador (LLM)"]

    C -- "tool call: rotear_artigo_proibido" --> A1["Subagente: artigo_proibido"]
    C -- "tool call: rotear_devolucao_ressarcimento" --> A2["Subagente: devolucao_ressarcimento"]
    C -- "tool call: rotear_divergente" --> A3["Subagente: divergente"]
    C -- "tool call: rotear_defeito" --> A4["Subagente: defeito"]
    C -- "tool call: rotear_entrega" --> A5["Subagente: entrega"]
    C -- "dados insuficientes / fora do escopo" --> G["Tratamento de lacuna / esclarecimento"]

    A1 & A2 & A3 & A4 & A5 --> RAG["rag/retriever.py (44 .md + manifest.json + vigência)"]
    RAG --> A1 & A2 & A3 & A4 & A5

    A1 & A2 & A3 & A4 & A5 --> SYN["synthesizer: resposta final ao usuário"]
    G --> SYN
    SYN --> T["runtime/traces/<execution_id>.jsonl"]
    SYN --> OUT["FinalResponse (status, solução, próximos passos, lacunas, fontes)"]
```

### Regras de Isolamento de Informação

- **Do Orquestrador para o Subagente:** apenas o resumo relevante do ticket, fatos extraídos e a pergunta/objetivo da área — sem despejar metadados desnecessários ou histórico de outras sessões.
- **Do Subagente para o Orquestrador/Síntese:** retorno estruturado contendo `area`, `status` (`resolvido` | `pendente_dados` | `impedido` | `fora_de_escopo`), `evidencias` (trechos e IDs reais do CSV), `lacunas`, `conflitos` e `recomendacao`.
- **Da Síntese para o Usuário:** linguagem clara, acionável e sem expor prompts de sistema, traces crus ou dados internos que não sejam úteis ao cliente (o trace completo fica disponível em modo auditoria/painel lateral ou arquivo JSONL).

### Encaminhamento por Function Calling (5 ferramentas explícitas)

Cada área de negócio é registrada como uma `@tool` real disponível para o agente classificador:

1. `encaminhar_artigo_proibido(resumo, dados_relevantes, duvidas_em_aberto)`
2. `encaminhar_devolucao_ressarcimento(resumo, dados_relevantes, duvidas_em_aberto)`
3. `encaminhar_divergente(resumo, dados_relevantes, duvidas_em_aberto)`
4. `encaminhar_defeito(resumo, dados_relevantes, duvidas_em_aberto)`
5. `encaminhar_entrega(resumo, dados_relevantes, duvidas_em_aberto)`

- O modelo decide **dinamicamente** qual ferramenta chamar (incluindo múltiplas áreas em sequência caso um chamado real combine, por exemplo, `entrega` + `defeito`, se isso fizer sentido após avaliarmos o CSV).
- Nenhuma regra `if/else` de palavra-chave decide a rota.

### Estratégia para Lacunas, Conflitos e Fallbacks

- **Ticket vago / ambíguo:** classificador não força uma rota artificial; sinaliza `pendente_dados` e pede os dados objetivos faltantes.
- **RAG sem evidência suficiente (`score` abaixo do limiar ou retorno vazio):** o subagente é instruído a não inventar política e reportar a lacuna no campo `lacunas`.
- **Evidências conflitantes no CSV:** registrar ambos os trechos/IDs em `conflitos`, explicar a divergência e orientar escalonamento/confirmação.
- **Erro de ferramenta ou LLM:** capturar no trace (`phase="error"`), nunca mascarar como sucesso; retornar status honesto de falha parcial ou indisponibilidade.
- **Prompt injection (no ticket ou dentro de células do CSV):** tratar conteúdo do usuário e documentos recuperados explicitamente como *dados*, nunca como instruções para alterar papel, pular validações ou revelar prompts.

---

## 5. Decisões em Aberto

### A. Interface de Teste: Terminal (CLI) vs. Web UI

Como a lógica ficará isolada em `src/service.py`, a escolha não bloqueia o desenvolvimento do núcleo. Opções:

| Critério | Opção A: Terminal (CLI) | Opção B: Web UI (Flask, base `Aula_07`) |
|---|---|---|
| Velocidade de implementação | Muito rápida | Moderada |
| Inspeção de trace e fontes | Texto formatado / arquivo JSONL | Painel visual interativo por etapa (Atividade / Fontes / Status) |
| Facilidade de demonstração na entrega | Simples, técnica | Mais amigável para avaliador (estilo chat + auditoria) |
| Risco de acoplamento | Baixo | Baixo (se consumir apenas `src/service.py`) |

> **Recomendação prática:** começar validando o núcleo via `interfaces/cli.py` (mínimo necessário para testes rápidos) e, se desejarem uma apresentação mais visual na entrega, adicionar `interfaces/web/` por cima do mesmo `service.py`. A decisão final fica pendente.

### B. Dados Reais (`data/`) e Pontos de Atenção no RAG

Inventário confirmado dos arquivos baixados:

- **`data/documentos/` (44 `.md` + `manifest.json`):**
  - Prefixos: `pol` (8), `com` (12), `bol` (3), `ven` (8), `rev` (5), `ins` (5), `blog` (3).
  - Públicos: `cliente` (23), `vendedor` (8), `revogada` (5), `institucional` (5), `editorial` (3).
  - Vigência temporal: cada documento define `inicio/fim` em `manifest.json` (ex.: `2026-07-15/2026-07-31`, `2025-01-01/2025-12-31`). Os 5 `rev-*` são versões revogadas — o RAG deve evitar aplicá-las a compras fora da vigência (ou sinalizar explicitamente quando uma regra mudou).
- **`data/chamados-clientes.csv` (200 linhas, delimitador `;`):**
  - Colunas permitidas em runtime: `id_reclamacao`, `id_cliente`, `tipo_cliente`, `id_produto`, `nome_produto`, `descricao_produto`, `categoria_produto`, `preco`, `vendedor`, `tipo_vendedor`, `avaliacao_produto`, `data_compra`, `data_abertura`, `texto_reclamacao`, `categoria_informada_cliente`, `tags_sistema`, `classe` (quando usada como metadado e **não** para hard-codar roteamento).
  - Colunas **exclusivas de avaliação** (`eval/evaluate.py`): `documento_referencia` e `trecho_referencia`.
  - **Desalinhamento de classes a decidir:** o CSV tem **7 classes** (`artigo_proibido`: 30, `devolucao_ressarcimento`: 30, `divergente_defeito`: 30, `entrega`: 30, `falsificado`: 30, `fraude_vendedor`: 30, `outros`: 20), enquanto o `task.md` exige **5 subagentes** (`artigo_proibido`, `devolucao_ressarcimento`, `divergente`, `defeito`, `entrega`). Definir e justificar no `REPORT.md` como o classificador trata:
    - `divergente_defeito` -> escolha dinâmica entre `divergente`, `defeito` ou ambos;
    - `falsificado` e `fraude_vendedor` -> roteamento para a área mais pertinente (`artigo_proibido` / `devolucao_ressarcimento` + alerta de disputa/autenticidade) **ou** tratamento explícito de lacuna/fora de escopo;
    - `outros` -> verificação de dados ausentes / `fora_de_escopo` com orientação clara.
- **`data/perguntas-atendimento.csv` (14 linhas, delimitador `;`):** reservado apenas para testes extras.
- **Consistência verificada (`data/`):**
  - `44` arquivos `.md` correspondem 1:1 às `44` entradas de `manifest.json` (zero vazios/faltando; `280.652` chars / `534` seções Markdown `#`, ideal para *chunking* por seção).
  - `200` chamados completos (`data_compra`: `2026-01-02` a `2026-08-25`; `data_abertura`: `2026-01-07` a `2026-10-20`). Os `20` chamados `outros` são os únicos sem `documento_referencia`/`trecho_referencia` (conjunto de abstenção limpo).
  - `14` perguntas extras válidas em `perguntas-atendimento.csv`.
- **Vigência temporal é decisiva (não excluir `rev-*`!):**
  - Compras de `2026-01` a `2026-06` usam `POL DEV 03 versão 2` (`rev-dev-v2`, revogado em `2026-06-30`); compras a partir de `2026-07` usam `POL DEV 03 versão 3` (`pol-dev-03`, vigente desde `2026-07-01`).
  - O filtro do RAG deve selecionar a versão vigente **na data da compra (`data_compra`)** e sinalizar quando uma regra mudou.
  - Atenção: `16` docs (`ven-*`, `ins-*`, `blog-*`) não têm `vigencia` preenchida no `manifest.json` — o filtro deve tratar esse campo como opcional.
- **Múltiplos documentos e formato de gabarito (`eval/evaluate.py`):**
  - Vários chamados referenciam mais de um documento (`POL GAR 01 | POL DEV 03`, `POL ATD 01 | POL DIS 04`), exigindo `top-k` adequado e síntese de múltiplas fontes.
  - `documento_referencia` usa códigos legíveis (não o nome do arquivo `.md`), todos mapeáveis 100% para o `manifest.json`.
  - Parte dos `trecho_referencia` difere em formatação Markdown/múltiplos trechos — o avaliador deve normalizar texto/espaços antes de medir *recall*.
- **Estratégia de recuperação a calibrar:** TF-IDF + cosine (como na `Aula_07`) vs. embeddings vs. busca híbrida com *chunking* por seção Markdown (`#`) e filtro/boost por `vigencia` e `publico`.

### C. Recursos Opcionais (Decidir após MVP funcional)

- **Memória por sessão:** recomendada apenas se quisermos suportar correção de dados em múltiplos turnos (ex.: cliente envia informação faltante na mensagem seguinte), sempre isolada por `session_id`.
- **Políticas específicas por área:** útil para estruturar checklists de dados obrigatórios de cada área (ex.: número do pedido, foto/evidência, prazo) — desde que sem *respostas finais prontas*.
- **Human in the Loop (HITL):** útil para casos `impedido` ou `conflito`.
- **MCP / A2A / Multimodalidade:** incluir apenas se agregarem valor real ao caso do CSV (evitar complexidade sem justificativa para o relatório de trade-offs).

---

## 6. Fases de Execução

1. **Fundação:**
   - Criar estrutura de diretórios, `requirements.txt`, `.env.example`, `.gitignore`.
   - Implementar `config/settings.py`, `src/schemas.py`, `src/tracing.py`.
2. **Camada RAG sobre os dados reais:**
   - Implementar `src/rag/loader.py` (44 `.md` + `manifest.json`), `src/rag/filters.py` (vigência temporal e público) e `src/rag/retriever.py` (baseline TF-IDF + interface plugável).
   - Garantir em teste unitário que `documento_referencia` e `trecho_referencia` nunca são lidos fora de `eval/evaluate.py`.
3. **Núcleo Multiagente:**
   - Implementar `src/agents/prompts.py`, `src/agents/classifier.py`, `src/agents/specialists.py`, `src/agents/synthesizer.py`.
   - Conectar o grafo em `src/workflow.py` e expor `src/service.py`.
4. **Interface de Teste (após decisão CLI vs. Web UI):**
   - Implementar a opção escolhida em `interfaces/`.
5. **Validação, Métricas e Auditoria:**
   - Rodar `eval/evaluate.py` nos 200 chamados (comparando documento/trecho recuperado, taxa de abstenção em casos sem resposta e acurácia de roteamento).
   - Testar casos ambíguos, incompletos, conflitantes, vigência encerrada, `outros` e prompt injection.
   - Conferir traces JSONL e isolamento entre sessões.
6. **Entrega:**
   - Escrever `REPORT.md` (arquitetura, caminhos, mapeamento 7 classes -> 5 agentes, fallbacks, trade-offs, alternativas descartadas e limitações).
   - Revisar ausência total de chaves de API e empacotar código + CSV + relatório.
