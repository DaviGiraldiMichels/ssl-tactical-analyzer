"""
Structured Dataset Exporter for RoboCup SSL Tactical Analytics.
Exports synchronized match frames, robot trajectories, tactical events, and KPI summaries
to analysis-ready CSV and JSON files (or a single ZIP bundle) for research and RL training.
"""

import csv
import io
import json
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from src.metrics.heatmap import is_match_in_play


def build_match_summary_dict(analyzer) -> dict:
    """Builds a uniform, JSON-serializable summary dictionary from a processed SSLMatchAnalyzer."""
    avg_pc_y, avg_pc_b = analyzer.get_pitch_control_averages()
    formations = analyzer.formations_analyzer.export_summary()
    transitions = analyzer.get_transitions_summary()

    pos = analyzer.possession_analyzer.stats
    yp = analyzer.pass_analyzer.yellow_stats
    bp = analyzer.pass_analyzer.blue_stats
    ys = analyzer.xg_analyzer.yellow_stats
    bs = analyzer.xg_analyzer.blue_stats
    yd = analyzer.defense_analyzer.yellow_stats
    bd = analyzer.defense_analyzer.blue_stats
    yk = analyzer.kinematics_analyzer.yellow_stats
    bk = analyzer.kinematics_analyzer.blue_stats

    return {
        "match_name": getattr(analyzer, "current_log_name", "SSL_Match"),
        "division": analyzer.division,
        "field_length_m": round(analyzer.field_length, 2),
        "field_width_m": round(analyzer.field_width, 2),
        "duration_sec": round(pos.total_time_sec, 2),
        "total_snapshots": len(analyzer.snapshots),
        "yellow": {
            "name": analyzer.yellow_team_name,
            "possession_pct": round(pos.yellow_possession_pct, 2),
            "possession_sec": round(pos.yellow_time_sec, 2),
            "defensive_third_sec": round(pos.yellow_defensive_sec, 2),
            "middle_third_sec": round(pos.yellow_middle_sec, 2),
            "offensive_third_sec": round(pos.yellow_offensive_sec, 2),
            "turnovers": pos.yellow_turnovers,
            "total_passes": yp.total_passes,
            "completed_passes": yp.completed_passes,
            "intercepted_passes": yp.intercepted_passes,
            "pass_accuracy_pct": round(yp.accuracy_pct, 2),
            "shots": ys.total_shots,
            "xg": round(ys.total_xg, 3),
            "tackles_won": yd.tackles_won,
            "recoveries": yd.recoveries,
            "goalkeeper_saves": yd.goalkeeper_saves,
            "goals_prevented_xg": round(yd.goals_prevented_xg, 3),
            "total_distance_m": round(yk.total_team_distance_m, 2),
            "max_speed_ms": round(yk.max_team_speed_ms, 2),
            "pitch_control_pct": round(avg_pc_y, 2),
            "avg_area_m2": formations["yellow"]["avg_area_m2"],
            "avg_width_m": formations["yellow"]["avg_width_m"],
            "avg_length_m": formations["yellow"]["avg_length_m"],
            "avg_stretch_index_m": formations["yellow"]["avg_stretch_index_m"],
            "fast_transitions": transitions["yellow"]["fast_transitions"],
            "high_press_recoveries": transitions["yellow"]["high_press_recoveries"],
            "avg_recovery_time_sec": transitions["yellow"]["avg_recovery_time_sec"],
            "pressing_intensity_pct": transitions["yellow"]["pressing_intensity_pct"],
            "avg_pressing_dist_m": transitions["yellow"]["avg_pressing_dist_m"],
            "ppda": transitions["yellow"]["ppda"],
        },
        "blue": {
            "name": analyzer.blue_team_name,
            "possession_pct": round(pos.blue_possession_pct, 2),
            "possession_sec": round(pos.blue_time_sec, 2),
            "defensive_third_sec": round(pos.blue_defensive_sec, 2),
            "middle_third_sec": round(pos.blue_middle_sec, 2),
            "offensive_third_sec": round(pos.blue_offensive_sec, 2),
            "turnovers": pos.blue_turnovers,
            "total_passes": bp.total_passes,
            "completed_passes": bp.completed_passes,
            "intercepted_passes": bp.intercepted_passes,
            "pass_accuracy_pct": round(bp.accuracy_pct, 2),
            "shots": bs.total_shots,
            "xg": round(bs.total_xg, 3),
            "tackles_won": bd.tackles_won,
            "recoveries": bd.recoveries,
            "goalkeeper_saves": bd.goalkeeper_saves,
            "goals_prevented_xg": round(bd.goals_prevented_xg, 3),
            "total_distance_m": round(bk.total_team_distance_m, 2),
            "max_speed_ms": round(bk.max_team_speed_ms, 2),
            "pitch_control_pct": round(avg_pc_b, 2),
            "avg_area_m2": formations["blue"]["avg_area_m2"],
            "avg_width_m": formations["blue"]["avg_width_m"],
            "avg_length_m": formations["blue"]["avg_length_m"],
            "avg_stretch_index_m": formations["blue"]["avg_stretch_index_m"],
            "fast_transitions": transitions["blue"]["fast_transitions"],
            "high_press_recoveries": transitions["blue"]["high_press_recoveries"],
            "avg_recovery_time_sec": transitions["blue"]["avg_recovery_time_sec"],
            "pressing_intensity_pct": transitions["blue"]["pressing_intensity_pct"],
            "avg_pressing_dist_m": transitions["blue"]["avg_pressing_dist_m"],
            "ppda": transitions["blue"]["ppda"],
        },
    }


