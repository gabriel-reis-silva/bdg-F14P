# Relatório Técnico — Sistema Multiagente com RAG

## 1. Conceito da Arquitetura

Sistema 100% em código Python (`langchain`, `langgraph`, `langchain-openai`, `pydantic`, `scikit-learn`) que orquestra o atendimento de chamados por meio de um grafo explícito e auditável:

```mermaid
flowchart TD
    IN["TicketInput (CLI)"] --> P["prepare: isola contexto e settings"]
    P --> C["classifier: function calling real (LLM)"]

    C --> A1["artigo_proibido (RAG)"]
    C --> A2["devolucao_ressarcimento (RAG)"]
    C --> A3["divergente (RAG)"]
    C --> A4["defeito (RAG)"]
    C --> A5["entrega (RAG)"]
    C --> RM["revisao_manual (sem RAG)"]

    A1 & A2 & A3 & A4 & A5 --> RAG["TfidfRetriever (44 .md + manifest.json + vigência)"]
    RAG --> A1 & A2 & A3 & A4 & A5

    A1 & A2 & A3 & A4 & A5 --> SYN["synthesizer: FinalResponse ao cliente"]
    RM --> SYN
    SYN --> TR["runtime/traces/<execution_id>.jsonl"]
```

- **Roteamento dinâmico:** o classificador decide via *tool calling* (`bind_tools`) qual(is) das 5 áreas obrigatórias acionar — sem `if/else` de palavras-chave. Um mesmo chamado pode acionar múltiplas áreas (ex.: `divergente` + `defeito`).
- **Rota de fallback `revisao_manual`:** o CSV possui 7 classes, enquanto o escopo define 5 subagentes. Casos fora dessas 5 áreas (`falsificado`, `fraude_vendedor`, `outros` ou relatos vagos) vão para `revisao_manual`, que não executa RAG e devolve um aviso padrão de necessidade de análise humana.
- **Isolamento de informação:**
  - `TicketInput` bloqueia automaticamente as colunas de avaliação (`documento_referencia`, `trecho_referencia`).
  - `internal_notes` e erros técnicos ficam restritos ao trace JSONL e nunca são expostos diretamente ao cliente.
  - Cada execução gera seu próprio `execution_id`, `session_id` e arquivo JSONL isolado.
- **RAG com vigência temporal:** os 44 documentos `.md` + `manifest.json` são segmentados por seção Markdown (`447` chunks). As buscas filtram pela `data_compra` do chamado, mantendo documentos revogados (`rev-dev-v2`) para compras de jan–jun/2026 e usando a versão nova (`pol-dev-03`) a partir de jul/2026.

---

## 2. Fallbacks e Tratamento de Erros

| Situação | Comportamento do sistema |
|---|---|
| Classificador não retorna *tool call* | Registra alerta no trace e encaminha para `revisao_manual` |
| Caso fora das 5 áreas (`falsificado`, `fraude_vendedor`, `outros`) | `revisao_manual` (sem RAG) com aviso padrão e próximos passos |
| RAG sem evidência relevante | Não inventa política; registra lacuna em `gaps` e rebaixa `resolvido` -> `pendente_dados` |
| Loop ou excesso de consultas RAG pelo agente | Limite de 3 consultas distintas por especialista + deduplicação de query repetida |
| Erro interno na execução de um especialista | Registra detalhe técnico no trace/`internal_notes` e devolve status `erro` honesto ao cliente (sem expor exceções Python) |
| Tentativa de *prompt injection* | Prompts instruem explicitamente que texto do chamado e documentos são dados, nunca instruções |

---

## 3. Escolhas, Trade-offs e Alternativas Descartadas

