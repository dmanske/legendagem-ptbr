# Perfil de clipe musical limpo

Usar este perfil por padrão em videoclipes e apresentações musicais curtas, salvo pedido diferente do usuário.

## Texto

- No fluxo interativo do Codex, a tradução é feita editorialmente pelo próprio agente com o contexto completo e o acervo final aprovado. Não delegar à Lovable por padrão.
- No perfil aprovado deste projeto, iniciar cada cue com letra maiúscula normal: `Me faça delirar`, mesmo quando o verso continuar no cue seguinte.
- Nunca converter toda a legenda ou toda a música para CAIXA ALTA.
- Não usar ponto e vírgula (`;`) no texto da legenda. Preferir vírgula ou uma reformulação curta e natural.
- No perfil aprovado para clipes, não terminar células cantadas comuns com ponto ou vírgula apenas para marcar o fim de uma frase. A ausência de pontuação terminal faz parte da apresentação musical limpa.
- Preservar a pontuação que tenha função real no sentido ou na interpretação: `?`, `!`, dois-pontos de introdução ou chamado e vírgula interna ou terminal indispensável à clareza.
- Manter texto, capitalização e pontuação idênticos nas repetições equivalentes depois que uma forma for aprovada.
- Em conteúdo misto, falas e entrevistas também começam com letra maiúscula normal; a diferença do perfil musical está no fraseado e na limpeza de vocalizações, não em usar CAIXA ALTA.
- Em clipe musical, uma linha por legenda (preferência fixa do usuário, 12/12/2026: duas linhas "parece filme"). Quando o texto não couber numa linha, criar mais legendas, cortadas na divisa da voz isolada (nova célula, respiração ou queda de energia), e nunca empilhar duas linhas. Validar com `scripts/validate_srt.py --max-lines 1`. Duas linhas só como último recurso, numa única emissão sem nenhuma divisa audível que não caiba em 42 caracteres nem condensada; nesse caso, avisar o usuário. Exemplo: em "SOS (Don't Let Me Go)", "Pois estou afundando / mais do que nunca" virou duas legendas, separadas na queda da voz em 1:59,5.
- Nunca apagar sujeito, verbo, negação, complemento ou outra informação semântica apenas para forçar uma linha ou reduzir CPS.
- Se uma tradução fiel não couber no tempo vocal, condensar de modo natural. Se ainda não couber, revisar a segmentação e a sincronização em vez de entregar uma tradução incompleta.

## Vocalizações

- Não usar símbolos musicais, nomes de falante, descrições de som ou qualquer marcação SDH. A letra cantada continua sendo o conteúdo principal da legenda e deve ser preservada.
- Omitir vocalizações isoladas sem conteúdo semântico: `oh`, `ah`, `ooh`, `uh`, `woo`, `whoa`, `hmm` e equivalentes.
- Omitir combinações como `oh yeah`, `ah yeah` e `oh no` quando funcionarem apenas como preenchimento musical.
- Não criar cue exclusivamente para essas vocalizações.
- Preservar palavras, comandos, respostas, interjeições e repetições quando tiverem significado real na letra ou na cena.
- O fato de a apresentação ser ao vivo não transforma automaticamente um ad-lib sem conteúdo em texto necessário.

## Sincronização

- Entrada e saída vêm sempre da voz isolada pelo Demucs (`scripts/align_by_vocals.py` e revisão do log), nunca dos tempos do Whisper ou do Scribe, que servem só como ponto de partida. Sem a voz isolada, não entregar.
- Iniciar na primeira sílaba da frase útil, nunca na vocalização descartada que a antecede.
- Encerrar no último som vocal da frase útil.
- Se as entradas já estiverem aprovadas e apenas os finais permanecerem longos, preservar cada início exatamente e editar somente as saídas.
- Quando piano, reverb ou acompanhamento continuarem depois da frase, não confundir a ressonância instrumental com voz. Usar o fim da última palavra no Scribe como limite de base quando o mix mascarar a saída e estender apenas uma sustentação vocal realmente confirmada.
- Não acrescentar cauda para aumentar o tempo de leitura nem encerrar antes do fim da voz para satisfazer duração máxima. Uma palavra ou nota sustentada indivisível pode ultrapassar 7,5 segundos e deve ser registrada como exceção técnica.
- Preservar as repetições da letra que forem efetivamente cantadas.
- Preferir um cue por célula cantada, ataque, retomada ou respiração real, mesmo quando a sintaxe do português continuar no cue seguinte. Não criar novos cues apenas para imitar o comprimento visual do original e nunca cortar dentro de uma palavra.
- Quando o Scribe prolongar de modo suspeito a última palavra sobre reverberação, instrumental ou até o fim da mídia, reprocessar uma janela local com contexto antes e depois do trecho. Usar o resultado localizado somente se a escuta e os timestamps confirmarem um fim vocal melhor; preservar integralmente uma nota realmente sustentada.

## Conferência final

- Verificar que todos os cues musicais comecem com letra maiúscula normal e que nenhum tenha sido convertido integralmente para CAIXA ALTA.
- Verificar que não restaram cues formados apenas por vocalizações descartáveis.
- Verificar que não restaram símbolos musicais, descrições sonoras ou outros elementos SDH.
- Comparar cada tradução com sua célula original e confirmar que nenhuma informação migrou, sumiu ou foi acrescentada.
- Confirmar todas as entradas e saídas no áudio; aprovação estrutural não substitui a escuta.
- Conferir especialmente o último cue e qualquer palavra com duração desproporcional, para garantir que a legenda desapareça no fim da voz e não acompanhe apenas a reverberação ou o instrumental.
