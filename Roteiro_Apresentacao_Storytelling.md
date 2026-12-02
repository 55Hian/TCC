# Roteiro de Apresentação com Storytelling — Inventário 2.0
**Apresentadores:** Henrique Souza Uchida e Hian Araujo Damaceno  
**Orientador:** Prof. André Ribeiro — Engenharia de Computação (Centro Universitário Senac)  
**Duração-alvo:** ~9 minutos e 30 segundos *(13 slides úteis após apagar o Slide 1 de instruções)*  
**Deck correspondente:** `Modelo_Slides_XIV_Semana_das_Engenharias.pptx`

---

## Slide 2 e 3 — Capa e Identificação *(00:00 – 00:35 · 35 s · Henrique & Hian)*
> **Objetivo:** Quebrar o gelo, apresentar a dupla e puxar o gancho emocional do vídeo sem entrar em jargão técnico.

- **Henrique:** "Boa noite, banca examinadora, professor André e a todos presentes! Eu sou o Henrique Souza Uchida..."
- **Hian:** "...e eu sou o Hian Araujo Damaceno, formandos de Engenharia de Computação aqui do Centro Universitário Senac."
- **Henrique:** "Antes de falarmos de algoritmos, sensores ou arquitetura, queremos levar vocês por 45 segundos para uma cena que acontece toda madrugada em condomínios aqui mesmo em São Paulo. Pode soltar o vídeo."

---

## Slide 4 — Elevator Pitch · Vídeo Embutido *(00:35 – 01:20 · 45 s · Vídeo `ELEVATOR_PITCH_V3.mp4`)*
> **Objetivo:** Prender a atenção da banca com narrativa visual (gancho das 3h da manhã → dor → virada → prova).

- *(Deixar o vídeo rodar completo em silêncio — clicar no vídeo ou apertar Espaço.)*
- **Hian (entrando imediatamente no gancho final do vídeo):** "‘O estoque muda. Você tem a prova.’ Essa frase não é um roteiro de ficção — é a resposta para um prejuízo bilionário que está nas notícias do Brasil hoje."

---

## Slide 5 — O Problema Real no Brasil *(01:20 – 02:20 · 1 min · Hian)*
> **Objetivo:** Provar relevância real usando dados brasileiros recentes (ABRAPPE/KPMG, G1 SP, R7/APAS, ABRAS).

- **Hian:** "Olha o tamanho dessa dor no Brasil: segundo a **ABRAPPE em parceria com a KPMG**, o varejo brasileiro perdeu **42,1 bilhões de reais em 2025** — um salto de 15,3% em relação a 2024. Na prática, é **1 real perdido a cada 61 reais vendidos**."
- **Hian:** "Quando olhamos para o boom dos **mercadinhos autônomos em condomínios**, o cenário é ainda mais crítico: o setor já registrou perdas de **até 6%**, levando unidades a fechar as portas. E agora em **novembro de 2026**, o **G1 São Paulo** noticiou uma única rede registrando **20 furtos por mês** — muitos cometidos pelos próprios moradores escondendo produtos ou simulando o pagamento no totem."
- **Hian:** "E a **ABRAS** confirma o núcleo do problema: cerca de **70% das perdas** nascem de falhas no controle de inventário. A pergunta de engenharia que guiou nosso TCC foi: *por que o mercado ainda não resolveu isso de forma acessível?*"

---

## Slide 6 — Por que Fusão Multimodal? (Solução Simples) *(02:20 – 03:15 · 55 s · Henrique)*
> **Objetivo:** Explicar a solução de forma intuitiva (sem jargão) usando a tabela comparativa justa + verbalizar o **Objetivo Geral**.

- **Henrique:** "A tabela aqui mostra por que as soluções isoladas travam. Se você usa **só câmera**, a visão computacional perde detecção assim que a mão tampa o produto e confunde itens empilhados. Se você usa **RFID**, resolve a oclusão, mas paga uma etiqueta em cada unidade comercializada — o que inviabiliza itens baratos — e ainda fica sem prova visual de quem retirou."
- **Henrique:** "Foi daí que nasceu o **objetivo geral do nosso trabalho**: projetar, implementar e validar um sistema autônomo de baixo custo que **funde visão computacional com pesagem física em borda**."
- **Henrique:** "Na coluna verde do **Inventário 2.0**, os sensores se complementam: a **visão** identifica o produto, a **balança** registra 100% das movimentações mesmo sob oclusão e calcula múltiplas unidades pelo peso, e tudo roda **100% local**, com **zero custo de etiqueta** e gerando evidência em vídeo sob a LGPD."

