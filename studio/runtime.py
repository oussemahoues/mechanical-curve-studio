"""Resolve resources and writable default paths without changing the caller's CWD."""
from pathlib import Path
import sys

SOURCE_ROOT = Path(__file__).resolve().parents[1]


def frozen():
    return bool(getattr(sys, 'frozen', False))


def app_root():
    return Path(sys.executable).resolve().parent if frozen() else SOURCE_ROOT


def work_root():
    return app_root() if frozen() else Path.cwd()


def examples_root():
    return app_root() / 'examples'
