"""
Experimental Validation & Performance Benchmarking Suite (Phase 5 - PROBIC/UDESC).
1. Measures pipeline throughput (snapshots/sec) and latency breakdown (Parser/ETL vs Metrics).
2. Evaluates event-detection Precision, Recall, and F1-Score against an annotated Ground Truth log.
3. Exports Markdown and CSV experimental tables for scientific reporting.
"""

import csv
import math
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.analyzer import SSLMatchAnalyzer
from src.parser.binary_reader import (
    MESSAGE_SSL_REFBOX_2013,
    MESSAGE_SSL_VISION_2014,
    SSLLogReader,
    SSLLogWriter,
)
from src.parser.proto_decoder import FieldGeometry, RefereeState, VisionFrame
from src.proto import detection_pb2, referee_pb2, wrapper_pb2


@dataclass
class MatchBenchmarkResult:
    """Throughput and latency profile for processing a single SSL log file."""

    log_name: str
    division: str
    file_size_mb: float
    match_duration_sec: float
    total_raw_records: int
    total_snapshots: int
    parse_clean_time_sec: float
    metrics_time_sec: float
    total_time_sec: float

    @property
    def throughput_fps(self) -> float:
        return self.total_snapshots / self.total_time_sec if self.total_time_sec > 0 else 0.0

    @property
    def realtime_speedup(self) -> float:
        return self.match_duration_sec / self.total_time_sec if self.total_time_sec > 0 else 0.0


def benchmark_log_file(log_path: str, division: str = "B") -> MatchBenchmarkResult:
    """Profiles Parser/ETL vs Tactical Metrics Engine execution time on a real SSL log."""
    path_obj = Path(log_path)
    file_size_mb = path_obj.stat().st_size / (1024.0 * 1024.0)

    analyzer = SSLMatchAnalyzer(division=division)
    analyzer.current_log_name = path_obj.name
    reader = SSLLogReader(str(path_obj))

    raw_records = 0
    snapshots_to_analyze = []

    # Stage 1: Binary Ingestion + Protobuf Decoding + 60Hz Cleaning
    t0 = time.perf_counter()
    for raw_record in reader.read_records():
        raw_records += 1
        decoded = analyzer.decoder.decode_record(raw_record)
        if decoded is None:
            continue

        if isinstance(decoded, FieldGeometry):
            analyzer.field_length = decoded.field_length / 1000.0
            analyzer.field_width = decoded.field_width / 1000.0
            analyzer.goal_width = decoded.goal_width / 1000.0
            analyzer.division = "A" if analyzer.field_length > 10.0 else "B"
            analyzer.possession_analyzer.field_length = analyzer.field_length
            analyzer.pitch_control_analyzer.length = analyzer.field_length
            analyzer.pitch_control_analyzer.width = analyzer.field_width
            analyzer.xg_analyzer.field_length = analyzer.field_length
            analyzer.xg_analyzer.goal_width = analyzer.goal_width
            analyzer.defense_analyzer.field_length = analyzer.field_length
            analyzer.defense_analyzer.goal_width = analyzer.goal_width
            analyzer.heatmap_analyzer.update_dimensions(analyzer.field_length, analyzer.field_width)
            analyzer.formations_analyzer.field_length = analyzer.field_length
            analyzer.formations_analyzer.field_width = analyzer.field_width
            analyzer.transition_analyzer.field_length = analyzer.field_length

        elif isinstance(decoded, RefereeState):
            analyzer.cleaner.update_referee(decoded)
            if decoded.yellow.name:
                analyzer.yellow_team_name = decoded.yellow.name
            if decoded.blue.name:
                analyzer.blue_team_name = decoded.blue.name

        elif isinstance(decoded, VisionFrame):
            snapshot = analyzer.cleaner.process_frame(decoded)
            if snapshot is not None:
                snapshots_to_analyze.append(snapshot)

    final_snap = analyzer.cleaner.flush()
    if final_snap is not None:
        snapshots_to_analyze.append(final_snap)
    t1 = time.perf_counter()

    # Stage 2: Tactical Metrics Engine
    for idx, snap in enumerate(snapshots_to_analyze):
        analyzer._process_snapshot(snap, idx)
    t2 = time.perf_counter()

    parse_sec = t1 - t0
    metrics_sec = t2 - t1
    total_sec = t2 - t0
    duration_sec = analyzer.possession_analyzer.stats.total_time_sec

    return MatchBenchmarkResult(
        log_name=path_obj.name,
        division=analyzer.division,
        file_size_mb=file_size_mb,
        match_duration_sec=duration_sec,
        total_raw_records=raw_records,
        total_snapshots=len(snapshots_to_analyze),
        parse_clean_time_sec=parse_sec,
        metrics_time_sec=metrics_sec,
        total_time_sec=total_sec,
    )


