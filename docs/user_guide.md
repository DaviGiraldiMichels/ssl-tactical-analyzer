# Guia Prático de Uso — Equipe de Robótica UDESC

Este guia descreve o fluxo de trabalho completo para gravar partidas no simulador ou campo real, analisar o comportamento tático no Dashboard Web, exportar relatórios/datasets e validar estratégias.

---

## 1. Fluxo Completo de Trabalho

```mermaid
flowchart LR
    A["1. Gravar Partida<br/>(src.recorder)"] --> B["2. Analisar no Dashboard<br/>(src.web.server)"]
    B --> C["3. Exportar PDF / Dataset<br/>(Botões ou src.cli)"]
    C --> D["4. Comparar Estratégias A/B<br/>(Comparador ou --compare)"]
```

---

## 2. Gravando uma Partida ao Vivo

Com o `grSim` ou o `SSL-Vision` + `SSL-Game-Controller` ativos na rede local:

```bash
python3 -m src.recorder --output data/raw/treino_estrategia_v2.log.gz
```

- Os endereços multicast padrão escutam Visão (`224.5.23.2:10020`) e Árbitro (`224.5.23.1:10003`) e podem ser customizados via flags `--vision-ip`, `--vision-port`, `--ref-ip`, `--ref-port`.
- Ao encerrar o jogo, pressione **`Ctrl + C`** para finalizar a gravação e salvar o arquivo compactado.

---

## 3. Usando o Dashboard Web e Player 2D

Inicie o servidor:
```bash
python3 -m src.web.server
```
Abra **`http://localhost:8080`** no navegador.

### Controles do Player 2D
- **Seleção de Partida:** escolha qualquer arquivo `.log` / `.log.gz` de `data/raw/` ou `data/sample_matches/`.
- **Reprodução:** *Play/Pause*, avanço/retrocesso de `±1s`, barra de progresso e velocidades `0.5x`, `1x`, `2x` e `4x`.
- **Camadas Visuais sobre o Campo:**
  - `🕸️ Rede de Passes`: exibe o grafo de conexões entre robôs (selecione Time Amarelo ou Azul).
  - `📐 Bloco & Formação`: desenha o polígono *Convex Hull* de cada equipe, o centroide coletivo e as medidas instantâneas de área ($\text{m}^2$), largura (`L`) e profundidade (`P`).
  - `🗺️ Pitch Control`: projeta o mapa de domínio territorial em tempo real (Amarelo vs Azul) e exibe a porcentagem instantânea no topo do campo.
  - `🔥 Mapa de Calor`: exibe a densidade espacial de ocupação (somente em estados ativos de jogo) para a bola, equipe inteira ou robô específico, com ajuste de **Opacidade** e **Realce**.

### Linha do Tempo Vertical e Painel de KPIs
- Use os botões de filtro (`Todos`, `⚽ Chutes`, `🧤 Defesas`, `🎯 Passes`, `🛡️ Desarmes`, `⚡ Transições`) e clique em **`▶ Pular`** em qualquer lance para ir direto ao instante do vídeo 2D.
- Na coluna direita, consulte os cards de KPIs (Posse, Passes, xG, Defesa, Cinemática, Geometria do Bloco, Transições & Pressão), o **Radar Tático Comparativo** e a tabela individual por robô.

### Exportação e Comparação pelo Navegador
- **`📄 Exportar PDF`**: baixa o relatório executivo de 2 páginas com tabelas de KPIs, seção de Pitch Control/Transições, desempenho por robô e principais eventos.
- **`📦 Dataset (ZIP)`**: baixa um arquivo `.zip` contendo `frames.csv`, `robots.csv`, `events.csv` e `summary.json` para análises em Python/Notebooks ou treino/avaliação de modelos de RL.
- **`⚖️ Comparar Partidas`**: alterna para o modo Comparador Multi-Partidas, permitindo escolher **Partida A (Base)** vs **Partida B (Alvo)** e o time em foco (`🟡 Amarelo` ou `🔵 Azul`) para inspecionar deltas ($\Delta$) e gráficos de barras comparativos.

---

## 4. Comandos Úteis via Terminal (`src.cli`)

```bash
# Gerar relatório HTML + PDF + PNG do campo em output/
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --output-dir output/

# Especificar caminho customizado para o PDF
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --pdf output/meu_relatorio.pdf

# Exportar dataset estruturado diretamente para data/processed/
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --export-dataset

# Comparar duas versões de estratégia da equipe pelo terminal
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --compare data/raw/partida_teste_estrategia.log.gz --compare-team blue
```

---

## 5. Verificação de Integridade e Benchmarks

```bash
# Rodar todos os testes automatizados
python3 -m unittest discover tests -v

# Rodar suíte de benchmark de throughput e validação Ground Truth
python3 -m scripts.run_benchmarks
```