def _generate_frames_and_robots_csv(analyzer) -> tuple:
    """Serializes synchronized MatchSnapshots into frames.csv and robots.csv strings."""
    frames_buf = io.StringIO()
    robots_buf = io.StringIO()

    f_writer = csv.writer(frames_buf)
    f_writer.writerow(
        [
            "frame_idx",
            "timestamp_sec",
            "referee_command",
            "in_play",
            "ball_x",
            "ball_y",
            "ball_z",
            "ball_vx",
            "ball_vy",
            "yellow_count",
            "blue_count",
            "possession_team",
            "possession_robot_id",
        ]
    )

    r_writer = csv.writer(robots_buf)
    r_writer.writerow(
        [
            "frame_idx",
            "timestamp_sec",
            "team",
            "robot_id",
            "x",
            "y",
            "vx",
            "vy",
            "orientation_rad",
            "omega_rads",
        ]
    )

    for idx, snap in enumerate(analyzer.snapshots):
        in_play = 1 if is_match_in_play(snap.referee_command) else 0
        pos_team, pos_bot = analyzer.possession_analyzer.evaluate_frame(snap)

        bx = round(snap.ball.x, 4) if snap.ball else ""
        by = round(snap.ball.y, 4) if snap.ball else ""
        bz = round(snap.ball.z, 4) if snap.ball else ""
        bvx = round(snap.ball.vx, 4) if snap.ball else ""
        bvy = round(snap.ball.vy, 4) if snap.ball else ""

        f_writer.writerow(
            [
                idx,
                round(snap.timestamp_sec, 4),
                snap.referee_command or "UNKNOWN",
                in_play,
                bx,
                by,
                bz,
                bvx,
                bvy,
                len(snap.robots_yellow),
                len(snap.robots_blue),
                pos_team,
                pos_bot if pos_bot is not None else "",
            ]
        )

        for r_id, r in snap.robots_yellow.items():
            r_writer.writerow(
                [
                    idx,
                    round(snap.timestamp_sec, 4),
                    "yellow",
                    r_id,
                    round(r.x, 4),
                    round(r.y, 4),
                    round(r.vx, 4),
                    round(r.vy, 4),
                    round(r.orientation, 4),
                    round(r.omega, 4),
                ]
            )

        for r_id, r in snap.robots_blue.items():
            r_writer.writerow(
                [
                    idx,
                    round(snap.timestamp_sec, 4),
                    "blue",
                    r_id,
                    round(r.x, 4),
                    round(r.y, 4),
                    round(r.vx, 4),
                    round(r.vy, 4),
                    round(r.orientation, 4),
                    round(r.omega, 4),
                ]
            )

    return frames_buf.getvalue(), robots_buf.getvalue()


