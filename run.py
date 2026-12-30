"""Start the dashboard:   python run.py
Test every data source:  python run.py --check
"""
import argparse
import os
import shutil
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def use_project_environment() -> None:
    """If setup created .venv, use it automatically, so no 'activate' step is needed."""
    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if python.exists() and Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        try:
            sys.exit(subprocess.call([str(python), str(ROOT / "run.py"), *sys.argv[1:]]))
        except KeyboardInterrupt:
            sys.exit(0)


def main() -> None:
    use_project_environment()
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or newer is needed. See README.md.")
    try:
        import uvicorn

        from app import panels, scheduler
        from app.api import create_app
        from app.config import ENV_FILE, db_path, load_config, setup_logging
        from app.db import Database
        from app.timeutil import utcnow
    except ImportError as error:
        sys.exit(f"A package is missing ({error.name}). Follow 'Setup' in README.md.")

    parser = argparse.ArgumentParser(description="Gold macro dashboard")
    parser.add_argument("--check", action="store_true", help="fetch every source once and report")
    parser.add_argument("--port", type=int)
    args = parser.parse_args()

    if not ENV_FILE.exists():
        shutil.copy(ROOT / ".env.example", ENV_FILE)
        print("Created a .env file. Paste your FRED key into it, then restart.")
    setup_logging()
    config = load_config()
    db = Database(db_path())

    if args.check:
        for name, (fetcher, _) in scheduler.intervals(config).items():
            scheduler.run_source(db, config, name, fetcher)
            status = db.statuses()[name]
            print(f"{'OK    ' if not status['last_error'] else 'FAILED'} {name}"
                  + (f": {status['last_error'][:300]}" if status["last_error"] else ""))
        return

    port = args.port or config["server"]["port"]
    snapshot = (lambda: panels.save_snapshot(db, config, utcnow()),
                timedelta(minutes=config["refresh"]["snapshot_minutes"]))
    jobs = scheduler.start(db, config, extra_jobs={"snapshot": snapshot})
    print(f"\n  Dashboard running at  http://127.0.0.1:{port}\n  Press Ctrl+C to stop.\n")
    try:
        uvicorn.run(create_app(db, config), host="127.0.0.1", port=port, log_level="warning")
    finally:
        jobs.shutdown(wait=False)


if __name__ == "__main__":
    main()
