# Sistema de Análise de Dados e Avaliação Tática para a Competição SSL

**Projeto Institucional:** NPP3262-2022 — *Coordenação e colaboração em Sistemas Multirrobôs*  
**Instituição:** UDESC CEPLAN (Departamento de Sistemas de Informação)  
**Bolsista:** Davi Giraldi Michels (PROBIC/UDESC)  
**Orientadora:** Profa. Dra. Vivian Cremer Kalempa  

---

## ⚽ Visão Geral

Este sistema computacional foi desenvolvido para a **Small Size League (SSL)** da RoboCup. Ele ingere fluxos de dados binários serializados gerados por simuladores (*grSim*, *ssl-simulation*) e pelo sistema oficial de visão e arbitragem (*SSL-Vision* e *SSL-Game-Controller / RefBox*), realiza fusão e normalização espaço-temporal em 60 Hz e extrai métricas táticas quantitativas pós-jogo ou a partir de gravações ao vivo.

O objetivo é oferecer à equipe de robótica da UDESC diagnósticos científicos reprodutíveis para auditar e evoluir estratégias baseadas em regras (*STP*) ou **Aprendizado por Reforço (RL)** — com **Dashboard Web interativo**, **Player 2D**, **Relatórios Executivos em PDF**, **Comparador Multi-Partidas (A/B)**, **Exportação de Datasets (CSV/JSON)** e **Suíte de Validação Experimental**.

---

## 🛠️ Arquitetura do Software

```mermaid
flowchart LR
    Log[".log / .log.gz<br/>(SSL-Vision + RefBox)"] --> Reader["SSLLogReader<br/>(Binary Stream Unpacker)"]
    Live["Multicast UDP<br/>(recorder.py)"] --> Log
    Reader --> Decoder["SSLProtoDecoder<br/>(Protobuf 2010/2014 + RefBox)"]
    Decoder --> Cleaner["SSLDataCleaner<br/>(Fusão 60 Hz + Normalização)"]
    Cleaner --> Engine["Motor de Métricas Táticas (9 Módulos)"]
    Engine --> Web["Dashboard Web & Player 2D<br/>(http://localhost:8080)"]
    Engine --> PDF["Relatório Executivo PDF<br/>(ReportLab)"]
    Engine --> DS["Dataset Estruturado<br/>(CSV / JSON / ZIP)"]
    Engine --> Comp["Comparador A/B<br/>(Multi-Partidas)"]
    Engine --> Val["Validação & Benchmarks<br/>(Throughput + Ground Truth)"]
```

### Estrutura de Diretórios e Módulos

- `proto/` & `src/proto/`: Especificações Protocol Buffers oficiais da SSL (`detection`, `geometry`, `wrapper`, `referee`) compiladas para Python (`*_pb2.py`).
- `src/parser/`:
  - `binary_reader.py`: Leitor/gravador em streaming para logs binários `.log` e `.log.gz` (`SSL_LOG_FILE`).
  - `proto_decoder.py`: Deserialização de detecções (`VisionFrame`), geometria de campo (`FieldGeometry` Div A/B) e arbitragem (`RefereeState`).
  - `cleaner.py`: Fusão multicâmera, reamostragem uniforme a **60 Hz** (`MatchSnapshot`), conversão `mm -> m` e cálculo numérico de velocidades ($v_x, v_y, \omega$).
- `src/metrics/`:
  - `possession.py`: Posse individual/coletiva por raio de driblador e ângulo frontal, bolas contestadas, livres e *turnovers* por terço de campo.
  - `passing.py`: Detecção de passes completos, interceptados e incompletos, acurácia e matriz direcionada de passes entre robôs.
  - `pitch_control.py`: Superfície contínua de dominância espacial (modelo sigmoide de Spearman / Fernandez-Bornn) vetorizada com NumPy.
  - `xg.py`: *Expected Goals* (xG) geométrico e cinemático considerando ângulo de abertura das traves, distância, velocidade e bloqueio por defensores/goleiro.
  - `defense.py`: Roubos de bola diretos (*tackles*), recuperações de bola solta e defesas do goleiro na área com cálculo de gols evitados ($xG$ defendido).
  - `kinematics.py`: Distância percorrida (m), velocidade média/máxima, contagem de *sprints* ($> 2\text{ m/s}$) e posição média $(\bar{x}, \bar{y})$ por robô.
  - `heatmap.py`: Densidade espacial 2D via KDE (filtro gaussiano separável) com **filtragem estrita de jogo ativo do árbitro** (`IN_PLAY_COMMANDS`).
  - `formations.py`: Geometria coletiva via **Envoltória Convexa 2D (*Convex Hull*)** (Cadeia Monótona de Andrew + fórmula de *Shoelace*), área do bloco ($\text{m}^2$), centroide, largura, profundidade, índice de espalhamento e triângulos de apoio.
  - `transitions.py`: Transições rápidas / contra-ataques ($\ge 2.0\text{ m}$ em $\le 4.5\text{ s}$), pressão pós-perda (recuperação no campo adversário em $\le 5.0\text{ s}$), tempo médio de recuperação, intensidade de pressão ($\le 0.75\text{ m}$) e índice **PPDA**.
