"""
Multi-Match Tactical Comparator for RoboCup SSL.
Enables quantitative A/B comparison between two matches (e.g., Baseline STP vs RL Strategy)
calculating absolute values, deltas, and formatted comparison summaries.
"""

from typing import Dict, List, Tuple


# Specification: (metric_key, label, unit, higher_is_better: Optional[bool])
COMPARISON_METRICS: List[Tuple[str, str, str, bool]] = [
    ("possession_pct", "Posse de Bola (%)", "%", True),
    ("pass_accuracy_pct", "Acurácia de Passe (%)", "%", True),
    ("total_passes", "Passes Totais", "", True),
    ("shots", "Finalizações (Chutes)", "", True),
    ("xg", "Expected Goals (xG)", "", True),
    ("tackles_won", "Desarmes (Roubos de Bola)", "", True),
    ("goalkeeper_saves", "Defesas do Goleiro", "", True),
    ("total_distance_m", "Distância Total Percorrida (m)", "m", True),
    ("max_speed_ms", "Velocidade Máxima (m/s)", "m/s", True),
    ("pitch_control_pct", "Domínio Espacial (Pitch Ctrl %)", "%", True),
    ("avg_area_m2", "Área Média do Bloco (m²)", "m²", False),
    ("avg_width_m", "Largura Média do Bloco (m)", "m", True),
    ("fast_transitions", "Transições Rápidas (Contra-atq)", "", True),
    ("high_press_recoveries", "Pressão Pós-Perda (Recup. Alta)", "", True),
    ("avg_recovery_time_sec", "Tempo Médio de Recuperação (s)", "s", False),
    ("pressing_intensity_pct", "Intensidade de Pressão (%)", "%", True),
    ("ppda", "PPDA (Passes por Ação Def.)", "", False),
]


def compare_match_summaries(
    summary_a: dict,
    summary_b: dict,
    team_focus: str = "yellow",
) -> dict:
    """
    Compares two match summary dictionaries (produced by build_match_summary_dict)
    for a focused team ('yellow' or 'blue').
    """
    focus = "blue" if team_focus.lower() == "blue" else "yellow"
    team_a = summary_a.get(focus, {})
    team_b = summary_b.get(focus, {})

    rows = []
    for key, label, unit, higher_is_better in COMPARISON_METRICS:
        val_a = float(team_a.get(key, 0.0))
        val_b = float(team_b.get(key, 0.0))
        delta = round(val_b - val_a, 3)

        if abs(delta) < 1e-6:
            trend = "neutral"
        elif higher_is_better:
            trend = "improved" if delta > 0 else "regressed"
        else:
            trend = "improved" if delta < 0 else "regressed"

        rows.append(
            {
                "key": key,
                "label": label,
                "unit": unit,
                "val_a": round(val_a, 2),
                "val_b": round(val_b, 2),
                "delta": round(delta, 2),
                "higher_is_better": higher_is_better,
                "trend": trend,
            }
        )

    return {
        "team_focus": focus,
        "match_a": {
            "match_name": summary_a.get("match_name", "Partida A"),
            "division": summary_a.get("division", "B"),
            "duration_sec": summary_a.get("duration_sec", 0.0),
            "team_name": team_a.get("name", focus.capitalize()),
        },
        "match_b": {
            "match_name": summary_b.get("match_name", "Partida B"),
            "division": summary_b.get("division", "B"),
            "duration_sec": summary_b.get("duration_sec", 0.0),
            "team_name": team_b.get("name", focus.capitalize()),
        },
        "metrics": rows,
    }


def format_comparison_table(comparison: dict) -> str:
    """Formats a multi-match comparison dictionary as a clean CLI text table."""
    ma = comparison["match_a"]
    mb = comparison["match_b"]
    focus_label = "AMARELO" if comparison["team_focus"] == "yellow" else "AZUL"

    lines = [
        "=" * 82,
        f"          COMPARADOR TÁTICO MULTI-PARTIDAS (Foco: TIME {focus_label})",
        f"          A: {ma['match_name']} ({ma['duration_sec']:.1f}s)  vs  B: {mb['match_name']} ({mb['duration_sec']:.1f}s)",
        "=" * 82,
        f"{'INDICADOR TÁTICO':<38} | {'PARTIDA A':>12} | {'PARTIDA B':>12} | {'DELTA (B-A)':>11}",
        "-" * 82,
    ]

    for row in comparison["metrics"]:
        unit = row["unit"]
        va_str = f"{row['val_a']:.2f}{unit}" if unit else f"{row['val_a']:g}"
        vb_str = f"{row['val_b']:.2f}{unit}" if unit else f"{row['val_b']:g}"
        sign = "+" if row["delta"] > 0 else ""
        d_str = f"{sign}{row['delta']:.2f}{unit}" if unit else f"{sign}{row['delta']:g}"
        lines.append(f"{row['label']:<38} | {va_str:>12} | {vb_str:>12} | {d_str:>11}")

    lines.append("=" * 82)
    return "\n".join(lines)