---

## Slide 7 — Como Funciona em 4 Camadas *(03:15 – 04:00 · 45 s · Henrique)*
> **Objetivo:** Fazer a transição gradual da ideia de negócio para a engenharia do sistema.

- **Henrique:** "Entrando agora na arquitetura técnica, organizamos o sistema em **4 camadas modulares**, rodando 100% em rede local (*Edge Computing*), sem depender de nuvem."
- **Henrique (acompanhando da esquerda para a direita no diagrama):**
  1. "Na **Camada 1**, temos a borda física: ESP32 com módulo HX711 na célula de 5 kg, ESP32-CAM transmitindo a gôndola e uma câmera USB monitorando o ambiente."
  2. "Na **Camada 2**, o motor de IA une **YOLO12n**, **MediaPipe**, **BlazeFace** e a correlação causal multiunidade."
  3. "Na **Camada 3**, a API **FastAPI** centraliza o relógio em **UTC** — eliminando qualquer deriva temporal entre sensores — e persiste tudo no **PostgreSQL**."
  4. "E na **Camada 4**, o painel web entrega os indicadores de eficiência e o modal de auditoria."

---

## Slide 8 — Integração Open-Source: LabelMe no Sistema *(04:00 – 04:50 · 50 s · Hian)*
> **Objetivo:** Destacar o diferencial de usabilidade e engenharia de software (integração direta de ferramenta open-source ao painel).

- **Hian:** "Um gargalo comum em projetos de visão computacional é o modelo ficar 'engessado' nos produtos do laboratório. Para resolver isso, integramos a ferramenta open-source **LabelMe** diretamente dentro da nossa interface web."
- **Hian (apontando da esquerda para a direita):** "Na nossa tela de Treinamento, o operador segue três passos guiados: captura os frames da câmera, clica em **Abrir LabelMe** — que abre exatamente essa tela à direita onde rotulamos caixas de creme de leite, gelatina, chá e a própria mão — e clica em **Treinar**."
- **Hian:** "Por baixo dos panos, nosso backend lê os arquivos **JSON** do LabelMe, normaliza as coordenadas automaticamente para o formato **.txt** e gera o `data.yaml` do YOLO. Ou seja: o sistema permite incorporar novos produtos **sem editar uma linha de código**."

---

## Slide 9 — Engenharia na Prática: Evolução do Hardware *(04:50 – 05:50 · 1 min · Henrique)*
> **Objetivo:** Mostrar maturidade experimental real (erro encontrado em bancada, diagnóstico físico e correção).

- **Henrique:** "Na bancada física — que vocês veem na foto à esquerda — tivemos nosso maior aprendizado de engenharia. Começamos com um arranjo de **4 células de 50 kg**, totalizando **200 kg**."
- **Henrique (apontando para a tabela comparativa):** "Olhem a segunda linha da tabela: um produto leve de **20 gramas** representa apenas **0,01% do fundo de escala** em 200 kg. O sinal ficava enterrado no ruído térmico, na fluência mecânica (*creep*) e na interferência eletromagnética do rádio Wi-Fi do ESP32 — oscilando de **−25 g a +40 g** com a prateleira parada."
- **Henrique:** "Ao migrar para a **célula tipo barra de 5 kg**, os mesmos 20 g passaram a representar **0,40% do fundo de escala — 40 vezes mais sinal**. A oscilação em repouso caiu para **±0,1 g**, tivemos **zero falsos positivos** acima de 10 g, calibração persistida em **SPIFFS** e envio à API em **~55 ms** após janela de estabilização de 2 segundos."

---

## Slide 10 — Resultados: Visão Computacional (Benchmark YOLO) *(05:50 – 06:45 · 55 s · Hian)*
> **Objetivo:** Mostrar rigor científico na escolha do modelo de IA com tabela + gráfico.

