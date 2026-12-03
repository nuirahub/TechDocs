"""Command-line interface:  python -m techdocs <command>"""

from __future__ import annotations

import argparse
import logging
import sys
from contextlib import closing
from pathlib import Path

from dotenv import load_dotenv

from techdocs.config import DEFAULT_CONFIG, Settings, load_settings
from techdocs.errors import TechDocsError
from techdocs.pipeline import Pipeline, build_services, stage_table, summarize
from techdocs.qa.answer import Answerer
from techdocs.qa.preview import render_evidence


def _settings(args: argparse.Namespace) -> Settings:
    settings = load_settings(args.config)
    if args.llm:
        settings.llm.provider = args.llm
    if args.model:
        settings.llm.model = args.model
    return settings


def _pdfs(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        files.extend(sorted(path.glob("*.pdf")) if path.is_dir() else [path])
    if not files:
        raise TechDocsError(f"No PDF files found in: {', '.join(map(str, paths))}")
    return files


def cmd_stages(args: argparse.Namespace) -> int:
    print(f"{'group':<11} {'stage':<18} {'mode':<5} note")
    for row in stage_table(_settings(args)):
        print(f"{row.group:<11} {row.name:<18} {row.mode:<5} {row.note}")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    settings = _settings(args)
    services = build_services(settings, record=args.record)
    with closing(services.store):
        pipeline = Pipeline(settings, services)
        for path in _pdfs(args.paths):
            summary = summarize(pipeline.run(path))
            print(
                f"\n{summary.file}: {summary.pages} page{'s' * (summary.pages != 1)}, "
                f"{summary.entities} entities, "
                f"{summary.relations} relations, {summary.grounded} grounded, "
                f"{summary.ungrounded} ungrounded"
            )
            for step in summary.trace:
                timing = f"{step['seconds']:>7.3f}s"
                print(f"  {step['stage']:<18} {step['mode']:<5} {timing}  {step['note']}")
        print(f"\nGraph: {services.store.stats()}")
        return 0


def cmd_ask(args: argparse.Namespace) -> int:
    settings = _settings(args)
    services = build_services(settings, record=args.record)
    with closing(services.store):
        answer = Answerer(services.store, services.llm, settings).ask(args.question)
        print(f"\n{answer.answer}\n")
        if answer.source == "graph":
            print("  (graph answer, no LLM; recorded questions: python -m techdocs questions)\n")
        for n, citation in enumerate(answer.citations, start=1):
            box = ", ".join(f"{v:.0f}" for v in citation.bbox.as_list())
            print(f"  [{n}] {citation.label} — {citation.file}, page {citation.page}, bbox ({box})")
            print(f'      "{citation.quote}"')
            if args.preview:
                out = args.preview / f"citation_{n}.png"
                render_evidence(Path(citation.path), citation.page, citation.bbox, out)
                print(f"      preview: {out}")
        if not answer.citations:
            print("  (no citations)")
        return 0


def cmd_questions(args: argparse.Namespace) -> int:
    settings = _settings(args)
    services = build_services(settings)
    with closing(services.store):
        if not services.store.stats()["documents"]:
            print(
                "The graph is empty; ingest the samples first:  python -m techdocs ingest samples/"
            )
            return 0
        answerer = Answerer(services.store, services.llm, settings)
        questions = answerer.recorded_questions(settings.llm.recordings_dir)
    if not questions:
        print(f"No recorded questions for {settings.llm.model}.")
        return 0
    print(f"Questions with a recorded answer from {settings.llm.model}:")
    for question in questions:
        print(f"  {question}")
    return 0


def cmd_graph(args: argparse.Namespace) -> int:
    services = build_services(_settings(args))
    with closing(services.store):
        facts = services.store.find(args.name)
        if not facts:
            print(f"No entity matching '{args.name}'.")
            return 1
        for fact in facts:
            where = f"{fact.file}, page {fact.evidence.page}" if fact.evidence else "ungrounded"
            print(f"\n{fact.type}: {fact.label()}  ({where})")
            for r in fact.relations:
                arrow = (
                    f"--{r.type}--> {r.other_name}"
                    if r.direction == "out"
                    else (f"<--{r.type}-- {r.other_name}")
                )
                print(f"  {arrow}")
        return 0


def cmd_evaluate(args: argparse.Namespace) -> int:
    from techdocs.evaluation.metrics import REPORT, format_metric
    from techdocs.evaluation.runner import run_evaluation

    configs = [args.baseline, *args.candidate]
    if args.model:
        raise TechDocsError("evaluate compares configs; set the model in each config file")
    summary = run_evaluation(
        configs,
        args.ground_truth,
        args.out,
        llm_provider=args.llm,
        record=args.record,
        files=args.files,
    )
    if not summary:
        print(f"No ground truth found in {args.ground_truth}; nothing evaluated.")
        return 0
    widths = {label: max(14, len(label)) + 2 for label in summary}
    print(f"\n{'metric':<20}" + "".join(f"{label:>{widths[label]}}" for label in summary))
    for metric, _, _ in REPORT:
        cells = "".join(
            f"{format_metric(summary[label], metric):>{widths[label]}}" for label in summary
        )
        print(f"{metric:<20}{cells}")
    return 0


def cmd_evaluate_qa(args: argparse.Namespace) -> int:
    from techdocs.evaluation.metrics import format_metric
    from techdocs.evaluation.qa import QA_REPORT, run_qa_evaluation

    summary, scores = run_qa_evaluation(
        args.config, args.questions, args.ground_truth, args.out, llm_provider=args.llm
    )
    if not scores:
        print(f"No questions found in {args.questions}; nothing evaluated.")
        return 0
    print()
    for score in scores:
        verdict = "ok   " if score.correct else "WRONG"
        print(f"{verdict} [{score.source}] {score.question}")
        problems = [f"missing {p!r}" for p in score.missing] + [
            f"should not say {p!r}" for p in score.wrong
        ]
        citations = (
            f"citations {score.relevant_citations}/{score.citations} relevant, "
            f"claims {score.supported_claims}/{score.claims} supported"
        )
        print(f"      {citations}" + (f"; {', '.join(problems)}" if problems else ""))
    print()
    for metric, numerator, denominator in QA_REPORT:
        value = (
            format_metric(summary, metric, numerator, denominator)
            if numerator
            else str(summary[metric])
        )
        print(f"{metric:<20}{value:>16}")
    return 0


def cmd_api(args: argparse.Namespace) -> int:
    import uvicorn

    from techdocs.api.app import create_app

    uvicorn.run(create_app(_settings(args)), host=args.host, port=args.port)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    import uvicorn

    from techdocs.api.app import create_app
    from techdocs.demo import ensure_evaluation, ensure_graph

    if args.llm == "gemini" or args.record:
        raise TechDocsError("the demo replays recorded answers only; use `ask` for a live model")
    settings = _settings(args)
    settings.llm.provider = "recorded"
    if not args.prepare_only and not (args.web / "index.html").exists():
        raise TechDocsError(f"No web build in {args.web}; run:  cd web && npm ci && npm run build")
    ensure_graph(settings, args.samples)
    data_dir = settings.storage.path.parent
    candidates = sorted((args.config.parent / "candidates").glob("*.yaml"))
    evaluation = data_dir / "evaluation.json"
    ensure_evaluation(
        evaluation,
        [args.config, *candidates],
        args.ground_truth,
        data_dir / "eval",
        questions=args.questions,
    )
    if args.prepare_only:
        print(f"Demo data ready in {data_dir}: the graph and the benchmark.")
        return 0
    app = create_app(settings, web_dir=args.web, read_only=True, evaluation_path=evaluation)
    print(f"Demo at http://{args.host}:{args.port}  (read-only, recorded answers)")
    uvicorn.run(app, host=args.host, port=args.port)
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from techdocs.mcp_server import create_server

    # stdout carries the protocol; logs go to stderr (see main).
    create_server(_settings(args)).run("stdio")
    return 0


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="pipeline config")
    common.add_argument("--llm", choices=["recorded", "gemini"], help="override the LLM provider")
    common.add_argument("--model", help="override the live LLM model, e.g. gemini-3.7-flash")
    common.add_argument(
        "--record", action="store_true", help="save live LLM responses for offline replay"
    )
    common.add_argument("-v", "--verbose", action="store_true")

    parser = argparse.ArgumentParser(prog="techdocs", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("stages", parents=[common], help="list pipeline stages and their modes")

    ingest = commands.add_parser("ingest", parents=[common], help="ingest PDF files or folders")
    ingest.add_argument("paths", nargs="+", type=Path)

    ask = commands.add_parser("ask", parents=[common], help="ask a question over the graph")
    ask.add_argument("question")
    ask.add_argument("--preview", type=Path, help="folder for cropped citation previews")

    commands.add_parser(
        "questions", parents=[common], help="list questions that have a recorded answer"
    )

    graph = commands.add_parser("graph", parents=[common], help="show an entity and its relations")
    graph.add_argument("name")

    evaluate = commands.add_parser("evaluate", parents=[common], help="benchmark configurations")
    evaluate.add_argument("--baseline", type=Path, default=DEFAULT_CONFIG)
    evaluate.add_argument("--candidate", type=Path, action="append", default=[])
    evaluate.add_argument("--ground-truth", type=Path, default=Path("eval/ground_truth.jsonl"))
    evaluate.add_argument("--out", type=Path, default=Path("eval_results"))
    evaluate.add_argument(
        "--files", nargs="+", metavar="FILE", help="evaluate only these documents (file names)"
    )

    evaluate_qa = commands.add_parser(
        "evaluate-qa", parents=[common], help="score answers and citations against eval/qa.jsonl"
    )
    evaluate_qa.add_argument("--questions", type=Path, default=Path("eval/qa.jsonl"))
    evaluate_qa.add_argument("--ground-truth", type=Path, default=Path("eval/ground_truth.jsonl"))
    evaluate_qa.add_argument("--out", type=Path, default=Path("eval_results"))

    api = commands.add_parser("api", parents=[common], help="run the HTTP API")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)

    demo = commands.add_parser(
        "demo", parents=[common], help="serve the read-only web demo on the samples"
    )
    demo.add_argument("--samples", type=Path, default=Path("samples"))
    demo.add_argument("--ground-truth", type=Path, default=Path("eval/ground_truth.jsonl"))
    demo.add_argument("--questions", type=Path, default=Path("eval/qa.jsonl"))
    demo.add_argument("--web", type=Path, default=Path("web/dist"), help="built web app")
    demo.add_argument("--host", default="127.0.0.1")
    demo.add_argument("--port", type=int, default=8000)
    demo.add_argument(
        "--prepare-only",
        action="store_true",
        help="build the graph and the benchmark, then exit (for an image or an install script)",
    )

    commands.add_parser(
        "mcp", parents=[common], help="serve the graph to AI assistants over MCP (stdio)"
    )

    handlers = {
        "stages": cmd_stages,
        "ingest": cmd_ingest,
        "ask": cmd_ask,
        "questions": cmd_questions,
        "graph": cmd_graph,
        "evaluate": cmd_evaluate,
        "evaluate-qa": cmd_evaluate_qa,
        "api": cmd_api,
        "demo": cmd_demo,
        "mcp": cmd_mcp,
    }
    for name, handler in handlers.items():
        commands.choices[name].set_defaults(handler=handler)
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    # Windows consoles default to a legacy code page; datasheets contain units like m³ and °C.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)-5s %(message)s",
    )
    try:
        return args.handler(args)
    except TechDocsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