def _build_annotated_ground_truth_log(output_path: str, fps: int = 60) -> List[dict]:
    """
    Generates an end-to-end deterministic SSL binary log (.log.gz) with a known script
    of tactical events (passes, shots, goalkeeper save, tackle, fast transition)
    and returns the Ground Truth annotation list.
    """
    dt = 1.0 / fps
    duration_sec = 19.0
    total_frames = int(duration_sec * fps)
    start_ts = 1_700_000_000_000_000_000

    writer = SSLLogWriter(output_path, compressed=True)
    writer.open()

    # Referee FORCE_START
    ref = referee_pb2.SSL_Referee()
    ref.packet_timestamp = start_ts // 1000
    ref.stage = referee_pb2.SSL_Referee.Stage.NORMAL_FIRST_HALF
    ref.stage_time_left = 600_000_000
    ref.command = referee_pb2.SSL_Referee.Command.FORCE_START
    ref.command_counter = 1
    ref.command_timestamp = start_ts // 1000
    ref.yellow.name = "UDESC_GT"
    ref.yellow.score = 0
    ref.yellow.red_cards = 0
    ref.yellow.yellow_cards = 0
    ref.yellow.timeouts = 4
    ref.yellow.timeout_time = 300_000_000
    ref.yellow.goalkeeper = 2

    ref.blue.name = "OPP_GT"
    ref.blue.score = 0
    ref.blue.red_cards = 0
    ref.blue.yellow_cards = 0
    ref.blue.timeouts = 4
    ref.blue.timeout_time = 300_000_000
    ref.blue.goalkeeper = 0
    writer.write_record(start_ts, MESSAGE_SSL_REFBOX_2013, ref.SerializeToString())

    # Ground truth timestamps (seconds)
    ground_truth = [
        {"type": "pass", "team": "yellow", "t": 1.5, "desc": "GT Pass Y0 -> Y1"},
        {"type": "shot", "team": "yellow", "t": 4.2, "desc": "GT Shot Y1 -> Blue Goal"},
        {"type": "save", "team": "blue", "t": 4.9, "desc": "GT Save B0"},
        {"type": "pass", "team": "blue", "t": 5.5, "desc": "GT Pass B0 -> B1"},
        {"type": "fast_transition", "team": "blue", "t": 8.3, "desc": "GT Fast Transition Blue"},
        {"type": "tackle", "team": "yellow", "t": 9.0, "desc": "GT Tackle Y1 steals from B1"},
        {"type": "fast_transition", "team": "yellow", "t": 11.2, "desc": "GT Fast Transition Yellow"},
        {"type": "pass", "team": "yellow", "t": 11.7, "desc": "GT Intercepted Pass Y1 -> B1"},
        {"type": "shot", "team": "blue", "t": 17.5, "desc": "GT Shot B1 -> Yellow Goal"},
    ]

    # Robot base positions in mm (Div B 9000x6000) - continuous trajectories (zero teleports)
    y0_x, y0_y = -2000.0, 0.0
    y1_x, y1_y = -500.0, 0.0
    y2_x, y2_y = -4200.0, -1500.0  # out of goal line for Shot 2

    b0_x, b0_y = 4200.0, 0.0
    b1_x, b1_y = 2400.0, 1200.0  # clear of Shot 1 line along y=0
    b2_x, b2_y = 3200.0, -2000.0

    bx, by = -1910.0, 0.0

    for i in range(total_frames):
        t = i * dt
        ts_ns = start_ts + int(t * 1e9)

        # 0.0 - 1.5s: Y0 holds ball at (-2000, 0)
        if t < 1.5:
            y0_x, y0_y = -2000.0, 0.0
            bx, by = y0_x + 90.0, 0.0

        # 1.5 - 2.7s: Pass 1 Y0 -> Y1 (-500, 0) at ~1.1 m/s
        elif t < 2.7:
            frac = min(1.0, (t - 1.5) / 1.2)
            bx = -1910.0 + frac * ((-590.0) - (-1910.0))
            by = 0.0

        # 2.7 - 4.2s: Y1 dribbles smoothly from (-500, 0) to (+1200, 0) at 1.13 m/s
        elif t < 4.2:
            frac = (t - 2.7) / 1.5
            y1_x = -500.0 + frac * 1700.0
            y1_y = 0.0
            bx, by = y1_x + 90.0, 0.0

        # 4.2 - 4.9s: Shot 1 Y1 shoots at Blue goal (4200, 0) at 4.0 m/s -> B0 saves at 4.9s
        elif t < 4.9:
            frac = (t - 4.2) / 0.7
            bx = 1290.0 + frac * (4110.0 - 1290.0)
            by = 0.0

        # 4.9 - 5.5s: B0 catches and holds ball; Y1 retreats towards (-1000, 800)
        elif t < 5.5:
            bx, by = 4110.0, 0.0
            frac = (t - 4.9) / 0.6
            y1_x = 1200.0 + frac * (-1000.0 - 1200.0)
            y1_y = 0.0 + frac * 800.0

        # 5.5 - 6.8s: Pass 2 B0 -> B1 (1900, 800) at ~1.7 m/s (clean pass < 1.8)
        elif t < 6.8:
            frac = (t - 5.5) / 1.3
            bx = 4110.0 + frac * (1810.0 - 4110.0)
            by = 0.0 + frac * (800.0 - 0.0)
            b1_x, b1_y = 1900.0, 800.0

        # 6.8 - 9.0s: B1 dribbles from (1900, 800) to (-1000, 0) at ~1.36 m/s; Y1 waits at (-1500, 0)
        elif t < 9.0:
            frac = (t - 6.8) / 2.2
            b1_x = 1900.0 + frac * (-1000.0 - 1900.0)
            b1_y = 800.0 * (1.0 - frac)
            bx, by = b1_x - 90.0, b1_y
            y1_x = -1000.0 + frac * (-1500.0 - (-1000.0))
            y1_y = 800.0 * (1.0 - frac)

        # 9.0 - 9.5s: Tackle! Y1 steps smoothly from -1500 to -1180 to claim ball at -1090, B1 pulls back
        elif t < 9.5:
            frac = (t - 9.0) / 0.5
            y1_x = -1500.0 + frac * 320.0
            y1_y = 0.0
            bx, by = -1090.0, 0.0
            b1_x = -1000.0 + frac * 400.0
            b1_y = frac * 600.0

        # 9.5 - 11.7s: Fast Offensive Transition Yellow! Y1 bursts +2.4m from -1180 to (+1300, 0)
        elif t < 11.7:
            frac = (t - 9.5) / 2.2
            y1_x = -1180.0 + frac * 2480.0
            y1_y = 0.0
            bx, by = y1_x + 90.0, 0.0
            # B1 positions ahead at (+2000, 400) to intercept upcoming pass
            b1_x = -600.0 + frac * (2000.0 - (-600.0))
            b1_y = 600.0 + frac * (400.0 - 600.0)

        # 11.7 - 12.9s: Pass 3 Y1 -> (+2500, 800) intercepted by B1 at (+2000, 400) (~1.0 m/s)
        elif t < 12.9:
            frac = min(1.0, (t - 11.7) / 0.8)
            bx = 1390.0 + frac * (1910.0 - 1390.0)
            by = 0.0 + frac * (400.0 - 0.0)
            # Clear y0 away from midfield shot lane
            y0_x, y0_y = -2000.0, 1800.0

        # 12.9 - 17.5s: B1 slowly builds up from (+2000, 400) to (+300, -200) (< 2.0m & > 4.5s window)
        elif t < 17.5:
            frac = (t - 12.9) / 4.6
            b1_x = 2000.0 + frac * (300.0 - 2000.0)
            b1_y = 400.0 + frac * (-200.0 - 400.0)
            bx, by = b1_x - 90.0, b1_y

        # 17.5 - 19.0s: Shot 2 B1 shoots at Yellow goal (-4500, 0) at 4.0 m/s
        else:
            frac = min(1.0, (t - 17.5) / 1.1)
            bx = 210.0 + frac * (-4500.0 - 210.0)
            by = -200.0 + frac * (0.0 - (-200.0))

        wrapper = wrapper_pb2.SSL_WrapperPacket()
        det = wrapper.detection
        det.frame_number = i
        det.t_capture = t
        det.t_sent = t + 0.002
        det.camera_id = 0

        ball = det.balls.add()
        ball.x = bx
        ball.y = by
        ball.z = 0.0
        ball.confidence = 1.0
        ball.pixel_x = 320.0
        ball.pixel_y = 240.0

        for r_id, rx, ry, r_ori in [
            (0, y0_x, y0_y, 0.0),
            (1, y1_x, y1_y, 0.0),
            (2, y2_x, y2_y, 0.0),
        ]:
            rb = det.robots_yellow.add()
            rb.robot_id = r_id
            rb.x = rx
            rb.y = ry
            rb.orientation = r_ori
            rb.confidence = 1.0
            rb.pixel_x = 100.0
            rb.pixel_y = 100.0

        for r_id, rx, ry, r_ori in [
            (0, b0_x, b0_y, math.pi),
            (1, b1_x, b1_y, math.pi),
            (2, b2_x, b2_y, math.pi),
        ]:
            rb = det.robots_blue.add()
            rb.robot_id = r_id
            rb.x = rx
            rb.y = ry
            rb.orientation = r_ori
            rb.confidence = 1.0
            rb.pixel_x = 400.0
            rb.pixel_y = 400.0

        writer.write_record(ts_ns, MESSAGE_SSL_VISION_2014, wrapper.SerializeToString())

    writer.close()
    return ground_truth


