# Verificação por fase

## Fase 0

Na raiz, com Python 3.12 ou posterior:

    python -m cyberwatch doctor
    python -m cyberwatch doctor --json
    python -m unittest discover -s tests -v

Conferir: documentação/estrutura presentes; compatibilidade Python/SQLite verificada em memória; CLI funciona em processo separado e retorna código 2 para subcomando inexistente; amostra sintética completa, com IDs únicos e campos válidos; rodar doctor não cria arquivo no diretório atual. O workflow está preparado para Ubuntu e Windows; só informe resultados da CI após rodar num repositório.

Resultado da entrega inicial: 10 testes passaram em Linux com Python 3.12 e 3.13. A configuração do GitHub Actions inclui os dois intérpretes em Ubuntu e Windows; consulte a execução de Actions para o resultado remoto.

## Fase 1

Na raiz, em um banco de demonstração novo:

    python -m cyberwatch import --db demo.sqlite fixtures/auth-demo.jsonl
    python -m cyberwatch import --db demo.sqlite fixtures/auth-demo.jsonl
    python -m cyberwatch events --db demo.sqlite
    python -m unittest discover -s tests -v

Resultado esperado: 10 inseridas na primeira importação, 10 repetidas na segunda e 10 registros listados. Conferir também que erros por linha não incluem dados crus, que o comando de listagem não cria bancos e que conflitos não sobrescrevem eventos.

### Verificações da importação

Fase 1: importar fixtures/auth-demo.jsonl para um SQLite temporário e listar eventos, confirmar 10 inseridas na primeira vez, 10 repetidas na segunda e nenhum crescimento; testar JSON malformado, chave duplicada, excesso de tamanho, timestamp inválido, schema errado, caracteres proibidos, conflito de ID, leitura interrompida e SQL parametrizado. Verificar preservação de dados após rollback.

## Fase 2

Em uma pasta com banco novo, rode a importação da Fase 1 e:

    python -m cyberwatch detect --db demo.sqlite
    python -m cyberwatch alerts --db demo.sqlite
    python -m cyberwatch detect --db demo.sqlite
    python -m evaluation.run
    python -m unittest discover -s tests -v

O primeiro detect cria um alerta para evt-004; alerts informa os três IDs de evidência; o segundo detect cria zero. A suíte verifica ordem fora de sequência, limite de cinco minutos, exclusão do mesmo segundo, erro ao abrir banco ausente, isolamento por principal/fonte, transação e evidência atualizada após importação tardia sem perder status. A avaliação usa outra fixture, não altera o banco de demonstração e resulta em TP=2, FP=1, TN=3, FN=2. Consulte [critérios dos rótulos](evaluation/README.md). As duas versões de Python (3.12 e 3.13) passaram nos 33 testes locais.

## Fase 3

Importe a amostra, rode detect e abra `python -m cyberwatch panel --db demo.sqlite`. Busque evt-004, confira os IDs e horários de evt-001/002/003, tente salvar sem nota, salve com nota fictícia e reabra o painel para conferir o filtro e os campos persistidos. Busque por um ID inexistente para verificar o estado vazio.

Os testes sem tela validam a leitura sem alterações, filtros, reclassificação, tamanho da nota, inexistência de alertas e rollback. Para testar os controles reais com uma sessão gráfica:

    CYBERWATCH_GUI_TEST=1 python3 -m unittest discover -s tests -p test_panel.py -v

No PowerShell:

    $env:CYBERWATCH_GUI_TEST = '1'
    py -3 -m unittest discover -s tests -p test_panel.py -v
    Remove-Item Env:CYBERWATCH_GUI_TEST

No GitHub Actions, os testes da interface são executados no Ubuntu com um display virtual. Os testes de lógica e persistência rodam também no Windows.

## Fase 4: validar o pacote

1. Extraia o ZIP em pasta nova; não use o banco da pasta de desenvolvimento.
2. Rode `python -m cyberwatch doctor`, `python -m unittest discover -s tests -v` e `python -m evaluation.run`.
3. Repita importação, detecção e revisão conforme [DEMO.md](DEMO.md). Resultado: 10 eventos, 10 duplicatas na segunda importação, um alerta para evt-004, zero novos na segunda detecção.
4. O ZIP de código deve conter só arquivos versionados: nada de .git, credenciais, .env, banco SQLite, cache ou gravação privada. As únicas entradas de autenticação são fixtures fictícias. O SQLite da demo só é criado quando você roda a importação.
5. Consulte o GitHub Actions para verificar o commit entregue. Na validação local sem tela, 40 testes são executados e 2 gráficos optativos são pulados. No Ubuntu CI, os 2 gráficos são exercitados com display virtual; no Windows CI, a interface não é aberta.

