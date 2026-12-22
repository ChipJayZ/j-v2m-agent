"""Command line interface for the public J V2M agent."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .core import Jv2mAgent, Jv2mError


def _read_json(path: str) -> dict:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    try:
        value = json.loads(text)
    except json.JSONDecodeError as error:
        raise Jv2mError(f"invalid JSON: {error.msg}") from error
    if not isinstance(value, dict):
        raise Jv2mError("JSON input must be an object")
    return value


def _agent(args: argparse.Namespace) -> Jv2mAgent:
    return Jv2mAgent(args.state_dir)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jv2m", description="J V2M commercial diagnosis and AI landing agent")
    parser.add_argument("--state-dir", help="local case directory; defaults to JV2M_STATE_DIR or ~/.j-v2m/cases")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser('demo', help='replay a fictional case with a rejected draft and an interactive trace')
    infer = sub.add_parser('infer', help='run a specialist step via a local chat server')
    infer.add_argument('case_id')
    infer.add_argument('step', choices=['diagnose', 'discover', 'land', 'weekly-brief', 'pilot', 'review-feedback'])
    infer.add_argument('--model', required=True, help='name of a locally installed chat model')
    infer.add_argument('--port', type=int, default=11434)
    infer.add_argument('--sources', help='weekly JSON file containing a sources list')

    rank = sub.add_parser('rank', help='prioritize pilots from a weekly brief or a candidate list')
    source = rank.add_mutually_exclusive_group(required=True)
    source.add_argument('--case-id', help='read the saved weekly brief')
    source.add_argument('--input', help='JSON file or - for stdin')
    rank.add_argument('--profile', help='local preference and constraint JSON')
    rank.add_argument('--history', action='store_true', help='attach local references and cautions')

    remember = sub.add_parser('remember', help='store one private knowledge note or case')
    remember.add_argument('--input', required=True, help='JSON file or - for stdin')
    recall = sub.add_parser('recall', help='search private notes and saved cases locally')
    recall.add_argument('--query', required=True)
    recall.add_argument('--industry', default='')
    recall.add_argument('--limit', type=int, default=5)

    trace = sub.add_parser('trace', help='render the local trace dashboard for one case or all cases')
    trace.add_argument('case_id', nargs='?')
    trace.add_argument('--output', help='local .html path')

    init = sub.add_parser("init", help="create a case from a JSON object")
    init.add_argument("--input", required=True, help="JSON file, or - for stdin")

    run = sub.add_parser("run", help="run diagnosis, landing, and pilot design")
    run.add_argument("case_id")

    update = sub.add_parser("update", help="add missing case facts before the pilot starts")
    update.add_argument("case_id")
    update.add_argument("--input", required=True, help="JSON file, or - for stdin")

    feedback = sub.add_parser("feedback", help="record one observed signal")
    feedback.add_argument("case_id")
    feedback.add_argument("--input", required=True, help="JSON file, or - for stdin")

    approve = sub.add_parser("approve", help="record approval; it does not perform the external action")
    approve.add_argument("case_id")
    approve.add_argument("kind", choices=["external_contact", "publish", "spend_money", "persistent_data_write"])

    for name in ("decide", "get", "report"):
        command = sub.add_parser(name)
        command.add_argument("case_id")

    export = sub.add_parser("export", help="export a public Markdown report")
    export.add_argument("case_id")
    export.add_argument("--output", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == 'demo':
            from .demo import replay
            print(json.dumps(replay(args.state_dir), ensure_ascii=False, indent=2))
            return 0
        agent = _agent(args)
        if args.command == 'rank':
            from .opportunities import rank
            if args.input == args.profile == '-':
                raise Jv2mError('only one input can use stdin')
            result = rank(agent, case_id=args.case_id, history=args.history,
                          data=_read_json(args.input) if args.input else None,
                          profile=_read_json(args.profile) if args.profile else None)
        elif args.command == 'remember':
            from .memory import remember
            result = remember(agent, _read_json(args.input))
        elif args.command == 'recall':
            from .memory import recall, records
            result = recall(records(agent), args.query, args.industry, args.limit)
        elif args.command == 'infer':
            from .local_model import LocalChat
            sources = _read_json(args.sources).get('sources') if args.sources else None
            if args.step == 'weekly-brief' and (not isinstance(sources, list) or not sources):
                raise Jv2mError('weekly-brief needs --sources with source snapshots')
            state = agent.execute_skill(args.case_id, args.step, LocalChat(args.model, args.port), sources=sources)
            result = {key: state[key] for key in ('case_id', 'status')}
            result['artifact'] = state['artifacts'][-1]['content']
        elif args.command == 'trace':
            from .dashboard import dashboard
            result = dashboard(agent, args.case_id, args.output)
        elif args.command == "init":
            result = agent.init(_read_json(args.input))
        elif args.command == "run":
            result = agent.run(args.case_id)
        elif args.command == "update":
            result = agent.update_case(args.case_id, _read_json(args.input))
        elif args.command == "feedback":
            result = agent.add_feedback(args.case_id, _read_json(args.input))
        elif args.command == "approve":
            result = agent.approve(args.case_id, args.kind)
        elif args.command == "decide":
            result = agent.decide(args.case_id)
        elif args.command == "get":
            result = agent.get(args.case_id)
        elif args.command == "report":
            result = agent.report(args.case_id)
        elif args.command == "export":
            Path(args.output).write_text(agent.export_markdown(args.case_id), encoding="utf-8")
            result = {"output": str(Path(args.output).resolve()), "case_id": args.case_id}
        else:
            parser.error(f"unknown command: {args.command}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, OSError) as error:
        print(json.dumps({"error": type(error).__name__, "message": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
