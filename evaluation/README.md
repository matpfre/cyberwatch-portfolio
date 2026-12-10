# Amostra de avaliação sintética (Fase 2)

A unidade é o cenário, representado por um único sucesso e um principal fictício exclusivo. O rótulo positivo indica que o **contexto da história fictícia** merece investigação, não que a regra deveria disparar ou que há um incidente confirmado. Os rótulos foram definidos antes de rodar esta amostra e não alteraram a regra, que já estava estabelecida no planejamento. A amostra não é a usada na demonstração.

| Cenário | Rótulo | Contexto fictício |
| --- | --- | --- |
| A | Positivo | Acesso não reconhecido e sequência curta de erros. |
| B | Negativo | Pessoa legítima errou a credencial e depois lembrou. |
| C | Positivo | Acesso não reconhecido com falhas distribuídas entre fontes. |
| D | Negativo | Duas digitações incorretas antes de uma entrada legítima. |
| E | Positivo | Acesso não reconhecido após falhas concentradas. |
| F | Negativo | Acesso legítimo sem falhas. |
| G | Positivo | Acesso não reconhecido, com falhas fora da janela. |
| H | Negativo | Usuário legítimo migrou de dispositivo e conseguiu acessar. |

Rode `python -m evaluation.run` na raiz. Os casos positivos não são verificáveis pelos campos do log isoladamente: A e B podem ter o mesmo padrão; C e G expõem lacunas esperadas. A regra não identifica o responsável e a precisão ou revocação não se generalizam para produção. Uma métrica sem denominador aparece como `null` (não se aplica).
