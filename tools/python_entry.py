"""Подключает пакеты проекта для встроенного Python, игнорирующего PYTHONPATH."""
from pathlib import Path
import runpy
import sys

PROJECT = Path(__file__).resolve().parents[1]
BACKEND = PROJECT / "backend"
PACKAGES = BACKEND / ".venv/Lib/site-packages"
if PACKAGES.exists():
    sys.path.insert(0, str(PACKAGES))
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(PROJECT))
sys.dont_write_bytecode = True
if len(sys.argv) < 3 or sys.argv[1] != "-m":
    raise SystemExit("Usage: python tools/python_entry.py -m MODULE [arguments]")
module = sys.argv[2]
sys.argv = [module, *sys.argv[3:]]
runpy.run_module(module, run_name="__main__", alter_sys=True)