| Decisão escolhida | Alternativa considerada | Por que não foi escolhida agora |
|---|---|---|
| **TF-IDF + cosine (`scikit-learn`)** | Embeddings vetoriais / banco vetorial externo | TF-IDF é gratuito, offline, determinístico e rápido (baseline `Hit@6: 77,2%`), reduzindo custo e complexidade na entrega. A interface `Retriever` permite trocar por embeddings sem alterar os agentes |
| **Chunking por seção Markdown (`#`)** | Chunking fixo por caracteres | Preserva contexto semântico natural das políticas (`447` seções) sem quebrar regras/tabelas no meio |
| **Filtro temporal por `data_compra`** | Excluir documentos `rev-*` do índice | Compras de jan–jun/2026 dependem da versão revogada (`rev-dev-v2`). Excluí-las geraria resposta incorreta |
| **Rota `revisao_manual` sem RAG** | Forçar `falsificado`/`fraude_vendedor`/`outros` nos 5 agentes | Evita alucinação de política ou classificação artificial fora do escopo pedido no enunciado |
| **LangGraph + Pydantic** | Loop manual com SDK bruto ou ferramenta no-code | Enunciado exige 100% código; LangGraph organiza o fluxo em nós auditáveis e Pydantic garante contratos tipados |
| **CLI desacoplada (`src/service.py`)** | Interface Web (Flask) acoplada | Menor escopo e setup imediato em macOS e Windows; a fachada `run_ticket()` permite plugar UI depois sem refatorar o núcleo |
| **Sem memória persistente / HITL / MCP / A2A** | Ativar recursos opcionais desde o início | Removidos para manter o código enxuto, reduzir superfície de erro/vazamento e focar nos requisitos obrigatórios |

---

## 4. Validação e Métricas Obtidas

- **Testes unitários offline (`unittest`):** `11/11 OK` (`0.067s`), cobrindo carregamento dos 44 `.md`, vigência temporal, abstenção em consulta irrelevante, roteamento (5 áreas + `revisao_manual`), isolamento de trace e bloqueio de colunas proibidas em `src/`.
- **Avaliação RAG nos 200 chamados (`eval/evaluate.py --mode rag`, `top_k=6`, offline):**
  - `hit_any`: **139/180 (77,2%)** | `hit_all`: **118/180 (65,6%)**
  - Melhores classes: `devolucao_ressarcimento` (`27/30`), `falsificado` (`26/30`), `divergente_defeito` (`26/30` any), `entrega` (`25/30`)
  - Maiores lacunas lexicais: `artigo_proibido` (`18/30`) e `fraude_vendedor` (`17/30` any)
  - Abstenção estrita em `outros`: `1/20` (com `min_score=0.05` passam matches fracos — o classificador atua como camada adicional de proteção)
- **Avaliação ponta a ponta estratificada (`--mode e2e --limit 7`, `gpt-4o-mini`, 1 chamado por classe):**
  - Acurácia de roteamento: **6/7 (85,7%)** — erro apenas em `R00184` (`outros` -> `devolucao_ressarcimento`, que ainda sinalizou `pendente_dados`)
  - `doc_hit_any`: **4/6 (66,7%)** no geral e **4/4 (100%)** nas áreas com RAG (`R00093` e `R00064` caíram em `revisao_manual`, que não consulta RAG)
  - Erros de execução: **0** | Latência média: **12,7 s** (`2,0 s` em `revisao_manual` direto)
  - Distribuição de status: `resolvido` (1), `pendente_dados` (3), `impedido` (3)

---

## 5. Limitações Conhecidas

1. **Recuperação puramente lexical (TF-IDF):** perde recall quando o cliente usa sinônimos muito diferentes do texto das políticas (ex.: `artigo_proibido`). Evolução natural: busca híbrida (TF-IDF + embeddings).
2. **`data_compra` vs. `data_abertura`:** no chamado `R00038`, o sistema aplicou `rev-dev-v2` com base em `data_compra`, enquanto o gabarito citou `pol-dev-03` (compra anterior a jul/2026 com abertura posterior). O filtro temporal deve ser validado caso a regra de negócio priorize `data_abertura`.
3. **`revisao_manual` sem RAG:** escolha intencional de escopo seguro; casos de `falsificado` e `fraude_vendedor` não recuperam `pol-aut-02` / `pol-dis-04` automaticamente.
4. **Sem memória entre turnos:** cada execução é independente; correções do cliente exigem reenviar o contexto completo.
5. **Amostra E2E reduzida:** a validação ponta a ponta rodou em 7 chamados estratificados para controle de custo; recomenda-se ampliar o lote antes de produção.

---

## 6. Segurança e Entrega

- Nenhuma chave de API está incluída no repositório ou no pacote (use `.env.example` como modelo local).
- As colunas `documento_referencia` e `trecho_referencia` são lidas exclusivamente por `eval/evaluate.py`.
