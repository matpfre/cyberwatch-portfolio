# AGENTS.md | Instruções para desenvolvimento

1. Leia PLANEJAMENTO.md, TESTES.md e DEMO.md; veja git status e rode o teste-base antes de editar. Preserve alterações que já estavam no checkout.
2. Entregue **uma fase por vez**. Não implemente a próxima sem aprovação. Se o contrato precisar mudar, explique o impacto e preserve compatibilidade ou documente a migração.
3. Mantenha o projeto offline e defensivo. Use apenas fixtures claramente fictícias; não peça chave, senha ou log real. Nenhuma ação em alvo externo ou em resposta a alerta. A única exceção ao modo offline é o laboratório interativo em loopback, com dados fictícios e rotas fixas; nunca exponha esse servidor nem adicione destinos configuráveis. Rodadas explícitas ficam limitadas a 60 leituras ao endpoint de demonstração, com pelo menos um segundo entre envios e parada automática.
4. Siga os testes e mantenha instruções PT/EN consistentes. Teste pelo CLI, além dos testes unitários. Não declare CI verde sem execução. Não publique, faça push, abra PR ou dê merge sem autorização para essa ação.

## Papéis de trabalho (não são agentes do aplicativo)

- **Planejamento/escopo:** define a fase e critérios de aceite; resolve ambiguidade com o usuário se mudar a entrega.
- **Implementação:** altera só arquivos necessários; mantém dependências mínimas, dados sintéticos, erros claros e resultados determinísticos.
- **Validação:** executa o baseline e as verificações da fase, incluindo entradas ruins e regressão do CLI; inspeciona o diff por segredos, ampliação de escopo e alterações não relacionadas.
- **Documentação/handoff:** registra comandos, resultado, limitações e próxima etapa; atualiza o ponto de retomada antes de concluir.

Uma única pessoa ou IA pode cumprir os papéis sequencialmente; não é necessário orquestrar chamadas a modelos. Informe ao final: fase, arquivos alterados, testes com resultado, o que não foi verificado e o próximo passo.
