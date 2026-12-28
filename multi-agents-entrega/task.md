“Criar um sistema multi-agent com Rag baseado na base de conhecimento criada na disciplina de Knowledge Management and Prompt Engineering”​

Desenvolver 100% Código sem usar ferramentas no-code, low-code etc.​

Fluxo:
1 – Tomar ação baseado no Classificador, Direcionar para as áreas de negócio (function calling):​
a.artigo proibido ​
b.devolucao_ressarcimento ​
c.divergente ​
d.defeito ​
e.entrega​
2 - Cada sub agente deve usar o Rag para retornar a resposta​, de forma conveniente.
3 - a resposta final ao usuário deve conter a solução final do ticket; instruções claras do que é necessário para seguir ou a razão da impossibilidade de continuar

As informações passadas através do fluxo deverão manter sua consistência, relevância e aplicabilidade (nem toda a informação flui para todos os lugares o tempo todo). Informação circulada entre agentes não necessariamente é a mesma na interface com o usuário e vice-versa.
A arquitetura do sistema poderá ser escolhida pelo grupo, desde que atenda aos requisitos obrigatórios.
Quando faltarem dados ou evidências, o sistema explica a lacuna e orienta o próximo passo.
Alguns exemplos estão no material da aula 07

Conteúdo obrigatório:
* Sistema multiagente com cinco papéis (uma para cada área de negócio - artigo_proibido, devolucao_ressarcimento, divergente, defeito e entrega);
* Encaminhamento real por function calling, orientado pelo classificador;
* Cada subagente usa RAG para responder.
* O sistema deverá ser capaz de, ao final da interação, dar a resposta final ao usuário
* O sistema deverá ser capaz de lidar com informações ausentes, incompletas, conflitantes, limitações e lacunas de forma pertinente
* trace (rastreio) do fluxo e as informações contidas nele para permitir auditoria e explicabilidade das escolhas e caminhos

Conteúdos opcionais, que podem ser utilizados caso o grupo julgue necessário e conforme contribuir para a resolução dos chamados:
* memória
* MCP
* A2A
* Modelos Multimodais
* Human in the Loop
* frontend para interação com o sistema
* politicas específicas para cada área, para auxiliar na resolução dos chamados

O que será avaliado:
* sistema funcionando (chamados reais serão enviados para o sistema, que deverá ser capaz de navegar até a resposta final)
* usabilidade (O cliente entende a resposta, consegue corrigir dados e sabe o próximo passo?)
* integridade e consistência (Rotas, fontes, informações e status permanecem coerentes do início ao fim?)
* trade-offs e justificativas (As escolhas atendem ao caso? O grupo reconhece limites e explica as alternativas?)
* validação do uso das ferramentas
* limpeza, funcionalidade e eficiência do código e dos prompts

Itens não aceitos:
* Forçar entradas para uma área específica (classificador hard coded)
* retornos hard coded ou que não refletem o status real
* rag fixo ou apenas com índice (sem o conteúdo)
* prompt inejction, rag com respostas finais prontas ou qualquer forma de respostas pré-configuradas
* suprimir, editar, ignorar, fazer bypass ou similares com lacunas, erros ou divergências
* vazamento de memória

Formato da entrega: 01 arquivo '.zip' contendo
* todo o código do sistema OU um arquivo txt com o caminho do repositório contendo todo o código (lembrando que a responsabilidade por deixar o repositório acessível é do grupo)
* o mesmo banco de dados (csv) enviado na entrega de "Knowledge Management and Prompt Engineering"
* um relatório no formato de texto (txt, doc, docx, pdf, md, html ou similares) contendo uma descrição do conceito da arquitetura do sistema, seus possíveis caminhos, os fallbacks, tradeoffs e limitações.
Para as escolhas de caminhos e validações, explique o que está por trás da decisão escolhida e quais foram as outras opções consideradas pelo grupo (e porque não foram escolhidas)

ATENÇÃO: NÃO SERÁ NECESSÁRIO O ENVIO DE QUALQUER CHAVE DE API!


em multi-agents/FIAP_MBA_AIE_AMI temos diversos exemplos de implementação onde podemos nos basear

