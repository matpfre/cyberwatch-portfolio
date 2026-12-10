# CyberWatch | Extensão HTTP offline

A **Sales Analytics API** serve de referência de domínio para a demonstração: `GET /sales`, `POST /sales` e `GET /analytics`. Ela não é chamada nem modificada. Os arquivos de exemplo foram montados manualmente e não vieram de servidores, clientes ou sistemas reais.

Na raiz:

    python3 -m cyberwatch http --baseline fixtures/http-baseline.jsonl fixtures/http-demo.jsonl
    python3 -m unittest discover -s tests -v

No PowerShell com o iniciador do Python, troque `python3` por `py -3`. A saída tem um JSON por minuto e rota. Não há alterações no SQLite do painel de autenticação.

## O que comparar

- Às 10h03, `/analytics` tem 105 requisições, sem deterioração: normal.
- Às 10h04, o volume sobe para 230, mas o serviço continua saudável: pico sem degradação.
- Às 10h05, `/analytics` tem 240 requisições, 10% de erros 5xx e p95 de 760 ms: alerta de sobrecarga. `/sales` segue normal nesse minuto.
- Às 10h06, a rota tem erros e lentidão, mas sem aumento de volume: degradação sem pico. Isso pode ser investigado sem atribuir a causa ao volume.

O **p95** é o tempo até o qual cerca de 95% das respostas terminam, não o tempo médio. Os exemplos já trazem esse valor agregado; o CyberWatch não o calcula a partir de requisições individuais.

A regra exige ao menos três janelas históricas anteriores da mesma rota e método, com mediana de volume maior que zero. Registra alerta quando o volume é pelo menos o dobro da mediana **e** a taxa 5xx é de pelo menos 5% ou o p95 é de pelo menos 500 ms. Os limiares são didáticos: não foram calibrados para produção, e uma sobrecarga pode ter várias causas, inclusive uma falha interna. Esses dados não identificam DDoS nem SQL injection.

## Contrato e continuidade

Cada entrada JSONL consiste em uma janela de um minuto com `start_utc`, `method`, `route`, `requests`, `errors_5xx` e `p95_ms`. Aceita somente os nomes sintéticos de rota acima, valores agregados e UTC exato no início de um minuto. Rejeita linhas duplicadas, campos extras e métricas inválidas sem mostrar o conteúdo bruto. Não recebe IP, corpo, query string, cookies, cabeçalhos ou identificadores de clientes.

Próximo passo possível: criar um exportador **local e opcional** na Sales Analytics que grave esse mesmo contrato para um ambiente próprio de desenvolvimento e testar só com dados fictícios e uso normal. Antes disso, validar cenários adicionais (horários, volume pequeno, alterações de capacidade) e ampliar a revisão com exportação de casos quando necessário. Não há coleta em tempo real, bloqueio, ligação com WAF ou geração ativa de tráfego nesta versão.

## Ver os gráficos no painel

Na pasta raiz do projeto, crie um banco de demonstração para abrir o painel (se já tiver um banco de demo com os eventos de login, pode pular o primeiro comando):

    python3 -m cyberwatch import --db demo.sqlite fixtures/auth-demo.jsonl
    python3 -m cyberwatch panel --db demo.sqlite

Abra **Tráfego HTTP** e selecione `GET /analytics`. As três escalas compartilham o mesmo eixo UTC: volume por minuto, latência p95 em ms e erros 5xx em %. O tracejado no volume indica a mediana de referência e o losango marca um alerta. Clique no gráfico ou use **Janela (UTC)** para comparar 10h04 (pico sem degradação) com 10h05 (sobrecarga). O filtro de rota também permite ver `GET /sales`.

A aba usa os mesmos arquivos sintéticos e a mesma regra do CLI, sem gravar as métricas no SQLite. Apenas as notas de revisão, a classificação e sua referência de evidência são persistidas. Tkinter continua sendo a única dependência gráfica; não há conexão com a API. A janela carrega os dados na abertura.


### Triagem de sobrecarga

Selecione 10h05 em GET /analytics. A linha de comparação traz a janela anterior de 10h04: volume alto, mas sem degradação. Classifique como **Revisado** ou **Falso positivo**, escreva uma nota fictícia de 1 a 500 caracteres e salve. Exemplo: “A rota ficou lenta e os erros aumentaram. A causa não foi identificada”. Reabra a janela e selecione 10h05 novamente com o mesmo arquivo SQLite para ver a nota.

Não é possível revisar uma janela que não gerou alerta. A nota é vinculada à evidência exata, sem reaproveitar automaticamente uma classificação se os valores do alerta mudarem. O banco mantém apenas a última nota para aquela evidência. Um alerta sinaliza sobrecarga para investigação, não confirma um incidente ou sua causa.

### Exportar a triagem

Em **Tráfego HTTP**, selecione `GET /analytics` às 10:05 UTC, classifique o alerta e salve uma nota. Clique em **Exportar relatório** e escolha um novo arquivo `.md`. Ele inclui o horário em UTC, a janela anterior da mesma rota, as métricas, os sinais que motivaram o alerta e a nota salva. Alterações não salvas não entram. O relatório permanece local, não substitui arquivos existentes e não atribui a sobrecarga a um ataque.

### Praticar no Modo desafio

Abra **Modo desafio**, escolha um dos quatro cenários fictícios e compare volume, latência p95 e erros 5xx. Responda para revelar a interpretação esperada, o que a regra sinalizou e a explicação. Os exemplos incluem um pico saudável, sobrecarga detectada, falso alarme e degradação que a regra de sobrecarga não sinaliza. Não há envio de requisições, alteração no SQLite ou ação sobre alertas.

#### Replay das janelas

No **Modo desafio**, clique em **Reproduzir** para partir da primeira janela do cenário. Cada segundo avança um minuto fictício. **Pausar** congela o gráfico; **Avançar 1 minuto** revela apenas a próxima janela e deixa a reprodução pausada. Até chegar ao minuto-alvo, a resposta fica desativada. Trocar de cenário reinicia o exercício; sair da aba pausa. O replay usa apenas métricas já disponíveis no cenário: não é o laboratório de requisições HTTP.
