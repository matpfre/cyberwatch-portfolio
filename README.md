# CyberWatch

Laboratório de segurança defensiva em **Python, SQLite e Tkinter**. Com dados fictícios, o CyberWatch mostra como transformar métricas e eventos em alertas explicáveis, investigar evidências e registrar uma decisão humana. [English](README.en.md).

**MVP de portfólio.** Não monitora sistemas reais, não confirma ataques e não executa respostas automáticas.

| Aba | O que você pode demonstrar |
| --- | --- |
| Alertas e revisão / Eventos | Importação de eventos de login, detecção por regra e triagem manual no SQLite. |
| Fila de incidentes | Abertura de chamados, linha do tempo, histórico e indicadores de SLA. |
| Tráfego HTTP | Comparação de volume, latência e erros; exportação de uma revisão para Markdown. |
| Modo desafio | Quatro cenários fictícios com replay, pausa, avanço manual e gabarito. |
| Laboratório HTTP | API de demonstração isolada no próprio computador, com limites de quantidade e frequência. |

**Comece por aqui:** [demo SOC em 90 segundos](#demo-soc-em-90-segundos).

## Executar no terminal

Use **Python 3.12 ou posterior**. Para rodar da pasta do projeto não é
necessário instalar bibliotecas com `pip` nem instalar SQLite separadamente.
Rode os comandos na pasta que contém este README. Se já baixou ou clonou o
projeto, entre nela e pule o `git clone`.

### Ubuntu 24.04 LTS ou Debian 13

```bash
sudo apt update
sudo apt install git python3 python3-tk

git clone https://github.com/matpfre/cyberwatch-portfolio.git cyberwatch
cd cyberwatch
python3 --version
python3 -m tkinter
```

O último comando abre uma janela de teste. Feche-a antes de continuar.
Se `python3 --version` mostrar uma versão anterior a 3.12, o pacote padrão
da sua versão do sistema (por exemplo, Debian 12) não é suficiente.
Use uma instalação separada de Python 3.12+ com Tkinter, sem substituir
o Python usado pelo sistema.

### Windows PowerShell

Instale [Python 3.12+ para Windows](https://www.python.org/downloads/windows/)
com suporte a Tcl/Tk e o [Git para Windows](https://git-scm.com/install/windows).
Abra uma nova janela do **PowerShell** depois da instalação.

```powershell
git clone https://github.com/matpfre/cyberwatch-portfolio.git cyberwatch
Set-Location .\cyberwatch
py -3 --version
py -3 -m tkinter
```

Feche a janela de teste do Tkinter. Se `py` não for reconhecido, use `python`
nos comandos do Windows **somente depois** de conferir que `python --version`
mostra 3.12 ou posterior.

## Demo SOC em 90 segundos

Execute o bloco do seu sistema **na raiz do projeto**. Escolha um banco novo
para reproduzir as contagens abaixo; se `demo-soc.sqlite` já existir, use o
mesmo nome novo em todos os comandos. Nenhuma exclusão é necessária.

**Ubuntu/Debian:**

```bash
python3 -m cyberwatch doctor
python3 -m cyberwatch import --db demo-soc.sqlite fixtures/auth-demo.jsonl
python3 -m cyberwatch detect --db demo-soc.sqlite
python3 -m cyberwatch alerts --db demo-soc.sqlite
python3 -m cyberwatch panel --db demo-soc.sqlite
```

**Windows PowerShell:**

```powershell
py -3 -m cyberwatch doctor
py -3 -m cyberwatch import --db demo-soc.sqlite fixtures/auth-demo.jsonl
py -3 -m cyberwatch detect --db demo-soc.sqlite
py -3 -m cyberwatch alerts --db demo-soc.sqlite
py -3 -m cyberwatch panel --db demo-soc.sqlite
```

Em um banco novo, a importação insere **10 eventos** e a detecção gera **1
alerta**, para `evt-004`. Repetir a importação não duplica os eventos.
O detector procura pelo menos três falhas da mesma conta e origem nos cinco
minutos anteriores a um sucesso. Isso indica revisão, não confirma invasão.

1. **Alerta:** em **Alertas e revisão**, selecione `evt-004` e confira as três
   falhas de login anteriores ao sucesso. Clique em **Levar à fila**.
2. **Investigação:** abra um chamado P2 com a nota “Confirmar contexto do acesso”.
   Marque **Em triagem** e abra **Ver linha do tempo**. A aba reúne os quatro
   eventos de autenticação e dois acessos a recursos. Um acesso foi negado;
   outro, a um recurso diferente, foi permitido.
3. **Decisão:** no exercício, suponha que o usuário fictício reconheceu a
   atividade. Encerre como **Falso positivo**, registre o motivo e mostre o
   histórico. Se a atividade não for reconhecida, escalone em vez de concluir
   que o alerta é falso. Veja a mediana de triagem e **1/1 no SLA** se fechar
   dentro do prazo.

Tudo roda localmente, sem contas ou registros reais. Não há ataque sendo
executado nem resposta automática. Veja o [roteiro de gravação](DEMO.md#caso-soc-do-alerta-ao-encerramento).

### Comandos opcionais de verificação

Com a amostra abaixo já importada, rode:

**Ubuntu/Debian:**

```bash
python3 -m unittest discover -s tests -v
python3 -m cyberwatch events --db demo-soc.sqlite
python3 -m evaluation.run
```

**Windows PowerShell:**

```powershell
py -3 -m unittest discover -s tests -v
py -3 -m cyberwatch events --db demo-soc.sqlite
py -3 -m evaluation.run
```

`doctor` verifica Python e SQLite sem criar um banco. O CLI também funciona
sem interface gráfica; nesse caso, pule `-m tkinter` e `cyberwatch panel`.

Um alerta sugere revisão, não confirma um incidente. A [avaliação separada](evaluation/README.md), com oito cenários fictícios, mostrou dois acertos positivos, um falso alarme, três acertos negativos e dois casos positivos não detectados (66,7% de precisão; 50% de revocação). Esses números descrevem só a amostra.

### Revisão avulsa de um alerta

1. Abra **Alertas e revisão** e selecione **evt-004**. A área de evidência lista IDs e horários das falhas.
2. Selecione **Revisado** ou **Falso positivo**, escreva uma nota fictícia de 1 a 500 caracteres e salve.
3. Reabra o painel e filtre pelo status escolhido para confirmar. A aba **Eventos** permite buscar por ID, usuário ou origem e filtrar falhas/sucessos.

A revisão fica só no SQLite. O painel não roda a detecção sozinho e mostra apenas os alertas existentes. Na revisão do alerta, a nota mais recente substitui a anterior. Na fila de incidentes, cada mudança de estado fica no histórico. Use um banco pequeno, dedicado e fictício. Se importar mais dados em outro terminal, feche e reabra o painel para ver a nova amostra.

- [Demonstração e roteiro de apresentação](DEMO.md)
- [Planejamento e contrato](PLANEJAMENTO.md)
- [Instruções de desenvolvimento e papéis](AGENTS.md)
- [Testes e critérios de aprovação](TESTES.md)
- [Exemplo sintético](fixtures/auth-demo.jsonl)

## Extensão experimental para HTTP

A extensão offline analisa janelas HTTP sintéticas inspiradas na Sales Analytics API. Consulte [HTTP_DEMO.md](HTTP_DEMO.md) para executar e entender os alertas.

## Laboratório HTTP interativo

Depois de abrir o painel, use a aba **Laboratório HTTP** para fazer uma requisição manual à API de demonstração local e observar resposta, status e latência. Veja [o roteiro do laboratório](LABORATORIO_HTTP.md). A aba **Tráfego HTTP** continua separada e usa só cenários simulados.

## Relatório e modo desafio

Na aba **Tráfego HTTP**, salve uma nota de triagem e exporte as evidências para Markdown. No **Modo desafio**, interprete gráficos de quatro cenários fictícios e só então confira o gabarito e o resultado da regra. Veja [o guia HTTP](HTTP_DEMO.md#exportar-a-triagem).

## Fila de incidentes (demonstração SOC)

Em **Alertas e revisão**, selecione um alerta de autenticação fictício e clique
em **Levar à fila**. Na aba **Fila de incidentes**, escolha uma prioridade,
escreva o motivo e clique em **Abrir chamado**. A fila usa prazos de demonstração:
P1 = 1 hora, P2 = 4 horas, P3 = 24 horas, contados da abertura. Use **Atualizar
fila** para recalcular o SLA. Chamados em atraso aparecem antes dos demais
abertos; o painel mostra a contagem de abertos e atrasados.

Registre uma nota para mover o chamado de **Aberto** para **Em triagem** e
depois resolvê-lo, escalá-lo ou marcá-lo como falso positivo. A linha do tempo
persiste no SQLite, sem alterar a classificação do alerta original. Cada
alerta tem no máximo um chamado. Escalar altera apenas o estado local,
sem notificações, ações externas ou tratamento de incidentes reais.