def _generate_events_csv(analyzer) -> str:
    """Serializes all detected tactical events into a unified, time-sorted CSV."""
    rows = []

    for p in analyzer.pass_analyzer.detected_passes:
        rows.append(
            {
                "timestamp_sec": round(p.timestamp_start, 3),
                "event_type": "pass",
                "team": p.team,
                "actor_id": p.passer_id,
                "target_id": p.receiver_id if p.receiver_id is not None else "",
                "x": round(p.start_x, 3),
                "y": round(p.start_y, 3),
                "value": round(p.distance, 3),
                "outcome": p.outcome,
                "description": f"Passe #{p.passer_id} -> #{p.receiver_id} ({p.outcome}, {p.distance:.2f}m)",
            }
        )

    for s in analyzer.xg_analyzer.yellow_stats.shots + analyzer.xg_analyzer.blue_stats.shots:
        rows.append(
            {
                "timestamp_sec": round(s.timestamp, 3),
                "event_type": "shot",
                "team": s.team,
                "actor_id": s.shooter_id if s.shooter_id is not None else "",
                "target_id": "",
                "x": round(s.start_x, 3),
                "y": round(s.start_y, 3),
                "value": round(s.xg, 4),
                "outcome": s.outcome,
                "description": f"Finalizacao #{s.shooter_id} (xG: {s.xg:.2f}, dist: {s.distance_to_goal:.1f}m)",
            }
        )

    for d in analyzer.defense_analyzer.events:
        rows.append(
            {
                "timestamp_sec": round(d.timestamp, 3),
                "event_type": d.event_type,
                "team": d.team,
                "actor_id": d.actor_id,
                "target_id": d.target_opponent_id if d.target_opponent_id is not None else "",
                "x": round(d.x, 3),
                "y": round(d.y, 3),
                "value": round(d.shot_xg_saved, 4),
                "outcome": d.event_type,
                "description": f"{d.event_type} #{d.actor_id}",
            }
        )

    for tr in analyzer.transition_analyzer.events:
        rows.append(
            {
                "timestamp_sec": round(tr.timestamp, 3),
                "event_type": tr.event_type,
                "team": tr.team,
                "actor_id": "",
                "target_id": "",
                "x": round(tr.end_x, 3),
                "y": round(tr.end_y, 3),
                "value": round(tr.distance_progressed_m, 3),
                "outcome": f"{tr.duration_sec:.2f}s",
                "description": f"{tr.event_type} ({tr.distance_progressed_m:.1f}m em {tr.duration_sec:.2f}s)",
            }
        )

    rows.sort(key=lambda r: r["timestamp_sec"])

    buf = io.StringIO()
    fieldnames = [
        "timestamp_sec",
        "event_type",
        "team",
        "actor_id",
        "target_id",
        "x",
        "y",
        "value",
        "outcome",
        "description",
    ]
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


class StructuredDatasetExporter:
    """Exports clean match datasets to disk (data/processed/) or in-memory ZIP archives."""

    @staticmethod
    def export_to_directory(analyzer, output_dir: str) -> dict:
        out_path = Path(output_dir)
        out_path.mkdir(parents=True, exist_ok=True)

        frames_csv, robots_csv = _generate_frames_and_robots_csv(analyzer)
        events_csv = _generate_events_csv(analyzer)
        summary_dict = build_match_summary_dict(analyzer)

        frames_file = out_path / "frames.csv"
        robots_file = out_path / "robots.csv"
        events_file = out_path / "events.csv"
        summary_file = out_path / "summary.json"

        frames_file.write_text(frames_csv, encoding="utf-8")
        robots_file.write_text(robots_csv, encoding="utf-8")
        events_file.write_text(events_csv, encoding="utf-8")
        summary_file.write_text(json.dumps(summary_dict, indent=2, ensure_ascii=False), encoding="utf-8")

        return {
            "output_dir": str(out_path),
            "frames_csv": str(frames_file),
            "robots_csv": str(robots_file),
            "events_csv": str(events_file),
            "summary_json": str(summary_file),
            "total_frames": len(analyzer.snapshots),
        }

    @staticmethod
    def export_to_zip_bytes(analyzer) -> bytes:
        frames_csv, robots_csv = _generate_frames_and_robots_csv(analyzer)
        events_csv = _generate_events_csv(analyzer)
        summary_json = json.dumps(build_match_summary_dict(analyzer), indent=2, ensure_ascii=False)

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("frames.csv", frames_csv)
            zf.writestr("robots.csv", robots_csv)
            zf.writestr("events.csv", events_csv)
            zf.writestr("summary.json", summary_json)

        return zip_buf.getvalue()
