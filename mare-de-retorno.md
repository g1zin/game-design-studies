# Maré de Retorno

**GDD v0.1 · Conceito e planejamento do primeiro protótipo · 25/11/2026**  
**Título provisório · Game design de Guilherme Alves**

## 1. O jogo

Um robozinho cuidador desperta numa praia de Vila Velha depois de passar anos à deriva. Os humanos desapareceram e o litoral acumulou lixo e poluição. Enquanto limpa a costa, o robô encontra vestígios da cidade e cria condições para que animais e vida marinha voltem a ocupar aquele lugar.

A ação que o jogador repete é cuidar de um trecho da costa. A recompensa é ver aquele mesmo lugar mudar e descobrir algo sobre quem viveu ali.

## 2. Pilares de design

| Pilar | Consequência na experiência |
| --- | --- |
| Cuidar do litoral | Cada ação de limpeza tem efeito visível em um trecho específico. |
| Explorar uma cidade reconhecível | A geografia, os vestígios urbanos e as memórias dão identidade capixaba ao cenário. |
| Melhorar o robô para chegar mais longe | Um módulo permite interagir com um obstáculo que o jogador já viu. |
| Mostrar a volta da vida | Som, movimento e animais tornam perceptível o efeito da recuperação. |

## 3. Loop de jogo proposto

1. **Explorar.** Encontrar um trecho poluído, um caminho bloqueado ou um vestígio da cidade.
2. **Entender.** Observar a origem do bloqueio e identificar o que a ferramenta consegue remover.
3. **Limpar.** Usar a ferramenta, coletar os resíduos e resolver um puzzle ligado à contaminação.
4. **Aprender e avançar.** Recuperar um componente ou uma memória, aplicar a melhoria e acessar outro trecho.
5. **Ver o resultado.** Voltar a olhar a mesma área e perceber o ambiente mais limpo e os primeiros sinais de vida.

Para o primeiro teste, a limpeza precisa ter leitura imediata, com som, animação e mudança no cenário. A memória local é a oportunidade de mostrar por que aquele lugar importa para o robô e para quem jogou.

## 4. Primeiro protótipo proposto

**Pergunta do teste.** Limpar um trecho, ganhar uma capacidade e ver a vida voltar dá vontade de explorar a próxima área?

**Formato.** Uma praia pequena inspirada em Vila Velha, com uma estrutura marcante visível ao fundo. Uma sessão de aproximadamente 10 minutos é uma meta de teste. A sugestão é usar Unity caso esse continue sendo o motor preferido.

**Rota de exemplo.**

1. O robô acorda perto de um acesso à praia e aprende a operar a ferramenta junto de resíduos leves.
2. O caminho leva a um trecho com resíduos pesados. Um componente recuperado na área libera a capacidade de removê-los.
3. O jogador retorna a um ponto que viu antes, remove o bloqueio e limpa o último acúmulo junto à água.
4. O trecho muda de aparência e som. Surgem sinais de vida, como pequenos peixes ou caranguejos, e o jogador encontra uma memória curta associada àquele lugar.

Os três problemas conectados são o lixo no acesso, o resíduo pesado que bloqueia o caminho e o último acúmulo na margem. A ferramenta inicial pode ser uma garra com melhoria de força ou um aspirador com melhoria de capacidade, conforme o teste de interação. O jogador precisa conseguir perceber qual é o obstáculo, o que mudou no robô e por que a área se recuperou.

**Arte e narrativa.** Para o teste, usar uma silhueta simples de robô, uma estrutura costeira, um fragmento de memória e dois momentos visuais do cenário, antes e depois. A escolha do ponto de referência, a aparência final do robô e a mídia da memória ficam para a pré-produção.

**Escopo da primeira build.** Uma rota, uma ferramenta, uma melhoria, um puzzle ambiental, um fragmento de memória e um retorno de fauna. Nado, outras regiões, repertório de ferramentas e progressão longa ficam no backlog.

**Critérios de validação.**

- Outra pessoa encontra a primeira ação de limpeza e consegue completar o percurso com os sinais do jogo.
- Identifica um bloqueio antes do upgrade e usa a melhoria para passar por ele.
- Percebe o antes e o depois, reconhece o retorno da vida e consegue explicar qual ação provocou a mudança.
- O ciclo tem começo, final claro e pode ser reiniciado para uma nova rodada de teste.



## English summary

A caretaker robot wakes up on the coast of Vila Velha. A proposed ten-minute test asks whether restoring a beach makes players curious enough to continue exploring. A heavy obstruction is visible before the player earns the upgrade to remove it. Coming back reveals the impact of the upgrade through changes in the soundscape and the return of marine life.
