"""
Executive PDF Tactical Match Report Generator for RoboCup SSL.
Generates an institutional PDF report with match KPIs, tactical diagrams,
collective team shapes (Convex Hull), individual robot performance,
and event timelines using ReportLab.
"""

import io
import math
import os
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    HRFlowable,
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from src.metrics.defense import DefensiveStats
from src.metrics.kinematics import TeamKinematicsStats
from src.metrics.passing import PassingStats
from src.metrics.possession import PossessionStats
from src.metrics.xg import ShotStats


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas that automatically adds total page count and footer."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_decorations(self, page_count: int):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748b"))

        # Footer divider line
        self.setStrokeColor(colors.HexColor("#cbd5e1"))
        self.setLineWidth(0.5)
        self.line(36, 32, 595.27 - 36, 32)

        # Footer texts
        left_text = "UDESC CEPLAN | PROBIC NPP3262-2022 | Sistema de Avaliação Tática SSL"
        right_text = f"Página {self._pageNumber} de {page_count}"
        self.drawString(36, 20, left_text)
        self.drawRightString(595.27 - 36, 20, right_text)

        self.restoreState()


class TacticalPDFReportGenerator:
    """Generates an institutional executive PDF tactical report."""

    def __init__(
        self,
        match_name: str,
        division: str,
        duration_sec: float,
        yellow_name: str,
        blue_name: str,
        possession: PossessionStats,
        yellow_passing: PassingStats,
        blue_passing: PassingStats,
        yellow_shots: ShotStats,
        blue_shots: ShotStats,
        yellow_defense: Optional[DefensiveStats] = None,
        blue_defense: Optional[DefensiveStats] = None,
        yellow_kinematics: Optional[TeamKinematicsStats] = None,
        blue_kinematics: Optional[TeamKinematicsStats] = None,
        formations: Optional[dict] = None,
        transitions: Optional[dict] = None,
        pitch_control_avg: Optional[Tuple[float, float]] = None,
        events: Optional[List[dict]] = None,
        field_length: float = 12.0,
        field_width: float = 9.0,
        ball_heatmap: Optional[np.ndarray] = None,
    ):
        self.match_name = match_name
        self.division = division
        self.duration_sec = duration_sec
        self.yellow_name = yellow_name or "Yellow Team"
        self.blue_name = blue_name or "Blue Team"
        self.possession = possession
        self.yp = yellow_passing
        self.bp = blue_passing
        self.ys = yellow_shots
        self.bs = blue_shots
        self.yd = yellow_defense or DefensiveStats()
        self.bd = blue_defense or DefensiveStats()
        self.yk = yellow_kinematics or TeamKinematicsStats()
        self.bk = blue_kinematics or TeamKinematicsStats()
        self.formations = formations or {}
        self.transitions = transitions or {}
        self.pitch_control_avg = pitch_control_avg or (50.0, 50.0)
        self.events = events or []
        self.field_length = field_length
        self.field_width = field_width
        self.ball_heatmap = ball_heatmap

    def generate_pdf(self, output_target) -> bytes:
        """Builds the PDF document into a file path or a BytesIO buffer."""
        is_path = isinstance(output_target, (str, Path))
        if is_path:
            out_path = Path(output_target)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            doc = SimpleDocTemplate(
                str(out_path),
                pagesize=A4,
                leftMargin=36,
                rightMargin=36,
                topMargin=36,
                bottomMargin=44,
            )
        else:
            doc = SimpleDocTemplate(
                output_target,
                pagesize=A4,
                leftMargin=36,
                rightMargin=36,
                topMargin=36,
                bottomMargin=44,
            )

        styles = getSampleStyleSheet()

        # Custom typography styles
        styles.add(
            ParagraphStyle(
                "InstHeader",
                fontName="Helvetica-Bold",
                fontSize=9,
                textColor=colors.HexColor("#0284c7"),
                leading=12,
                alignment=0,
                textTransform="uppercase",
            )
        )
        styles.add(
            ParagraphStyle(
                "DocTitle",
                fontName="Helvetica-Bold",
                fontSize=18,
                textColor=colors.HexColor("#0f172a"),
                leading=22,
                alignment=0,
            )
        )
        styles.add(
            ParagraphStyle(
                "SubTitle",
                fontName="Helvetica",
                fontSize=10,
                textColor=colors.HexColor("#475569"),
                leading=14,
                alignment=0,
            )
        )
        styles.add(
            ParagraphStyle(
                "SectionTitle",
                fontName="Helvetica-Bold",
                fontSize=12,
                textColor=colors.HexColor("#0f172a"),
                leading=16,
                spaceBefore=10,
                spaceAfter=4,
            )
        )
        styles.add(
            ParagraphStyle(
                "TableText",
                fontName="Helvetica",
                fontSize=8.5,
                leading=11,
            )
        )
        styles.add(
            ParagraphStyle(
                "TableTextBold",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor("#0f172a"),
            )
        )
        styles.add(
            ParagraphStyle(
                "TableHeader",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=colors.white,
            )
        )
        styles.add(
            ParagraphStyle(
                "TableHeaderYellow",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor("#fde047"),
            )
        )
        styles.add(
            ParagraphStyle(
                "TableHeaderBlue",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor("#93c5fd"),
            )
        )
        styles.add(
            ParagraphStyle(
                "TableTextYellow",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor("#b45309"),
            )
        )
        styles.add(
            ParagraphStyle(
                "TableTextBlue",
                fontName="Helvetica-Bold",
                fontSize=8.5,
                leading=11,
                textColor=colors.HexColor("#1d4ed8"),
            )
        )

        story = []

        # ==========================================
        # 1. Institutional Header Banner
        # ==========================================
        story.append(Paragraph("UNIVERSIDADE DO ESTADO DE SANTA CATARINA — UDESC CEPLAN", styles["InstHeader"]))
        story.append(Paragraph("RELATÓRIO TÁTICO PÓS-JOGO (ROBOCUP SSL)", styles["DocTitle"]))
        sub_text = (
            f"<b>Projeto:</b> PROBIC NPP3262-2022 | <b>Bolsista:</b> Davi Giraldi Michels | "
            f"<b>Orientadora:</b> Profa. Dra. Vivian Cremer Kalempa<br/>"
            f"<b>Partida:</b> {self.match_name} | <b>Duração:</b> {self.duration_sec:.1f} s | "
            f"<b>Divisão:</b> {self.division} ({self.field_length:.1f}x{self.field_width:.1f}m) | "
            f"<b>Data de Emissão:</b> {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        )
        story.append(Paragraph(sub_text, styles["SubTitle"]))
        story.append(Spacer(1, 8))
        story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor("#0284c7"), spaceAfter=10))

        # ==========================================
        # 2. Executive Match Scoreboard Bar
        # ==========================================
        score_data = [
            [
                Paragraph(f"<font size=13 color='#b45309'><b>{self.yellow_name}</b></font><br/>TIME AMARELO", styles["TableTextBold"]),
                Paragraph("<font size=16 color='#475569'><b>VS</b></font>", styles["TableTextBold"]),
                Paragraph(f"<font size=13 color='#1d4ed8'><b>{self.blue_name}</b></font><br/>TIME AZUL", styles["TableTextBold"]),
            ]
        ]
        score_table = Table(score_data, colWidths=[230, 63, 230])
        score_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("BOX", (0, 0), (-1, -1), 1, colors.HexColor("#cbd5e1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(score_table)
        story.append(Spacer(1, 10))

        # ==========================================
        # 3. Global Tactical Comparison Table
        # ==========================================
        story.append(Paragraph("1. Sumário de Indicadores Táticos Coletivos (KPIs)", styles["SectionTitle"]))

        # Format Formations & Geometry values
        fy = self.formations.get("yellow", {})
        fb = self.formations.get("blue", {})
        area_y = f"{fy.get('avg_area_m2', 0.0):.1f} m²"
        area_b = f"{fb.get('avg_area_m2', 0.0):.1f} m²"
        width_y = f"{fy.get('avg_width_m', 0.0):.1f} m"
        width_b = f"{fb.get('avg_width_m', 0.0):.1f} m"
        depth_y = f"{fy.get('avg_length_m', 0.0):.1f} m"
        depth_b = f"{fb.get('avg_length_m', 0.0):.1f} m"
        stretch_y = f"{fy.get('avg_stretch_index_m', 0.0):.1f} m"
        stretch_b = f"{fb.get('avg_stretch_index_m', 0.0):.1f} m"
        cent_y = f"({fy.get('avg_centroid', [0,0])[0]:.1f}, {fy.get('avg_centroid', [0,0])[1]:.1f})"
        cent_b = f"({fb.get('avg_centroid', [0,0])[0]:.1f}, {fb.get('avg_centroid', [0,0])[1]:.1f})"

        ty = self.transitions.get("yellow", {})
        tb = self.transitions.get("blue", {})
        pc_y, pc_b = self.pitch_control_avg

        kpi_table_data = [
            [
                Paragraph("<b>MÉTRICA / INDICADOR TÁTICO</b>", styles["TableHeader"]),
                Paragraph(f"<b>{self.yellow_name} (Amarelo)</b>", styles["TableHeaderYellow"]),
                Paragraph(f"<b>{self.blue_name} (Azul)</b>", styles["TableHeaderBlue"]),
            ],
            # Posse
            [
                Paragraph("Posse de Bola (% e Tempo)", styles["TableTextBold"]),
                Paragraph(f"{self.possession.yellow_possession_pct:.1f}% ({self.possession.yellow_time_sec:.1f}s)", styles["TableText"]),
                Paragraph(f"{self.possession.blue_possession_pct:.1f}% ({self.possession.blue_time_sec:.1f}s)", styles["TableText"]),
            ],
            [
                Paragraph("  • Terço Defensivo / Central / Ofensivo", styles["TableText"]),
                Paragraph(f"{self.possession.yellow_defensive_sec:.1f}s / {self.possession.yellow_middle_sec:.1f}s / {self.possession.yellow_offensive_sec:.1f}s", styles["TableText"]),
                Paragraph(f"{self.possession.blue_defensive_sec:.1f}s / {self.possession.blue_middle_sec:.1f}s / {self.possession.blue_offensive_sec:.1f}s", styles["TableText"]),
            ],
            [
                Paragraph("Perdas de Posse (Turnovers)", styles["TableText"]),
                Paragraph(str(self.possession.yellow_turnovers), styles["TableText"]),
                Paragraph(str(self.possession.blue_turnovers), styles["TableText"]),
            ],
            # Passes
            [
                Paragraph("Passes Totais / Certos / Acurácia", styles["TableTextBold"]),
                Paragraph(f"{self.yp.total_passes} / {self.yp.completed_passes} ({self.yp.accuracy_pct:.1f}%)", styles["TableText"]),
                Paragraph(f"{self.bp.total_passes} / {self.bp.completed_passes} ({self.bp.accuracy_pct:.1f}%)", styles["TableText"]),
            ],
            [
                Paragraph("Passes Interceptados pelo Adversário", styles["TableText"]),
                Paragraph(str(self.yp.intercepted_passes), styles["TableText"]),
                Paragraph(str(self.bp.intercepted_passes), styles["TableText"]),
            ],
            # Ataque / xG
            [
                Paragraph("Finalizações a Gol & Expected Goals (xG)", styles["TableTextBold"]),
                Paragraph(f"{self.ys.total_shots} chutes (xG: {self.ys.total_xg:.2f})", styles["TableText"]),
                Paragraph(f"{self.bs.total_shots} chutes (xG: {self.bs.total_xg:.2f})", styles["TableText"]),
            ],
            # Defesa
            [
                Paragraph("Desarmes (Roubos) & Recuperações", styles["TableTextBold"]),
                Paragraph(f"{self.yd.tackles_won} desarmes / {self.yd.recoveries} recup.", styles["TableText"]),
                Paragraph(f"{self.bd.tackles_won} desarmes / {self.bd.recoveries} recup.", styles["TableText"]),
            ],
            [
                Paragraph("Defesas do Goleiro & Gols Evitados (xG)", styles["TableText"]),
                Paragraph(f"{self.yd.goalkeeper_saves} defesas ({self.yd.goals_prevented_xg:.2f} xG salvo)", styles["TableText"]),
                Paragraph(f"{self.bd.goalkeeper_saves} defesas ({self.bd.goals_prevented_xg:.2f} xG salvo)", styles["TableText"]),
            ],
            # Cinemática
            [
                Paragraph("Distância Percorrida & Velocidade de Pico", styles["TableTextBold"]),
                Paragraph(f"{self.yk.total_team_distance_m:.1f} m ({self.yk.max_team_speed_ms:.2f} m/s)", styles["TableText"]),
                Paragraph(f"{self.bk.total_team_distance_m:.1f} m ({self.bk.max_team_speed_ms:.2f} m/s)", styles["TableText"]),
            ],
            # Geometria & Bloco
            [
                Paragraph("Área Média do Bloco (Convex Hull)", styles["TableTextBold"]),
                Paragraph(area_y, styles["TableText"]),
                Paragraph(area_b, styles["TableText"]),
            ],
            [
                Paragraph("Largura Média (Width) / Profundidade (Depth)", styles["TableText"]),
                Paragraph(f"L: {width_y} | P: {depth_y}", styles["TableText"]),
                Paragraph(f"L: {width_b} | P: {depth_b}", styles["TableText"]),
            ],
            [
                Paragraph("Índice de Espalhamento (Stretch) & Centroide", styles["TableText"]),
                Paragraph(f"{stretch_y} | {cent_y}", styles["TableText"]),
                Paragraph(f"{stretch_b} | {cent_b}", styles["TableText"]),
            ],
        ]

        kpi_table = Table(kpi_table_data, colWidths=[240, 141, 142])
        kpi_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 5),
                    ("TOPPADDING", (0, 0), (-1, 0), 5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 1), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), 3),
                ]
            )
        )
        story.append(kpi_table)
        story.append(Spacer(1, 10))

        # ==========================================
        # 4. Pitch Control, Transitions & Pressing Section
        # ==========================================
        story.append(Paragraph("2. Domínio Espacial (Pitch Control), Transições & Pressão", styles["SectionTitle"]))

        trans_table_data = [
            [
                Paragraph("<b>INDICADOR DE DOMÍNIO & TRANSIÇÃO</b>", styles["TableHeader"]),
                Paragraph(f"<b>{self.yellow_name} (Amarelo)</b>", styles["TableHeaderYellow"]),
                Paragraph(f"<b>{self.blue_name} (Azul)</b>", styles["TableHeaderBlue"]),
            ],
            [
                Paragraph("Domínio Espacial Médio (Pitch Control)", styles["TableTextBold"]),
                Paragraph(f"{pc_y:.1f}%", styles["TableText"]),
                Paragraph(f"{pc_b:.1f}%", styles["TableText"]),
            ],
            [
                Paragraph("Transições Rápidas (Contra-ataques ≥2.0m)", styles["TableTextBold"]),
                Paragraph(f"{ty.get('fast_transitions', 0)} ({ty.get('transitions_started', 0)} retomadas)", styles["TableText"]),
                Paragraph(f"{tb.get('fast_transitions', 0)} ({tb.get('transitions_started', 0)} retomadas)", styles["TableText"]),
            ],
            [
                Paragraph("Pressão Pós-Perda (Recup. Alta ≤5.0s)", styles["TableTextBold"]),
                Paragraph(str(ty.get("high_press_recoveries", 0)), styles["TableText"]),
                Paragraph(str(tb.get("high_press_recoveries", 0)), styles["TableText"]),
            ],
            [
                Paragraph("Tempo Médio de Recuperação de Posse", styles["TableText"]),
                Paragraph(f"{ty.get('avg_recovery_time_sec', 0.0):.2f} s", styles["TableText"]),
                Paragraph(f"{tb.get('avg_recovery_time_sec', 0.0):.2f} s", styles["TableText"]),
            ],
            [
                Paragraph("Intensidade de Pressão (Marcação ≤0.75m)", styles["TableText"]),
                Paragraph(f"{ty.get('pressing_intensity_pct', 0.0):.1f}% (Dist. média: {ty.get('avg_pressing_dist_m', 0.0):.2f} m)", styles["TableText"]),
                Paragraph(f"{tb.get('pressing_intensity_pct', 0.0):.1f}% (Dist. média: {tb.get('avg_pressing_dist_m', 0.0):.2f} m)", styles["TableText"]),
            ],
            [
                Paragraph("PPDA (Passes Permitidos por Ação Defensiva)", styles["TableText"]),
                Paragraph(f"{ty.get('ppda', 0.0):.1f}", styles["TableText"]),
                Paragraph(f"{tb.get('ppda', 0.0):.1f}", styles["TableText"]),
            ],
        ]

        trans_table = Table(trans_table_data, colWidths=[240, 141, 142])
        trans_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 5),
                    ("TOPPADDING", (0, 0), (-1, 0), 5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("TOPPADDING", (0, 1), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 1), (-1, -1), 3),
                ]
            )
        )
        story.append(trans_table)
        story.append(Spacer(1, 10))

        # ==========================================
        # PAGE 2: Individual Robot Profiles & Events
        # ==========================================
        story.append(PageBreak())

        story.append(Paragraph("3. Desempenho Individual dos Robôs (Time Amarelo)", styles["SectionTitle"]))
        y_bot_rows = [
            [
                Paragraph("<b>ID</b>", styles["TableHeader"]),
                Paragraph("<b>Passes</b>", styles["TableHeader"]),
                Paragraph("<b>Posse (s)</b>", styles["TableHeader"]),
                Paragraph("<b>Desarmes</b>", styles["TableHeader"]),
                Paragraph("<b>Defesas</b>", styles["TableHeader"]),
                Paragraph("<b>Distância (m)</b>", styles["TableHeader"]),
                Paragraph("<b>Velocidade Máx</b>", styles["TableHeader"]),
                Paragraph("<b>Sprints</b>", styles["TableHeader"]),
            ]
        ]
        for r_id in sorted(self.yk.profiles.keys()):
            p = self.yk.profiles[r_id]
            passes = self.yp.passes_by_robot.get(r_id, 0)
            pos_sec = self.possession.robot_possession_sec.get("yellow", {}).get(r_id, 0.0)
            tackles = self.yd.tackles_by_robot.get(r_id, 0)
            saves = self.yd.saves_by_robot.get(r_id, 0)
            y_bot_rows.append(
                [
                    Paragraph(f"<b>#{r_id}</b>", styles["TableTextYellow"]),
                    Paragraph(str(passes), styles["TableText"]),
                    Paragraph(f"{pos_sec:.1f}s", styles["TableText"]),
                    Paragraph(str(tackles), styles["TableText"]),
                    Paragraph(str(saves), styles["TableText"]),
                    Paragraph(f"{p.total_distance_m:.1f} m", styles["TableText"]),
                    Paragraph(f"{p.max_speed_ms:.2f} m/s", styles["TableText"]),
                    Paragraph(str(p.sprints_count), styles["TableText"]),
                ]
            )

        if len(y_bot_rows) == 1:
            y_bot_rows.append([Paragraph("Sem dados individuais", styles["TableText"])] * 8)

        t_y_bots = Table(y_bot_rows, colWidths=[40, 55, 65, 60, 55, 85, 95, 68])
        t_y_bots.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#fefce8")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ]
            )
        )
        story.append(t_y_bots)
        story.append(Spacer(1, 10))

        story.append(Paragraph("4. Desempenho Individual dos Robôs (Time Azul)", styles["SectionTitle"]))
        b_bot_rows = [
            [
                Paragraph("<b>ID</b>", styles["TableHeader"]),
                Paragraph("<b>Passes</b>", styles["TableHeader"]),
                Paragraph("<b>Posse (s)</b>", styles["TableHeader"]),
                Paragraph("<b>Desarmes</b>", styles["TableHeader"]),
                Paragraph("<b>Defesas</b>", styles["TableHeader"]),
                Paragraph("<b>Distância (m)</b>", styles["TableHeader"]),
                Paragraph("<b>Velocidade Máx</b>", styles["TableHeader"]),
                Paragraph("<b>Sprints</b>", styles["TableHeader"]),
            ]
        ]
        for r_id in sorted(self.bk.profiles.keys()):
            p = self.bk.profiles[r_id]
            passes = self.bp.passes_by_robot.get(r_id, 0)
            pos_sec = self.possession.robot_possession_sec.get("blue", {}).get(r_id, 0.0)
            tackles = self.bd.tackles_by_robot.get(r_id, 0)
            saves = self.bd.saves_by_robot.get(r_id, 0)
            b_bot_rows.append(
                [
                    Paragraph(f"<b>#{r_id}</b>", styles["TableTextBlue"]),
                    Paragraph(str(passes), styles["TableText"]),
                    Paragraph(f"{pos_sec:.1f}s", styles["TableText"]),
                    Paragraph(str(tackles), styles["TableText"]),
                    Paragraph(str(saves), styles["TableText"]),
                    Paragraph(f"{p.total_distance_m:.1f} m", styles["TableText"]),
                    Paragraph(f"{p.max_speed_ms:.2f} m/s", styles["TableText"]),
                    Paragraph(str(p.sprints_count), styles["TableText"]),
                ]
            )

        if len(b_bot_rows) == 1:
            b_bot_rows.append([Paragraph("Sem dados individuais", styles["TableText"])] * 8)

        t_b_bots = Table(b_bot_rows, colWidths=[40, 55, 65, 60, 55, 85, 95, 68])
        t_b_bots.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eff6ff")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ]
            )
        )
        story.append(t_b_bots)
        story.append(Spacer(1, 10))

        # ==========================================
        # 5. Key Match Events Timeline Sample
        # ==========================================
        story.append(Paragraph("5. Principais Eventos Táticos Registrados na Partida", styles["SectionTitle"]))
        event_rows = [
            [
                Paragraph("<b>Tempo</b>", styles["TableHeader"]),
                Paragraph("<b>Tipo</b>", styles["TableHeader"]),
                Paragraph("<b>Equipe</b>", styles["TableHeader"]),
                Paragraph("<b>Descrição do Lance</b>", styles["TableHeader"]),
            ]
        ]

        # Prioritize key events (shots, saves, tackles, transitions) and sample passes
        key_events = [e for e in self.events if e.get("type") in ("shot", "save", "tackle", "transition")]
        if not key_events:
            key_events = self.events[:12]
        else:
            key_events = key_events[:12]

        for e in key_events:
            m = int(e["t"] // 60)
            s = int(e["t"] % 60)
            t_str = f"{m:02d}:{s:02d}"
            ev_type = e.get("type", "evento").upper()
            team_str = "Amarelo" if e.get("team") == "yellow" else "Azul"
            team_style = styles["TableTextYellow"] if e.get("team") == "yellow" else styles["TableTextBlue"]
            desc = e.get("desc", "")

            event_rows.append(
                [
                    Paragraph(t_str, styles["TableTextBold"]),
                    Paragraph(ev_type, styles["TableTextBold"]),
                    Paragraph(team_str, team_style),
                    Paragraph(desc, styles["TableText"]),
                ]
            )

        if len(event_rows) == 1:
            event_rows.append([Paragraph("Nenhum evento registrado", styles["TableText"])] * 4)

        t_events = Table(event_rows, colWidths=[55, 65, 70, 333])
        t_events.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]
            )
        )
        story.append(t_events)

        # Build document
        doc.build(story, canvasmaker=NumberedCanvas)

        if not is_path:
            return output_target.getvalue()
        return b""
