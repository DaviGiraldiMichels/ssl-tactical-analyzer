# Arquitetura Técnica do Sistema

Este documento detalha o fluxo de dados, os modelos matemáticos das métricas táticas e os endpoints da API Web do **Sistema de Análise de Dados e Avaliação Tática para a Competição SSL**.

---

## 1. Pipeline de Ingestão e Limpeza (ETL)

1. **Leitura Binária (`src/parser/binary_reader.py`)**
   - Lê fluxos `.log` ou compactados `.log.gz` com cabeçalho ASCII `"SSL_LOG_FILE"` + `int32` de versão.
   - Desempacota registros sequenciais `(timestamp_ns, message_type, message_size, payload)`.
2. **Decodificação Protobuf (`src/parser/proto_decoder.py`)**
   - `MESSAGE_SSL_VISION_2010` / `MESSAGE_SSL_VISION_2014`: decodifica `SSL_WrapperPacket`, extraindo `VisionFrame` (bola e robôs amarelo/azul) e `FieldGeometry` (dimensões dinâmicas de Divisão A `12×9 m` ou Divisão B `9×6 m`).
   - `MESSAGE_SSL_REFBOX_2013`: decodifica `SSL_Referee` (`RefereeState`: comando atual do árbitro, nomes das equipes, placar, goleiros).
3. **Normalização e Fusão 60 Hz (`src/parser/cleaner.py`)**
   - Converte coordenadas de milímetros para metros.
   - Funde múltiplas câmeras em janelas uniformes de $1/60\text{ s}$ (`MatchSnapshot`).
   - Estima velocidades lineares ($v_x, v_y$ em $\text{m/s}$) e velocidade angular ($\omega$ em $\text{rad/s}$) por diferenciação numérica entre quadros consecutivos.

---

## 2. Motor de Métricas Táticas (`src/metrics/`)

| Módulo | Classe Principal | Modelo / Critério Matemático |
| :--- | :--- | :--- |
| `possession.py` | `PossessionAnalyzer` | Posse por proximidade ao driblador ($\le 0.16\text{ m}$) e ângulo frontal ($\le 0.85\text{ rad}$). Classifica estados em `yellow`, `blue`, `contested` ($\le 0.22\text{ m}$ de ambos) ou `loose`, além de *turnovers* e distribuição nos terços defensivo, central e ofensivo. |
| `passing.py` | `PassAnalyzer` | Inicia um passe quando o último possessor aplica velocidade $\ge 0.8\text{ m/s}$ (suprimido quando classificado como chute). Classifica em `completed`, `intercepted` ou `incomplete` e constrói a matriz de adjacência ponderada entre IDs. |
| `pitch_control.py` | `PitchControlAnalyzer` | Grade $45 \times 30$ vetorizada via NumPy. Calcula o tempo mínimo de chegada $T_i(x,y) = d_i / v_{\max}$ ($v_{\max}=2.5\text{ m/s}$) e aplica a sigmoide de Spearman: $P_Y = (1 + e^{-\lambda (T_B - T_Y)})^{-1}$ ($\lambda=4.0$). |
| `xg.py` | `ExpectedGoalsAnalyzer` | Detecta chutes ($|v_x| > 1.8\text{ m/s}$ no campo ofensivo, robô a $< 0.35\text{ m}$) e calcula $xG \in [0.01, 0.99]$ com base no ângulo visível das traves, decaimento exponencial com a distância, bônus de velocidade e obstrução por defensores. |
| `defense.py` | `DefenseAnalyzer` | Detecta desarmes (`tackle`: troca direta de posse com $v_{\text{bola}} < 2.0\text{ m/s}$ e intervalo solto $< 0.3\text{ s}$), recuperações (`recovery` após $\ge 0.5\text{ s}$ solta) e defesas do goleiro (`goalkeeper_save` dentro da área penal após chute ativo, acumulando $xG$ evitado). |
| `kinematics.py` | `KinematicsAnalyzer` | Acumula distância percorrida (com filtro contra ruído/teleporte), velocidade média/máxima, contagem de *sprints* ($> 2.0\text{ m/s}$) e posição espacial média $(\bar{x}, \bar{y})$. |
| `heatmap.py` | `SpatialHeatmapAnalyzer` | Grade regular $48 \times 36$ com filtro gaussiano 2D separável e compressão gama ($\gamma = 0.5$). **Filtragem de Árbitro (*In-Play Tracking*)**: acumula somente em `NORMAL`, `NORMAL_START`, `FORCE_START` e tiros livres (`DIRECT_FREE_*`, `INDIRECT_FREE_*`). |
| `formations.py` | `TacticalFormationsAnalyzer` | Em estado ativo (*in-play*), calcula a Envoltória Convexa 2D via Cadeia Monótona de Andrew ($O(N \log N)$), área via Fórmula de *Shoelace*, centroide coletivo, largura ($Y$), profundidade ($X$), *Stretch Index* e triângulos de apoio. |
| `transitions.py` | `TransitionAnalyzer` | Em estado ativo (*in-play*), mede tempo de recuperação pós-perda, **Pressão Pós-Perda** (recuperação no campo adversário em $\le 5.0\text{ s}$), **Transições Rápidas** (progressão ofensiva $\ge 2.0\text{ m}$ em $\le 4.5\text{ s}$), intensidade de marcação ($\le 0.75\text{ m}$) e **PPDA**. |

---

## 3. API HTTP do Dashboard Web (`src/web/server.py`)

O servidor `SSLWebHandler` responde na porta `8080` com cabeçalhos anti-cache (`Cache-Control: no-store`):

- `GET /`: Interface SPA em `src/web/static/index.html`.
- `GET /api/matches`: Lista arquivos SSL válidos em `data/raw/` e `data/sample_matches/`.
- `GET /api/match_data?path=<rel_path>`: Processa (com cache em memória `MatchCache`) e retorna `metadata`, `kpis`, `events`, `profiles`, `pass_network`, `heatmaps`, `formations`, `transitions`, `summary` e `frames` (~25 FPS).
- `GET /api/export_pdf?path=<rel_path>`: Gera e envia relatório executivo em PDF (`application/pdf`).
- `GET /api/export_dataset?path=<rel_path>`: Gera e envia pacote `.zip` com `frames.csv`, `robots.csv`, `events.csv` e `summary.json`.
- `GET /api/compare?path_a=<logA>&path_b=<logB>&team=<yellow|blue>`: Executa o comparador multi-partidas retornando valores absolutos, deltas ($\Delta$) e tendências.
