"""
Main SSL Tactical Match Analyzer.
Orchestrates the entire pipeline:
Log Ingestion -> Proto Decoding -> Data Cleaning -> Tactical Metrics Engine -> Visualization & Reports.
"""

from pathlib import Path
from typing import Dict, List, Optional

from src.metrics.defense import DefenseAnalyzer
from src.metrics.formations import TacticalFormationsAnalyzer
from src.metrics.heatmap import SpatialHeatmapAnalyzer
from src.metrics.kinematics import KinematicsAnalyzer
from src.metrics.passing import PassAnalyzer
from src.metrics.pitch_control import PitchControlAnalyzer, SpatialSnapshotMetrics
from src.metrics.possession import PossessionAnalyzer
from src.metrics.transitions import TransitionAnalyzer
from src.metrics.xg import ExpectedGoalsAnalyzer
from src.parser.binary_reader import SSLLogReader
from src.parser.cleaner import MatchSnapshot, SSLDataCleaner
from src.parser.proto_decoder import FieldGeometry, RefereeState, SSLProtoDecoder, VisionFrame
from src.visualizer.pitch_2d import SSLPitchVisualizer
from src.visualizer.report import TacticalReportGenerator


class SSLMatchAnalyzer:
    """End-to-end analyzer for SSL match logs."""

    def __init__(
        self,
        division: str = "B",
        normalize_to_meters: bool = True,
        sample_pitch_control_interval: int = 30,  # compute 2D pitch control every 30 snapshots (~0.5s)
    ):
        self.division = division
        self.field_length = 12.0 if division.upper() == "A" else 9.0
        self.field_width = 9.0 if division.upper() == "A" else 6.0
        self.goal_width = 1.8 if division.upper() == "A" else 1.0

        self.cleaner = SSLDataCleaner(normalize_to_meters=normalize_to_meters)
        self.decoder = SSLProtoDecoder()

        self.possession_analyzer = PossessionAnalyzer(field_length_meters=self.field_length)
        self.pass_analyzer = PassAnalyzer()
        self.pitch_control_analyzer = PitchControlAnalyzer(
            field_length_meters=self.field_length,
            field_width_meters=self.field_width,
        )
        self.xg_analyzer = ExpectedGoalsAnalyzer(
            field_length_meters=self.field_length,
            goal_width_meters=self.goal_width,
        )
        self.defense_analyzer = DefenseAnalyzer(
            field_length_meters=self.field_length,
            goal_width_meters=self.goal_width,
        )
        self.kinematics_analyzer = KinematicsAnalyzer()
        self.heatmap_analyzer = SpatialHeatmapAnalyzer(
            field_length=self.field_length,
            field_width=self.field_width,
        )
        self.formations_analyzer = TacticalFormationsAnalyzer(
            field_length=self.field_length,
            field_width=self.field_width,
        )
        self.transition_analyzer = TransitionAnalyzer(field_length_meters=self.field_length)

        self.pitch_viz = SSLPitchVisualizer(division=division)

        self.spatial_history: List[SpatialSnapshotMetrics] = []
        self.snapshots: List[MatchSnapshot] = []
        self.sample_pitch_control_interval = sample_pitch_control_interval

        self.yellow_team_name = "Yellow Team"
        self.blue_team_name = "Blue Team"

    def analyze_log_file(self, log_path: str):
        """Processes an SSL binary log file (.log or .log.gz)."""
        self.current_log_name = Path(log_path).name
        reader = SSLLogReader(log_path)
        frame_idx = 0

        for raw_record in reader.read_records():
            decoded = self.decoder.decode_record(raw_record)
            if decoded is None:
                continue

            if isinstance(decoded, FieldGeometry):
                self.field_length = decoded.field_length / 1000.0
                self.field_width = decoded.field_width / 1000.0
                self.goal_width = decoded.goal_width / 1000.0
                self.division = "A" if self.field_length > 10.0 else "B"
                self.possession_analyzer.field_length = self.field_length
                self.pitch_control_analyzer.length = self.field_length
                self.pitch_control_analyzer.width = self.field_width
                self.xg_analyzer.field_length = self.field_length
                self.xg_analyzer.goal_width = self.goal_width
                self.defense_analyzer.field_length = self.field_length
                self.defense_analyzer.goal_width = self.goal_width
                self.heatmap_analyzer.update_dimensions(self.field_length, self.field_width)
                self.formations_analyzer.field_length = self.field_length
                self.formations_analyzer.field_width = self.field_width
                self.transition_analyzer.field_length = self.field_length

            elif isinstance(decoded, RefereeState):
                self.cleaner.update_referee(decoded)
                if decoded.yellow.name:
                    self.yellow_team_name = decoded.yellow.name
                if decoded.blue.name:
                    self.blue_team_name = decoded.blue.name

            elif isinstance(decoded, VisionFrame):
                snapshot = self.cleaner.process_frame(decoded)
                if snapshot is not None:
                    self._process_snapshot(snapshot, frame_idx)
                    frame_idx += 1

        final_snapshot = self.cleaner.flush()
        if final_snapshot is not None:
            self._process_snapshot(final_snapshot, frame_idx)

    def _process_snapshot(self, snapshot: MatchSnapshot, idx: int):
        self.snapshots.append(snapshot)

        # 1. Possession & Passing
        self.possession_analyzer.process_snapshot(snapshot)
        self.pass_analyzer.process_snapshot(snapshot)

        # 2. Shots and xG
        prev_y_shots = len(self.xg_analyzer.yellow_stats.shots)
        prev_b_shots = len(self.xg_analyzer.blue_stats.shots)
        self.xg_analyzer.process_snapshot(snapshot)

        # Notify DefenseAnalyzer if a new shot occurred (and avoid double-counting shot as pass)
        if len(self.xg_analyzer.yellow_stats.shots) > prev_y_shots:
            shot = self.xg_analyzer.yellow_stats.shots[-1]
            self.defense_analyzer.register_incoming_shot("yellow", shot.xg, shot.timestamp)
            self.pass_analyzer.cancel_active_pass(shot.timestamp)
        elif len(self.xg_analyzer.blue_stats.shots) > prev_b_shots:
            shot = self.xg_analyzer.blue_stats.shots[-1]
            self.defense_analyzer.register_incoming_shot("blue", shot.xg, shot.timestamp)
            self.pass_analyzer.cancel_active_pass(shot.timestamp)

        # 3. Defensive Actions & Tactical Transitions / Pressing
        current_team, current_bot = self.possession_analyzer.evaluate_frame(snapshot)
        self.defense_analyzer.process_snapshot(snapshot, current_team, current_bot)
        self.transition_analyzer.process_snapshot(snapshot, current_team, current_bot)

        # 4. Kinematics (Distance, Speeds, Sprints)
        self.kinematics_analyzer.process_snapshot(snapshot)

        # 5. Spatial Pitch Control
        if idx % self.sample_pitch_control_interval == 0:
            spatial_metric = self.pitch_control_analyzer.process_snapshot(snapshot)
            self.spatial_history.append(spatial_metric)

        # 6. Spatial Heatmaps
        self.heatmap_analyzer.process_snapshot(snapshot)

        # 7. Tactical Formations & Team Geometry
        self.formations_analyzer.process_snapshot(snapshot)

    def get_transitions_summary(self) -> dict:
        """Returns aggregated transition & pressing metrics including PPDA."""
        y_def_actions = (
            self.defense_analyzer.yellow_stats.tackles_won
            + self.pass_analyzer.blue_stats.intercepted_passes
        )
        b_def_actions = (
            self.defense_analyzer.blue_stats.tackles_won
            + self.pass_analyzer.yellow_stats.intercepted_passes
        )
        return self.transition_analyzer.export_summary(
            yellow_passes_total=self.pass_analyzer.yellow_stats.total_passes,
            blue_passes_total=self.pass_analyzer.blue_stats.total_passes,
            yellow_def_actions=y_def_actions,
            blue_def_actions=b_def_actions,
        )

    def get_pitch_control_averages(self):
        """Returns average (yellow_pct, blue_pct) spatial dominance over sampled frames."""
        if not self.spatial_history:
            return 50.0, 50.0
        avg_y = sum(s.yellow_control_pct for s in self.spatial_history) / len(self.spatial_history)
        avg_b = sum(s.blue_control_pct for s in self.spatial_history) / len(self.spatial_history)
        return avg_y, avg_b

    def generate_report(self, output_html_path: Optional[str] = None) -> str:
        """Returns terminal report text and optionally generates an HTML report."""
        report_gen = TacticalReportGenerator(
            possession=self.possession_analyzer.stats,
            yellow_passing=self.pass_analyzer.yellow_stats,
            blue_passing=self.pass_analyzer.blue_stats,
            yellow_shots=self.xg_analyzer.yellow_stats,
            blue_shots=self.xg_analyzer.blue_stats,
            yellow_defense=self.defense_analyzer.yellow_stats,
            blue_defense=self.defense_analyzer.blue_stats,
            yellow_kinematics=self.kinematics_analyzer.yellow_stats,
            blue_kinematics=self.kinematics_analyzer.blue_stats,
            spatial_history=self.spatial_history,
            transitions=self.get_transitions_summary(),
            yellow_team_name=self.yellow_team_name,
            blue_team_name=self.blue_team_name,
        )

        if output_html_path:
            report_gen.generate_html_report(output_html_path)

        return report_gen.generate_terminal_summary()

    def generate_pdf_report(self, output_pdf_target) -> bytes:
        """Generates an executive PDF tactical match report."""
        from src.visualizer.report_pdf import TacticalPDFReportGenerator

        events = []
        for p in self.pass_analyzer.detected_passes:
            events.append(
                {
                    "type": "pass",
                    "t": p.timestamp_start,
                    "team": p.team,
                    "desc": f"Passe #{p.passer_id} -> #{p.receiver_id} ({p.outcome.capitalize()}, {p.distance:.1f}m)",
                }
            )
        for s in self.xg_analyzer.yellow_stats.shots:
            events.append(
                {
                    "type": "shot",
                    "t": s.timestamp,
                    "team": "yellow",
                    "desc": f"Finalização Amarela #{s.shooter_id} (xG: {s.xg:.2f}, {s.distance_to_goal:.1f}m)",
                }
            )
        for s in self.xg_analyzer.blue_stats.shots:
            events.append(
                {
                    "type": "shot",
                    "t": s.timestamp,
                    "team": "blue",
                    "desc": f"Finalização Azul #{s.shooter_id} (xG: {s.xg:.2f}, {s.distance_to_goal:.1f}m)",
                }
            )
        for d in self.defense_analyzer.events:
            if d.event_type == "goalkeeper_save":
                events.append(
                    {
                        "type": "save",
                        "t": d.timestamp,
                        "team": d.team,
                        "desc": f"Defesa do Goleiro #{d.actor_id} (xG Salvo: {d.shot_xg_saved:.2f})",
                    }
                )
            elif d.event_type == "tackle":
                events.append(
                    {
                        "type": "tackle",
                        "t": d.timestamp,
                        "team": d.team,
                        "desc": f"Roubo de Bola #{d.actor_id} sobre #{d.target_opponent_id}",
                    }
                )
        for tr in self.transition_analyzer.events:
            label = "Transição Rápida" if tr.event_type == "fast_transition" else "Pressão Pós-Perda"
            events.append(
                {
                    "type": "transition",
                    "t": tr.timestamp,
                    "team": tr.team,
                    "desc": f"{label} ({tr.distance_progressed_m:.1f}m em {tr.duration_sec:.1f}s)",
                }
            )
        events.sort(key=lambda x: x["t"])

        avg_y_ctrl, avg_b_ctrl = self.get_pitch_control_averages()

        pdf_gen = TacticalPDFReportGenerator(
            match_name=getattr(self, "current_log_name", "SSL_Match"),
            division=self.division,
            duration_sec=self.possession_analyzer.stats.total_time_sec,
            yellow_name=self.yellow_team_name,
            blue_name=self.blue_team_name,
            possession=self.possession_analyzer.stats,
            yellow_passing=self.pass_analyzer.yellow_stats,
            blue_passing=self.pass_analyzer.blue_stats,
            yellow_shots=self.xg_analyzer.yellow_stats,
            blue_shots=self.xg_analyzer.blue_stats,
            yellow_defense=self.defense_analyzer.yellow_stats,
            blue_defense=self.defense_analyzer.blue_stats,
            yellow_kinematics=self.kinematics_analyzer.yellow_stats,
            blue_kinematics=self.kinematics_analyzer.blue_stats,
            formations=self.formations_analyzer.export_summary(),
            transitions=self.get_transitions_summary(),
            pitch_control_avg=(avg_y_ctrl, avg_b_ctrl),
            events=events,
            field_length=self.field_length,
            field_width=self.field_width,
        )
        return pdf_gen.generate_pdf(output_pdf_target)

    def get_summary_dict(self) -> dict:
        """Returns a complete, JSON-serializable KPI summary dictionary for this match."""
        from src.dataset_exporter import build_match_summary_dict
        return build_match_summary_dict(self)

    def export_structured_dataset(self, output_dir: str) -> dict:
        """Exports synchronized frames, robot trajectories, events, and summary JSON to disk."""
        from src.dataset_exporter import StructuredDatasetExporter
        return StructuredDatasetExporter.export_to_directory(self, output_dir)

    def export_dataset_zip(self) -> bytes:
        """Exports the structured dataset (CSV/JSON) as an in-memory ZIP archive."""
        from src.dataset_exporter import StructuredDatasetExporter
        return StructuredDatasetExporter.export_to_zip_bytes(self)

    def export_keyframe_pitch(self, frame_index: int, output_png_path: str):
        """Renders and saves a specific snapshot frame onto the 2D pitch."""
        if 0 <= frame_index < len(self.snapshots):
            snap = self.snapshots[frame_index]
            surface, _, _ = self.pitch_control_analyzer.calculate_control_surface(snap)
            self.pitch_viz.render_snapshot(
                snap,
                output_path=output_png_path,
                pitch_control_surface=surface,
            )