- **Hian:** "Na camada visual, não escolhemos um modelo por palpite: executamos um **benchmark controlado** com 4 arquiteturas YOLO no mesmo dataset (76 imagens de treino e 19 de validação, 50 épocas, 640 pixels, GTX 1650)."
- **Hian (apontando para a linha verde da tabela e o destaque no gráfico):** "O **YOLO12n** foi o escolhido porque entregou o **maior Recall do teste (95,91%)** — minimizando falsos negativos — e o **maior mAP@50-95 (86,33%)**, garantindo o melhor enquadramento das caixas, com tempo de treino **5 vezes menor** que o YOLO26m."
- **Hian:** "Para detectar o contato da mão sem perder pegadas laterais, combinamos os **21 landmarks do MediaPipe** com um **fallback automático** para a classe `'mao'` do próprio YOLO12n."

---

## Slide 11 — Prova Viva: Sistema Real em Operação *(06:45 – 07:45 · 1 min · Henrique)*
> **Objetivo:** Provar que o sistema funciona de ponta a ponta com evidências reais e fechar o arco do vídeo de abertura.

- **Henrique:** "E aqui está o sistema funcionando de verdade. À esquerda, nossa **Tabela Fato**, estruturada com a **balança como verdade em solo (ground-truth)**. Notem que ela registra tanto **Entradas** quanto **Saídas**, o peso exato, o **Código EAN**, retiradas múltiplas — como aquela de **−6 unidades** — e a taxa de eficiência."
- **Henrique (apontando para a direita):** "Para toda variação física da balança — mesmo que a mão tampe 100% da embalagem — o sistema gera automaticamente esse **clipe mesclado em H.264 de 20 segundos** (10 s antes e 10 s depois), combinando lado a lado a câmera ambiente com recorte facial **BlazeFace** e a câmera da gôndola com inferência **YOLO12n**."
- **Henrique:** "Reforçando a conformidade com a **LGPD**: todo processamento é local, o buffer circular expira automaticamente e o recorte facial serve apenas como evidência visual de auditoria, sem reconhecimento biométrico nominal."

---

## Slide 12 — Casos de Uso & Impacto T.B.L. *(07:45 – 08:40 · 55 s · Hian)*
> **Objetivo:** Mostrar amplitude comercial real e aderência ao Tripé da Sustentabilidade.

- **Hian:** "Como o catálogo é parametrizado por peso unitário e Código EAN, a mesma arquitetura se adapta direto a três segmentos de alto valor: **mercadinhos autônomos** no combate a furtos, **almoxarifados industriais** para controlar retiradas múltiplas de **EPIs** sem planilhas, e **farmácias hospitalares e dark stores** para rastreabilidade não intrusiva."
- **Hian:** "Na tabela abaixo, fechamos a validação pelo **Tripé da Sustentabilidade**: no pilar **Econômico**, eliminamos o custo recorrente de RFID usando software 100% open-source; no **Social**, democratizamos a tecnologia para PMEs e tiramos operadores de contagens repetitivas sob a Indústria 5.0; e no **Ambiental**, reduzimos consumo energético com processamento em borda e combatemos o desperdício de perecíveis."

---

## Slide 13 e 14 — Conclusões & Encerramento *(08:40 – 09:30 · 50 s · Henrique & Hian)*
> **Objetivo:** Consolidar a entrega do objetivo, mostrar visão de engenharia para o futuro e abrir para perguntas.

- **Henrique:** "Concluímos que o objetivo do trabalho foi integralmente atingido: demonstramos que a confiabilidade no monitoramento autônomo nasce da orquestração entre verdade física, percepção visual em borda e evidência auditável."
- **Hian:** "Com transparência experimental, já deixamos mapeados os próximos passos: uma bandeja mecânica em configuração **'Z'** para eliminar erros de excentricidade na barra, a baixa automática de saldo em estoque e a integração via API REST com sistemas ERP e WMS."
- **Henrique:** "Agradecemos ao nosso orientador, professor André Ribeiro, ao Centro Universitário Senac e à banca examinadora. Ficamos à disposição para perguntas!"
