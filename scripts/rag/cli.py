#!/usr/bin/env python3
"""Mnemosyneum RAG CLI (ADR-0036, Sprint 011).

The actual work performed by `mnemo search`/`ask`/`rag`/`voice` jobs
(scripts/mnemo dispatches to this file for the "rag" job kind, instead
of handing off to a Coding Agent -- a RAG query is not a coding task,
so ADR-0023's Agent Interface is deliberately not used here). Writes
its own phase/report files when given a job directory, using the exact
same protocol Coding Agent briefs use (docs/architecture/COMMAND-CENTER.md),
so `mnemo status`/`logs`/`report` work identically for every job kind.

Usage:
  cli.py search <query> [--sammlung S] [--top-k N] [--privat] [--job-dir DIR]
  cli.py ask <question> [--sammlung S] [--top-k N] [--privat] [--job-dir DIR]

--privat bezieht private Wissensobjekte ein (ADR-0106) -- nur fuer den
Eigentuemer; ohne den Schalter bleiben sie wie ueberall ausgeblendet.
  cli.py index [--sammlung S] [--force] [--job-dir DIR]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import core, voice


def _phase(job_dir: Optional[str], name: str) -> None:
    if job_dir:
        Path(job_dir, "phase").write_text(name)


def _report(job_dir: Optional[str], text: str) -> None:
    if job_dir:
        Path(job_dir, "report.md").write_text(text)


def cmd_search(args) -> int:
    _phase(args.job_dir, "ANALYSE")
    hits = core.search(args.query, sammlung=args.sammlung, top_k=args.top_k, include_private=args.privat)
    _phase(args.job_dir, "IMPLEMENTIERUNG")
    if not hits:
        print("Keine relevanten Treffer in der Wissensbasis gefunden.")
        _report(args.job_dir, f"# Suche: {args.query}\n\nKeine relevanten Treffer gefunden.\n")
        _phase(args.job_dir, "ABSCHLUSS")
        return 0
    lines = [f"# Suche: {args.query}\n"]
    for i, h in enumerate(hits, 1):
        block = f"{i}. [{h.score:.3f}] {h.title} ({h.source_uri})\n   {h.chunk_text[:200]}"
        print(block)
        lines.append(block)
    _report(args.job_dir, "\n\n".join(lines) + "\n")
    _phase(args.job_dir, "ABSCHLUSS")
    return 0


def cmd_ask(args) -> int:
    _phase(args.job_dir, "ANALYSE")
    _phase(args.job_dir, "PLANUNG")

    # Streaming by default (Sprint 013, ADR-0045, Prioritaet 2): a
    # background job's stdout is exactly job.log, so streaming tokens
    # here means `mnemo logs <id> -f` shows the answer appearing live,
    # not just a completed block once the whole thing finishes --
    # "die Antwort soll sofort beginnen" applies just as much to a log
    # file being tailed as to an attached terminal. --no-stream exists
    # for scripting against the final text only.
    _phase(args.job_dir, "IMPLEMENTIERUNG")
    if args.no_stream:
        result = core.answer(args.question, top_k=args.top_k, sammlung=args.sammlung, include_private=args.privat)
        answer_text, hits = result["answer"], result["hits"]
        print(answer_text)
    else:
        answer_text = ""
        hits = []
        for event in core.answer_stream(args.question, top_k=args.top_k, sammlung=args.sammlung,
                                        include_private=args.privat):
            if event["type"] == "chunk":
                print(event["text"], end="", flush=True)
            elif event["type"] == "done":
                answer_text, hits = event["answer"], event["hits"]
                # Ohne Treffer kommt kein einziger "chunk", nur der feste
                # Hinweistext im "done"-Ereignis -- der muss trotzdem
                # erscheinen, sonst sieht man nur "Quellen: Keine." (gefunden
                # beim VM-Probelauf mit leerer Wissensbasis, ADR-0110).
                if not hits:
                    print(answer_text, end="")
        print()

    footer = core.format_sources_footer(hits) if hits else "\n\n## Quellen\n\nKeine.\n"
    print(footer)
    _report(args.job_dir, f"# Frage: {args.question}\n\n## Antwort\n\n{answer_text}\n{footer}\n")
    _phase(args.job_dir, "ABSCHLUSS")
    return 0


def cmd_status(args) -> int:
    import requests

    print(f"{'Sammlung':<16} {'Punkte':>8}")
    for name in core.SAMMLUNGEN:
        r = requests.get(f"{core.QDRANT_URL}/collections/{name}")
        if r.status_code == 404:
            print(f"{name:<16} {'(keine Collection)':>8}")
            continue
        count = r.json()["result"]["points_count"]
        print(f"{name:<16} {count:>8}")
    return 0


def cmd_voice(args) -> int:
    _phase(args.job_dir, "ANALYSE")
    audio_in = Path(args.audio_file)
    if not audio_in.exists():
        print(f"Audiodatei nicht gefunden: {audio_in}")
        _report(args.job_dir, f"# Sprachdialog\n\nAudiodatei nicht gefunden: {audio_in}\n")
        _phase(args.job_dir, "ABSCHLUSS")
        return 1

    job_dir = Path(args.job_dir) if args.job_dir else audio_in.parent
    audio_out = job_dir / "antwort.wav"

    _phase(args.job_dir, "PLANUNG")
    try:
        result = voice.run_voice_dialog(audio_in, audio_out)
    except Exception as exc:
        print(f"Sprachdialog fehlgeschlagen: {exc}")
        _report(args.job_dir, f"# Sprachdialog\n\nFehlgeschlagen: {exc}\n")
        _phase(args.job_dir, "ABSCHLUSS")
        return 1
    _phase(args.job_dir, "IMPLEMENTIERUNG")

    sources = "\n".join(f"- {s}" for s in result["sources"]) or "Keine."
    report = (
        f"# Sprachdialog\n\n"
        f"**Erkannte Frage (STT):** {result['question']}\n\n"
        f"**Antwort:** {result['answer']}\n\n"
        f"**Quellen:**\n{sources}\n\n"
        f"**Antwort-Audio:** {result['audio_out']}\n"
    )
    print(report)
    _report(args.job_dir, report)
    _phase(args.job_dir, "ABSCHLUSS")
    return 0


def cmd_index(args) -> int:
    _phase(args.job_dir, "ANALYSE")
    _phase(args.job_dir, "IMPLEMENTIERUNG")
    results = core.index_all(sammlung=args.sammlung, force=args.force)
    _phase(args.job_dir, "TESTS")
    indexed = [r for r in results if r["status"] == "indexed"]
    failed = [r for r in results if r["status"].startswith("failed")]
    skipped = [r for r in results if r["status"].startswith("skipped")]
    removed = [r for r in results if r["status"] == "removed"]
    payload_only = [r for r in results if r["status"] == "payload_updated"]  # ADR-0106
    summary = (
        f"# Embedding-Indexierung\n\n"
        f"- Indexiert: {len(indexed)} ({sum(r['chunks'] for r in indexed)} Chunks)\n"
        f"- Nur Metadaten aktualisiert: {len(payload_only)}\n"
        f"- Übersprungen: {len(skipped)}\n"
        f"- Fehlgeschlagen: {len(failed)}\n"
        f"- Veraltete Punkte entfernt (superseded): {len(removed)}\n\n"
        f"## Details\n\n" + "\n".join(f"- {r['id']}: {r['status']}" for r in results)
    )
    print(summary)
    _report(args.job_dir, summary + "\n")
    _phase(args.job_dir, "ABSCHLUSS")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-dir", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search")
    p_search.add_argument("query")
    p_search.add_argument("--sammlung", default=None)
    p_search.add_argument("--top-k", type=int, default=5)
    p_search.add_argument("--privat", action="store_true", help="private Wissensobjekte einbeziehen (nur Eigentuemer, ADR-0106)")
    p_search.set_defaults(func=cmd_search)

    p_ask = sub.add_parser("ask")
    p_ask.add_argument("question")
    p_ask.add_argument("--sammlung", default=None)
    p_ask.add_argument("--top-k", type=int, default=5)
    p_ask.add_argument("--privat", action="store_true", help="private Wissensobjekte einbeziehen (nur Eigentuemer, ADR-0106)")
    p_ask.add_argument("--no-stream", action="store_true", help="wait for the full answer instead of streaming tokens")
    p_ask.set_defaults(func=cmd_ask)

    p_index = sub.add_parser("index")
    p_index.add_argument("--sammlung", default=None)
    p_index.add_argument("--force", action="store_true")
    p_index.set_defaults(func=cmd_index)

    p_status = sub.add_parser("status")
    p_status.set_defaults(func=cmd_status)

    p_voice = sub.add_parser("voice")
    p_voice.add_argument("audio_file")
    p_voice.set_defaults(func=cmd_voice)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
