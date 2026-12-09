"""
Batch Experimental Validation & Benchmark Runner (Phase 5 - PROBIC/UDESC).
Usage:
    python3 -m scripts.run_benchmarks
"""

import sys
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

from src.validation import (
    benchmark_log_file,
    evaluate_ground_truth_suite,
    export_validation_reports,
)
from src.web.server import is_ssl_binary_log


def main():
    match_dirs = [root_dir / "data" / "raw", root_dir / "data" / "sample_matches"]
    logs = []
    for d in match_dirs:
        if d.exists():
            for f in sorted(d.iterdir()):
                if is_ssl_binary_log(f):
                    logs.append(f)

    print("=" * 84)
    print("    VALIDAÇÃO EXPERIMENTAL & BENCHMARK CIENTÍFICO - PROBIC/UDESC SSL")
    print("=" * 84)

    benchmarks = []
    for log_file in logs:
        print(f"[*] Benchmarking: {log_file.name}...")
        res = benchmark_log_file(str(log_file), division="B")
        benchmarks.append(res)
        print(
            f"    -> {res.total_snapshots} snapshots em {res.total_time_sec:.3f}s "
            f"({res.throughput_fps:.1f} fps | {res.realtime_speedup:.1f}x tempo real)"
        )

    print("\n[*] Executando validação Ground Truth (Precisão, Revocação, F1-Score)...")
    gt = evaluate_ground_truth_suite()
    ov = gt["overall"]
    print("-" * 84)
    print(f"{'EVENTO':<18} | {'TP':>4} | {'FP':>4} | {'FN':>4} | {'PRECISÃO':>10} | {'REVOCAÇÃO':>10} | {'F1-SCORE':>10}")
    print("-" * 84)
    for cls, m in gt["per_class"].items():
        print(
            f"{cls:<18} | {m['tp']:>4} | {m['fp']:>4} | {m['fn']:>4} | "
            f"{m['precision']:>9.1%} | {m['recall']:>9.1%} | {m['f1_score']:>9.1%}"
        )
    print("-" * 84)
    print(
        f"{'GLOBAL':<18} | {ov['tp']:>4} | {ov['fp']:>4} | {ov['fn']:>4} | "
        f"{ov['precision']:>9.1%} | {ov['recall']:>9.1%} | {ov['f1_score']:>9.1%}"
    )
    print("=" * 84)

    out_md = root_dir / "output" / "benchmark_experimental.md"
    out_csv = root_dir / "output" / "benchmark_experimental.csv"
    export_validation_reports(benchmarks, gt, str(out_md), str(out_csv))
    print(f"\n[+] Relatório experimental salvo em:\n    - {out_md}\n    - {out_csv}")


if __name__ == "__main__":
    main()
