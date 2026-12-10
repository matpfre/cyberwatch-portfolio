# CyberWatch | Planejamento técnico

## Problema e objetivo

Quem recebe logs de autenticação precisa separar falhas normais de sequências que merecem revisão. O CyberWatch é um projeto de portfólio de **monitoramento defensivo offline**: importar eventos fictícios, identificar um padrão reproduzível, mostrar a evidência e permitir ao analista classificar o alerta. O objetivo de aprendizado é praticar Python, SQL, qualidade de dados, testes e comunicação de risco. Não confundir um alerta com confirmação de incidente.

**Usuário fictício:** analista iniciante que quer entender o motivo de um alerta sem ler todos os eventos. **Equipe:** Mateus (decisões e demonstração); assistente de código opcional (implementação e revisão), sem agentes executando dentro do aplicativo.

## Escopo e limites

- Entrada: arquivo JSONL de eventos de autenticação **sintéticos** no computador local.
- Saída: registros normalizados e alertas explicáveis em SQLite/CLI; painel local só na fase 3.
- Sem coleta em sistemas reais, tráfego externo pelo aplicativo, credenciais de serviços reais, dados de terceiros, bloqueio automático, scanning, exploração ou simulação operacional de ataque. O laboratório interativo usa somente loopback para requisições comuns. A rodada escolhida no painel é finita (até 60 consultas, sem envio paralelo, apenas GET /analytics), com pausa entre envios e sem alvos externos. Testes constroem registros fictícios diretamente, sem tentativa de autenticação em serviço algum.
- Wazuh, Docker e IA não são pré-requisitos. Integração eventual apenas de leitura e dados sintéticos após o MVP; IA futura, se aprovada, para explicar alertas com dados minimizados, nunca decidir, tomar ação ou substituir a detecção determinística.

## Decisões técnicas

Python 3.12+, biblioteca padrão até fase 2 (argparse, dataclasses, datetime, json, sqlite3 e unittest). SQLite para armazenamento local, encapsulado num repositório. Interface de linha de comando primeiro. Separar importação, persistência, regra e UI; manter persistência e UI independentes do detector. Sem login, chave, assinatura ou banco hospedado. A fase 3 usa Tkinter, componente opcional de Python, porque uma janela desktop lê o SQLite sem servidor, conta ou pacote pip. Os comandos existentes não importam Tk.

### Contrato v1 (fase 1)

Um objeto JSON por linha em UTF-8: event_id, timestamp, principal, source e outcome, todos strings. IDs/rótulos sintéticos ASCII, de 1 a 64 caracteres, letras/dígitos/hífen/sublinhado. Timestamp RFC 3339 em UTC, com Z, segundos (sem fração no v1); validar data e horário, normalizar internamente como datetime UTC. Outcome: success ou failure. Rejeitar campos desconhecidos, chaves duplicadas, linhas vazias e valores inválidos; não copiar a linha crua no erro. Registrar só número da linha e código do erro.

Importação com caminho explícito e limite de 2 MiB por arquivo e 4 KiB por linha (em bytes); falha de limite ou E/S aborta a importação. Linha inválida não impede inserir as demais. Contar inseridas, repetidas e inválidas separadamente. event_id é único: repetição idêntica é ignorada, conteúdo diferente com mesmo ID é conflito, contado como inválido, sem sobrescrever. SQL parametrizado. Ordenação estável por timestamp e event_id. Validar a entrada antes de persistir; rollback em erro de E/S ou de banco. Não ler arquivos fora dos caminhos fornecidos nem gravar logs originais.

CLI da fase 1 (a partir da raiz; caminhos de exemplo, sem banco padrão):

    python -m cyberwatch import --db demo.sqlite fixtures/auth-demo.jsonl
    python -m cyberwatch events --db demo.sqlite

O comando import deve usar uma única transação de escrita. O comando events apenas lê um banco existente; não deve criá-lo. Use saída textual no MVP e indique claramente os totais, sem incluir conteúdo rejeitado.

### Regra inicial (fase 2)

Ao encontrar um sucesso com pelo menos três falhas anteriores do mesmo principal **e fonte** nos cinco minutos imediatamente anteriores, gerar um alerta para o ID desse sucesso. Janela [T−5 min, T), portanto uma falha no instante exato do sucesso não conta e o limite de cinco minutos conta. Processar o conjunto por timestamp/ID; rodar de novo sobre o mesmo conjunto não duplica alertas. Guardar regra e versão, janela, principal/fonte fictícios, ID do sucesso e os IDs das falhas. Severidade inicial média, status novo; sem ação automática. Na fase 3, os estados revisado/falso positivo recebem nota local obrigatória, de 1 a 500 caracteres. O aplicativo registra a última revisão com horário UTC em transação com o status, sem histórico acumulado. Os eventos de controle incluem falhas esparsas, fontes diferentes e sucessos sem falhas. Um teste criará uma sequência benigna idêntica ao padrão para mostrar que a regra indica revisão, não invasão.

## Fases e portões

| Fase | Entrega | Para aprovar |
|---|---|---|
| 0 | Fundação: estrutura, documentação, CLI doctor, amostra sintética e CI | Testes locais verdes, comandos reproduzíveis, nenhum detector ou integração implementado |
| 1 | Modelo, importação JSONL, SQLite e CLI import/list | Arquivo de exemplo: 10 inseridas, 0 inválidas; segunda importação: 0 inseridas, 10 repetidas; casos ruins e rollback cobertos |
| 2 | Detecção offline e CLI de alertas; avaliação | Amostra: 1 alerta em evt-004; testar limites, duplicação, falso positivo e falso negativo; reportar precisão e revocação com contagens |
| 3 | Painel local de eventos e alertas, filtros e revisão manual | Interface mostra evidência; sem alertas inventados; demonstração só com dados fictícios |
| 4 | Documentação e release de portfólio | Execução a partir de um checkout limpo; revisão de privacidade, vídeo curto e limitações explícitas |

Avaliação na fase 2: criar uma amostra de avaliação distinta da fixture de desenvolvimento, rotulada antes de executar o detector. Registrar TP/FP/TN/FN por cenário, o critério do rótulo e exemplos de erro. Se o denominador de uma métrica for zero, indicar que não se aplica. Não calibrar com a mesma amostra que será usada para a avaliação final. Não extrapolar desempenho sintético para produção.
