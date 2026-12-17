#!/usr/bin/env python3
"""옛 이름 — tools/set_domain.py 를 그대로 부릅니다(호환용)."""
import runpy, sys
from pathlib import Path

target = Path(__file__).resolve().parent / "set_domain.py"
sys.argv[0] = str(target)
runpy.run_path(str(target), run_name="__main__")