- `src/visualizer/`:
  - `pitch_2d.py`: Renderizador estático 2D oficial (Divisão A 12×9 m e Divisão B 9×6 m) em Matplotlib.
  - `report.py`: Sumário tabular em terminal e relatório HTML estático.
  - `report_pdf.py`: Gerador executivo de **PDF institucional** com cabeçalho UDESC/PROBIC, KPIs, seção dedicada de *Pitch Control*, Transições & Pressão, tabelas individuais e linha do tempo.
- `src/web/`:
  - `server.py` & `static/index.html`: Servidor HTTP/API e **Dashboard Web Interativo** com Player 2D em HTML5 Canvas.
- `src/dataset_exporter.py`: Exporta `frames.csv`, `robots.csv`, `events.csv` e `summary.json` (em diretório ou `.zip`).
- `src/comparator.py`: Comparador quantitativo A/B entre duas partidas com cálculo de $\Delta$ e tendências.
- `src/validation.py` & `scripts/run_benchmarks.py`: Suíte de benchmarks de *throughput* e validação *Ground Truth* (Precisão, Revocação, F1-Score).
- `src/recorder.py`: Gravador UDP Multicast ao vivo (SSL-Vision + RefBox).
- `src/cli.py`: Interface de linha de comando completa (`--log`, `--pdf`, `--export-dataset`, `--compare`, `--compare-team`).

Documentação complementar:
- 📐 **[Arquitetura Técnica Detalhada](docs/architecture.md)**
- 📖 **[Guia Prático de Uso para a Equipe](docs/user_guide.md)**

---

## 🚀 Instalação e Uso Rápido

### 1. Configurar o Ambiente
```bash
git clone <url-do-repositorio>
cd "Sistema de Análise de Dados e Avaliação Tática para a Competição SSL"
pip install -r requirements.txt
```

### 2. Iniciar o Dashboard Web Interativo
```bash
python3 -m src.web.server
```
Acesse **`http://localhost:8080`** no navegador para utilizar:
- **Player 2D em HTML5 Canvas** com ajuste automático para Divisão A (`12×9 m`) e Divisão B (`9×6 m`), controle de velocidade (`0.5x` a `4x`), rastro da bola e vetores de velocidade;
- **Camadas Táticas sobre o Campo**:
  - `🕸️ Rede de Passes` (nós em posição média e setas ponderadas);
  - `📐 Bloco & Formação` (*Convex Hull* ao vivo + centroide + área/largura/profundidade);
  - `🗺️ Pitch Control` (domínio espacial Amarelo vs Azul quadro a quadro + placar percentual ao vivo);
  - `🔥 Mapa de Calor` (bola, equipes ou robô individual com controles de opacidade e realce);
- **Linha do Tempo Vertical de Eventos** com filtros (`Todos`, `⚽ Chutes`, `🧤 Defesas`, `🎯 Passes`, `🛡️ Desarmes`, `⚡ Transições`) e salto direto ao lance;
- **Radar Tático Comparativo** (6 eixos normalizados) e tabela de desempenho individual por robô;
- **Exportações & Comparação**: botões **`📄 Exportar PDF`**, **`📦 Dataset (ZIP)`** e **`⚖️ Comparar Partidas`**.

### 3. Análise, Exportação e Comparação via CLI
```bash
# Análise completa + geração automática de HTML e PDF
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --pdf output/relatorio_partida_teste_3.pdf

# Exportar dataset estruturado (CSV/JSON) para análise externa ou RL
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --export-dataset data/processed/partida_teste_3

# Comparação tática A/B entre duas partidas (foco no Time Azul)
python3 -m src.cli --log data/raw/partida_teste_3.log.gz --compare data/raw/partida_teste_estrategia.log.gz --compare-team blue
```

### 4. Gravar Partidas ao Vivo (`grSim` / `SSL-Vision`)
```bash
python3 -m src.recorder --output data/raw/minha_partida.log.gz
```
Pressione `Ctrl + C` ao final da partida para fechar e compactar o log automaticamente.

### 5. Executar Testes Unitários e Benchmarks Científicos
```bash
# Suíte completa de testes automatizados (28 testes)
python3 -m unittest discover tests -v

# Benchmarks de throughput e validação Ground Truth (gera output/benchmark_experimental.md e .csv)
python3 -m scripts.run_benchmarks
```

---

## 📊 Resultados Experimentais Verificados

Resultados obtidos com `python3 -m scripts.run_benchmarks` sobre logs reais e sintéticos do repositório:

| Partida (`.log.gz`) | Divisão | Snapshots (60 Hz) | Tempo Total | Throughput | Speedup Tempo Real |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `partida_2026-11-18_14-13-06.log.gz` | A | 657 | 0,151 s | **4.356,8 fps** | 75,2x |
| `partida_teste_2.log.gz` | A | 3.015 | 0,687 s | **4.388,6 fps** | 75,7x |
| `partida_teste_3.log.gz` | A | 6.523 | 2,435 s | **2.678,9 fps** | 46,2x |
| `partida_teste_estrategia.log.gz` | A | 15.471 | 5,824 s | **2.656,6 fps** | 45,8x |
| `synthetic_match.log.gz` | B | 720 | 0,098 s | **7.358,9 fps** | 122,6x |

- **Validação *Ground Truth* ponta a ponta**: Precisão global = **87,50%**, Revocação = **77,78%**, **F1-Score = 82,35%** (100% em passes, finalizações e defesas de goleiro).
- **Testes automatizados**: 28/28 testes unitários passando via `unittest`.