## Checklist antes de cada commit

- [ ] Mudança pertence à fase e ao contrato acordado.
- [ ] Comando público e testes da fase executados; resultados anotados.
- [ ] Estrutura preservada e diff revisado: sem arquivos temporários ou segredos.
- [ ] Documentação PT/EN, handoff e limitações atualizados.
- [ ] Nenhum recurso de rede ou ação automática no aplicativo.

## Aba Tráfego HTTP

Compare no painel 10h04 (pico sem degradação) com 10h05 (sobrecarga) e altere a rota para GET /sales. Os testes sem tela conferem as séries, a linha de referência e as evidências. A variável CYBERWATCH_GUI_TEST=1 habilita o teste da aba e dos controles reais, conforme a seção da Fase 3.

## Laboratório HTTP

Na aba Laboratório HTTP, faça POST Venda fictícia (201), POST Sem valor (400) e GET Indicadores (200). A consulta deve mostrar uma venda, 2490 centavos e o painel deve contar um 4xx e nenhum 5xx. Limpar sessão reinicia dados e servidor. A suíte testa requisições reais em loopback e o isolamento; o passo gráfico do Ubuntu também testa botões, seleção e gráfico.

### Rodada automática

Escolha 3 em 6 s: a primeira leitura ocorre após 2 s, o gráfico ganha três pontos e a rodada para sozinha. Escolha 4 em 4 s e clique em Parar após a primeira: não há próximos envios. Regras de limite, temporização e cancelamento são testadas sem esperar a duração inteira, e a suíte gráfica valida o primeiro GET pelo controle real do painel.

## Triagem HTTP

Selecione 10h05 em GET /analytics, compare com 10h04, registre uma nota e reabra a janela com o mesmo SQLite. O teste de interface valida comparação, persistência e preservação do texto ao redesenhar; os testes sem tela verificam nota obrigatória, evidência exata e isolamento da revisão de login.

### Exportação HTTP e modo desafio

- Confira que a exportação fica desativada até salvar a revisão HTTP. Exporte e verifique a janela anterior, as métricas e a nota no Markdown.
- Edite a nota sem salvar: a exportação deve orientar a salvá-la primeiro. Cancele o diálogo ou indique um arquivo existente: nenhum arquivo deve ser substituído.
- No **Modo desafio**, verifique que o gabarito só aparece depois da resposta e some ao trocar o cenário. O falso alarme e a degradação sem alerta comparam a avaliação esperada com a decisão da regra.

- No **Modo desafio**, use **Reproduzir**, **Pausar** e **Avançar 1 minuto**: confira que não aparecem amostras futuras, que a pausa congela o gráfico e que os botões de resposta são liberados só no minuto-alvo. Troque de cenário ou feche o painel durante a reprodução e confira que o temporizador anterior foi cancelado.

## Fila de incidentes

- `test_incidents.py`: abertura manual ligada a alerta existente, deduplicação,
  notas obrigatórias, histórico, transições, fronteira exata do SLA e estado
  preservado após nova detecção. Não usa rede nem logs reais.
- `test_panel.py`: com `CYBERWATCH_GUI_TEST=1`, abre um chamado a partir da
  seleção no painel, registra triagem e falso positivo e relê o histórico
  após reabrir a interface.

## 1. Caso investigável

`test_soc_case.py` valida que a amostra cruza a evidência de autenticação com
dois acessos fictícios da mesma conta e origem. Exclui outra identidade, origem
e o limite superior de dez minutos. Não inventa evidências para outros alertas.
O teste Tk abre a linha do tempo pelo chamado e confere os seis registros.

## 2. Indicadores da fila

`test_incident_metrics.py` verifica fila vazia, fronteira do prazo e fechamento
no prazo como proporção dos chamados encerrados. A mediana mede, para cada
chamado com triagem, o intervalo entre a abertura e a primeira triagem.
Reclassificações posteriores não mudam esse primeiro horário. O teste Tk
também verifica as contagens e o percentual depois de encerrar um chamado.

## 3. Demo reproduzível no README

Execute os comandos da demo com um banco novo. Primeiro devem entrar 10
eventos e 1 alerta. O fluxo do painel usa a mesma amostra do teste gráfico,
incluindo o fechamento do chamado, a linha do tempo e o indicador de SLA.
