"""
Command Line Interface (CLI) for SSL Tactical Analyzer.
Example:
    python3 -m src.cli --log data/sample_matches/synthetic_match.log.gz --output-dir output/
"""

import argparse
import sys
from pathlib import Path

from src.analyzer import SSLMatchAnalyzer
from src.comparator import compare_match_summaries, format_comparison_table


def main():
    parser = argparse.ArgumentParser(
        description="Sistema de Análise de Dados e Avaliação Tática para a Competição SSL"
    )
    parser.add_argument(
        "--log",
        required=True,
        help="Caminho para o arquivo de log SSL (.log ou .log.gz)",
    )
    parser.add_argument(
        "--division",
        default="B",
        choices=["A", "B", "a", "b"],
        help="Divisão da liga: B (padrão 6v6) ou A (11v11)",
    )
    parser.add_argument(
        "--output-dir",
        default="output",
        help="Diretório onde relatórios HTML e imagens de pitch serão salvos",
    )
    parser.add_argument(
        "--pdf",
        default=None,
        help="Caminho de saída opcional para exportação de relatório executivo em PDF",
    )
    parser.add_argument(
        "--save-pitch-frame",
        type=int,
        default=None,
        help="Índice opcional do snapshot para renderizar imagem PNG do campo 2D",
    )
    parser.add_argument(
        "--export-dataset",
        nargs="?",
        const="AUTO",
        default=None,
        help="Exporta dataset estruturado (frames.csv, robots.csv, events.csv, summary.json). Opcionalmente informe o diretório.",
    )
    parser.add_argument(
        "--compare",
        default=None,
        help="Caminho de uma segunda partida (.log/.log.gz) para comparação tática lado a lado",
    )
    parser.add_argument(
        "--compare-team",
        default="yellow",
        choices=["yellow", "blue"],
        help="Equipe em foco na comparação multi-partidas (yellow ou blue)",
    )

    args = parser.parse_args()

    log_path = Path(args.log)
    if not log_path.exists():
        print(f"Erro: Arquivo de log não encontrado em '{log_path}'", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"[*] Carregando e analisando log: {log_path} (Divisão {args.division.upper()})...")
    analyzer = SSLMatchAnalyzer(division=args.division.upper())
    analyzer.analyze_log_file(str(log_path))

    html_report_path = out_dir / "relatorio_tatico.html"
    summary_text = analyzer.generate_report(output_html_path=str(html_report_path))

    pdf_report_path = Path(args.pdf) if args.pdf else (out_dir / "relatorio_tatico.pdf")
    analyzer.generate_pdf_report(str(pdf_report_path))

    print(summary_text)
    print(f"\n[+] Relatório HTML interativo salvo em: {html_report_path}")
    print(f"[+] Relatório executivo em PDF salvo em: {pdf_report_path}")

    # Export structured dataset if requested
    if args.export_dataset is not None:
        stem = log_path.name.replace(".log.gz", "").replace(".log", "")
        ds_dir = (
            Path("data/processed") / stem
            if args.export_dataset == "AUTO"
            else Path(args.export_dataset)
        )
        ds_info = analyzer.export_structured_dataset(str(ds_dir))
        print(f"[+] Dataset estruturado ({ds_info['total_frames']} quadros) salvo em: {ds_info['output_dir']}")

    # Compare against second match if requested
    if args.compare is not None:
        comp_path = Path(args.compare)
        if not comp_path.exists():
            print(f"Erro: Partida de comparação não encontrada em '{comp_path}'", file=sys.stderr)
            sys.exit(1)
        print(f"\n[*] Processando partida de comparação: {comp_path}...")
        analyzer_b = SSLMatchAnalyzer(division=args.division.upper())
        analyzer_b.analyze_log_file(str(comp_path))
        comparison = compare_match_summaries(
            analyzer.get_summary_dict(),
            analyzer_b.get_summary_dict(),
            team_focus=args.compare_team,
        )
        print("\n" + format_comparison_table(comparison))

    # Export keyframe if requested or if snapshots exist
    if args.save_pitch_frame is not None:
        png_path = out_dir / f"pitch_frame_{args.save_pitch_frame}.png"
        analyzer.export_keyframe_pitch(args.save_pitch_frame, str(png_path))
        print(f"[+] Imagem 2D do campo salva em: {png_path}")
    elif len(analyzer.snapshots) > 0:
        # Save middle frame by default
        mid = len(analyzer.snapshots) // 2
        png_path = out_dir / "pitch_overview.png"
        analyzer.export_keyframe_pitch(mid, str(png_path))
        print(f"[+] Imagem 2D do campo (overview frame #{mid}) salva em: {png_path}")


if __name__ == "__main__":
    main()