def _match_events(
    gt_events: List[dict],
    pred_events: List[dict],
    tolerance_sec: float = 1.2,
) -> Tuple[int, int, int]:
    """Greedy 1-to-1 temporal matching within tolerance window."""
    used_pred = set()
    tp = 0

    for gt in gt_events:
        best_idx = None
        best_dt = float("inf")
        for idx, pr in enumerate(pred_events):
            if idx in used_pred:
                continue
            if pr["type"] == gt["type"] and pr["team"] == gt["team"]:
                dt = abs(pr["t"] - gt["t"])
                if dt <= tolerance_sec and dt < best_dt:
                    best_dt = dt
                    best_idx = idx
        if best_idx is not None:
            used_pred.add(best_idx)
            tp += 1

    fp = len(pred_events) - tp
    fn = len(gt_events) - tp
    return tp, fp, fn


def _compute_prf(tp: int, fp: int, fn: int) -> dict:
    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec) / (prec + rec) if (prec + rec) > 0 else 0.0
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1_score": round(f1, 4),
    }


def evaluate_ground_truth_suite() -> dict:
    """Runs the annotated synthetic match through the full pipeline and computes Precision/Recall/F1."""
    with tempfile.NamedTemporaryFile(suffix=".log.gz", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        gt_events = _build_annotated_ground_truth_log(tmp_path)
        analyzer = SSLMatchAnalyzer(division="B")
        analyzer.analyze_log_file(tmp_path)

        pred_events: List[dict] = []
        for p in analyzer.pass_analyzer.detected_passes:
            pred_events.append({"type": "pass", "team": p.team, "t": p.timestamp_start})
        for s in analyzer.xg_analyzer.yellow_stats.shots + analyzer.xg_analyzer.blue_stats.shots:
            pred_events.append({"type": "shot", "team": s.team, "t": s.timestamp})
        for d in analyzer.defense_analyzer.events:
            if d.event_type in ("tackle", "goalkeeper_save"):
                ev_type = "save" if d.event_type == "goalkeeper_save" else "tackle"
                pred_events.append({"type": ev_type, "team": d.team, "t": d.timestamp})
        for tr in analyzer.transition_analyzer.events:
            if tr.event_type == "fast_transition":
                pred_events.append({"type": "fast_transition", "team": tr.team, "t": tr.timestamp})

        classes = ["pass", "shot", "save", "tackle", "fast_transition"]
        per_class = {}
        total_tp = total_fp = total_fn = 0

        for cls in classes:
            gt_cls = [e for e in gt_events if e["type"] == cls]
            pr_cls = [e for e in pred_events if e["type"] == cls]
            tp, fp, fn = _match_events(gt_cls, pr_cls, tolerance_sec=1.5)
            per_class[cls] = _compute_prf(tp, fp, fn)
            total_tp += tp
            total_fp += fp
            total_fn += fn

        overall = _compute_prf(total_tp, total_fp, total_fn)
        return {
            "total_snapshots": len(analyzer.snapshots),
            "ground_truth_count": len(gt_events),
            "predicted_count": len(pred_events),
            "per_class": per_class,
            "overall": overall,
        }
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def export_validation_reports(
    benchmarks: List[MatchBenchmarkResult],
    gt_results: dict,
    output_md_path: str,
    output_csv_path: str,
):
    """Writes experimental throughput and Ground Truth validation tables to Markdown and CSV."""
    md_file = Path(output_md_path)
    csv_file = Path(output_csv_path)
    md_file.parent.mkdir(parents=True, exist_ok=True)
    csv_file.parent.mkdir(parents=True, exist_ok=True)

    # 1. Write CSV benchmark table
    with open(csv_file, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "log_name",
                "division",
                "file_size_mb",
                "match_duration_sec",
                "total_raw_records",
                "total_snapshots",
                "parse_clean_time_sec",
                "metrics_time_sec",
                "total_time_sec",
                "throughput_fps",
                "realtime_speedup",
            ]
        )
        for b in benchmarks:
            writer.writerow(
                [
                    b.log_name,
                    b.division,
                    round(b.file_size_mb, 3),
                    round(b.match_duration_sec, 2),
                    b.total_raw_records,
                    b.total_snapshots,
                    round(b.parse_clean_time_sec, 4),
                    round(b.metrics_time_sec, 4),
                    round(b.total_time_sec, 4),
                    round(b.throughput_fps, 1),
                    round(b.realtime_speedup, 1),
                ]
            )

    # 2. Write Markdown scientific summary
    lines = [
        "# Validação Experimental e Benchmark de Desempenho (Fase 5)",
        "",
        "## 1. Benchmark de Throughput e Latência do Pipeline",
        "",
        "| Partida (.log.gz) | Divisão | Tamanho (MB) | Duração (s) | Snapshots (60Hz) | Parser/ETL (s) | Métricas (s) | Total (s) | Throughput (fps) | Speedup Tempo Real |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for b in benchmarks:
        lines.append(
            f"| {b.log_name} | {b.division} | {b.file_size_mb:.2f} | {b.match_duration_sec:.1f} | "
            f"{b.total_snapshots} | {b.parse_clean_time_sec:.3f} | {b.metrics_time_sec:.3f} | "
            f"{b.total_time_sec:.3f} | **{b.throughput_fps:.1f}** | {b.realtime_speedup:.1f}x |"
        )

    ov = gt_results["overall"]
    lines.extend(
        [
            "",
            "## 2. Validação Quantitativa de Detecção de Eventos (*Ground Truth*)",
            "",
            f"- **Eventos anotados (*Ground Truth*):** {gt_results['ground_truth_count']}",
            f"- **Eventos detectados:** {gt_results['predicted_count']}",
            f"- **Acurácia Global (Micro-média):** Precisão = **{ov['precision']:.2%}**, "
            f"Revocação = **{ov['recall']:.2%}**, F1-Score = **{ov['f1_score']:.2%}**",
            "",
            "| Classe de Evento | TP | FP | FN | Precisão | Revocação | F1-Score |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
    )
    for cls, m in gt_results["per_class"].items():
        lines.append(
            f"| `{cls}` | {m['tp']} | {m['fp']} | {m['fn']} | "
            f"{m['precision']:.2%} | {m['recall']:.2%} | **{m['f1_score']:.2%}** |"
        )

    md_file.write_text("\n".join(lines), encoding="utf-8")
