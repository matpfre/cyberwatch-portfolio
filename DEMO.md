# CyberWatch | Demonstração de portfólio

**Objetivo:** mostrar como uma regra de triagem explica um alerta e como a decisão humana fica registrada. Todo dado é fictício. O CyberWatch não intercepta requisições, não acessa sistemas, não bloqueia contas e não confirma incidentes.

## Antes de gravar

Abra um terminal na raiz do projeto. Use Python 3.12 ou mais recente. Se o nome de banco abaixo já existir, escolha outro nome para todos os comandos, para garantir que a primeira contagem seja de um banco novo. Não abra bancos ou arquivos com dados reais.

| Linux Mint | PowerShell |
|---|---|
|`python3 -m cyberwatch doctor`|`py -3 -m cyberwatch doctor`|
|`python3 -m cyberwatch import --db portfolio-demo.sqlite fixtures/auth-demo.jsonl`|`py -3 -m cyberwatch import --db portfolio-demo.sqlite fixtures/auth-demo.jsonl`|
|`python3 -m cyberwatch detect --db portfolio-demo.sqlite`|`py -3 -m cyberwatch detect --db portfolio-demo.sqlite`|
|`python3 -m cyberwatch alerts --db portfolio-demo.sqlite`|`py -3 -m cyberwatch alerts --db portfolio-demo.sqlite`|
|`python3 -m cyberwatch panel --db portfolio-demo.sqlite`|`py -3 -m cyberwatch panel --db portfolio-demo.sqlite`|

## Roteiro de 60 a 90 segundos

1. **0–15 s, contexto:** “Este é o CyberWatch, um laboratório defensivo. Ele usa registros fictícios para demonstrar triagem: entender por que um evento merece revisão.”
2. **15–30 s, terminal:** Mostre os 10 eventos importados. Repita a importação para mostrar 10 repetidos e nenhuma linha nova. Rode detect: um alerta novo. Rode alerts: veja as três evidências ligadas ao sucesso evt-004. Repita detect: zero novos.
3. **30–60 s, janela:** Abra a aba Eventos, filtre Sucesso e busque evt-004. Volte aos alertas e selecione evt-004. Aponte os IDs e horários das três falhas. Selecione Falso positivo e salve a nota “Usuário fictício reconheceu o acesso”. Feche e reabra; filtre por Falso positivo para confirmar que a revisão ficou salva.
4. **60–90 s, limites:** “A regra compara a mesma conta e origem em uma janela de cinco minutos. Ela não sabe se houve invasão: alguém pode errar a senha três vezes e acertar. Em oito cenários fictícios separados tivemos dois verdadeiros positivos, um falso positivo, três verdadeiros negativos e dois falsos negativos. Não são números de produção.”

## O que apresentar no portfólio

CyberWatch é um laboratório offline em Python, SQLite e Tkinter. Importa logs de login em JSONL, evita duplicatas, sinaliza padrões com evidências e guarda classificações feitas por uma pessoa. A análise usa uma regra determinística, com testes de fronteira e avaliação fictícia separada. **Não é um serviço de proteção em produção.**

## Triagem HTTP em 60 a 90 segundos

Depois de abrir o painel com o banco fictício dos comandos acima:

1. Em **Tráfego HTTP**, escolha **GET /analytics** e a janela de **10:04 UTC**. São 230 requisições, 0,87% de erros 5xx e p95 de 125 ms: pico sem degradação.
2. Escolha **10:05 UTC**. São 240 requisições, 10% de erros 5xx e p95 de 760 ms. Compare com a janela anterior: o volume mudou pouco, mas a latência e os erros subiram. A regra sinaliza sobrecarga; ela não confirma ataque.
3. Marque **Revisado**, salve uma nota fictícia e clique em **Exportar relatório**. Abra o Markdown para mostrar a evidência, a comparação e a nota.
4. Se houver tempo, mostre **Modo desafio**: clique em **Reproduzir**, pause ou avance um minuto, e só depois envie a hipótese para ver o gabarito.

## Da triagem ao encerramento (fila SOC)

Selecione o alerta `evt-004` em **Alertas e revisão** e clique em **Levar à fila**.
Abra o chamado com P2 e uma nota fictícia; mostre o prazo UTC e a contagem de
abertos. Com o chamado selecionado, coloque **Em triagem** e depois **Falso
positivo**, com uma nota em cada mudança. Mostre no histórico por que ele foi
encerrado e feche e reabra o painel para conferir que a linha do tempo foi
preservada. A classificação do alerta original não muda.

## Caso SOC: do alerta ao encerramento

- **0–20 s:** execute os comandos da [demo no README](README.md#demo-soc-em-90-segundos).
  Mostre as 10 linhas importadas e o alerta `evt-004`.
- **20–50 s:** abra um chamado P2, leve-o à triagem e compare os seis itens na
  linha do tempo. Explique que conta, origem e janela ligam as duas fontes
  fictícias, mas não provam quem estava usando a conta.
- **50–75 s:** explique que, neste cenário, o usuário fictício reconheceu a
  atividade. Encerre como falso positivo com uma nota. Se não reconhecesse,
  escalaria para investigar, sem declarar um ataque confirmado.
- **75–90 s:** confira o histórico, a mediana até a primeira triagem e a
  proporção encerrada no SLA. Em banco novo, com um único fechamento no prazo,
  o painel mostra 100% (1/1), não uma métrica de produção.
