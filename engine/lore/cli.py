"""Command-line entry points: lore <command>."""
from __future__ import annotations

import argparse
import sys


def cmd_ping(args: argparse.Namespace) -> int:
    from .engine import gateway
    print("model says:", gateway.ping())
    print("usage:", gateway.cap_status())
    return 0


def cmd_usage(args: argparse.Namespace) -> int:
    from .engine import gateway
    print(gateway.cap_status())
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    from . import config
    from .communication.app import is_local_host
    host = config.env("HOST", "127.0.0.1")
    port = int(config.env("PORT", "8000"))
    if not is_local_host(host) and not config.env("DEMO_PASSCODE"):
        print(f"Refusing to start on {host}: set DEMO_PASSCODE when HOST is not 127.0.0.1.")
        return 2
    if config.store_kind() in ("s3", "lake"):
        from .storage import get_store
        try:
            st = get_store()
            st.s3.head_bucket(Bucket=st.bucket)
        except Exception as e:
            print(f"Cannot reach the lake at {config.env('LORE_S3_ENDPOINT')}: {type(e).__name__}. Start the RustFS "
                  "container (lore-coldstart's lore-objects), or set LORE_STORE=local in .env.")
            return 3
        print(f"Record store: RustFS lake, bucket {config.env('LORE_S3_BUCKET', 'lore-demo')}.")
    if not config.WEB_DIST.exists():
        print("Note: web/dist is missing; run make serve (it builds the interface first).")
    uvicorn.run("lore.communication.app:app", host=host, port=port, log_level="info")
    return 0


def cmd_upload_lake(args: argparse.Namespace) -> int:
    from .storage.s3 import upload_records
    r = upload_records()
    print(r)
    return 1 if r["mismatched"] else 0


def cmd_seed_servicenow(args: argparse.Namespace) -> int:
    from .collection import servicenow
    print(servicenow.seed())
    return 0


def cmd_seed_itsi(args: argparse.Namespace) -> int:
    from .collection import itsi
    print(itsi.seed())
    return 0


def cmd_seed_sources(args: argparse.Namespace) -> int:
    from .collection import itsi, pagerduty, servicenow, slack
    for mod in (servicenow, itsi, pagerduty, slack):
        print(mod.__name__.rsplit(".", 1)[-1], mod.seed())
    return 0


def cmd_seed_estate(args: argparse.Namespace) -> int:
    from .collection import estate
    print(estate.seed())
    return 0


def cmd_load_estate(args: argparse.Namespace) -> int:
    """Each estate source's newest pull through its adapter (the AI writes one only when it's missing or the load
    calls for it); one line per source, the report kept in the lake."""
    from .collection import adapters
    from .engine import adapter_builder
    names = args.sources or list(adapters.SOURCES)
    for s in names:
        r = adapter_builder.load(s)
        print(f"{s}: {'ok' if r['ok'] else 'NOT OK'}; adapter {r['adapter']}"
              f"{' (new, %d drafts)' % r['drafts'] if r['new_adapter'] else ''}; nodes {r['counts']['nodes']}; "
              f"edges {r['counts']['edges']}; still to settle: {r['why'] or 'nothing'}; kept in {r['kept_in']}")
    return 0


COMMANDS: dict[str, tuple] = {
    "seed-estate": (cmd_seed_estate, "write one pull of the estate feeds (CMDB, ITSI, Workday, PagerDuty) into the lake"),
    "load-estate": (cmd_load_estate, "map each estate source's newest pull through its adapter and check the load"),
    "seed-sources": (cmd_seed_sources, "write every faux source (ServiceNow, ITSI, PagerDuty, Slack) into the lake"),
    "seed-itsi": (cmd_seed_itsi, "write the demo episodes into the faux ITSI in the lake"),
    "seed-servicenow": (cmd_seed_servicenow, "write the demo tickets into the faux ServiceNow in the lake"),
    "upload-lake": (cmd_upload_lake, "copy data/records/ into the RustFS (S3) lake"),
    "serve": (cmd_serve, "serve the interface and the API on HOST:PORT"),
    "ping": (cmd_ping, "one small model call to check the key"),
    "usage": (cmd_usage, "model calls and tokens used so far"),
}


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="lore")
    sub = p.add_subparsers(dest="command", required=True)
    for name, (fn, help_) in COMMANDS.items():
        sp = sub.add_parser(name, help=help_)
        sp.set_defaults(fn=fn)
        if name == "load-estate":
            sp.add_argument("sources", nargs="*", help="the sources to load (default: all)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.fn is not cmd_serve:   # the server sets itself up when it starts
        from .observability import telemetry
        telemetry.setup()
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
