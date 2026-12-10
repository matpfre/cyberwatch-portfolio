# Laboratório HTTP | Usar e entender

Abra o painel existente, na raiz do projeto:

    python3 -m cyberwatch import --db demo.sqlite fixtures/auth-demo.jsonl
    python3 -m cyberwatch panel --db demo.sqlite

Se o SQLite de demonstração já existir, use apenas o segundo comando. No Windows, troque python3 por py -3.

1. Em **Laboratório HTTP**, clique em **POST · Venda fictícia**. Você envia uma requisição real ao servidor de demonstração neste computador: status 201.
2. Clique em **POST · Sem valor**: status 400, pois falta um campo. O contador de 4xx sobe sem incrementar o de 5xx. Não se trata de um ataque.
3. Clique em **GET · Indicadores**: status 200. O painel mostra uma venda fictícia de 2490 centavos. O gráfico adiciona um ponto de latência por clique.
4. Selecione qualquer linha para ver sua resposta. **Limpar sessão** descarta vendas e histórico; fechar a janela também fecha a API.
5. A aba **Tráfego HTTP** mostra os cenários separados de pico e sobrecarga, com dados fictícios. Os cliques do laboratório não são usados para confirmar ataques nem para alimentar as séries de demonstração.

O servidor só começa no primeiro clique, escuta em 127.0.0.1 numa porta temporária, aceita apenas as rotas básicas de exemplo num canal com chave descartável da sessão e não abre conexões externas. Só guarda vendas fictícias em memória. A Sales Analytics API não foi modificada e não precisa estar rodando. Não hospede esse servidor como serviço público.

## Enviar uma rodada automática

1. Escolha **Quantidade** e **Período (s)**. Por exemplo, 50 em 60 s envia cerca de uma consulta a cada 1,2 s. Para 30 em 60 s, o intervalo é de 2 s.
2. Clique em **Iniciar rodada**. O progresso e o gráfico atualizam após cada resposta. Cada envio consulta apenas `GET /analytics` da própria API fictícia local, sem gerar vendas.
3. Clique em **Parar** para cancelar envios restantes, ou aguarde a conclusão. **Limpar sessão** cancela a rodada e descarta os dados. Fechar a janela também cancela.

A quantidade vai de 1 a 60 e o período de 1 a 120 segundos, no máximo uma consulta por segundo. O intervalo é arredondado para cima e contado depois da resposta anterior, então o tempo total pode ultrapassar ligeiramente o período escolhido. Se houver erro a rodada para, sem repetir pedidos automaticamente. Sem destino editável, paralelismo ou modo contínuo.
