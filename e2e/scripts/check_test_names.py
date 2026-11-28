#!/usr/bin/env python3
"""Fails when a Robot test case name does not contain the word "should" (case-insensitive).

Run before the suite (run.ps1 / run.sh / CI). Uses Robot's own parser, so templates, tags and
`*** Test Cases ***` sections are read exactly as robot reads them.
"""
import sys
from pathlib import Path

from robot.api import TestSuiteBuilder

TESTS = Path(__file__).resolve().parents[1] / "tests"


def main() -> int:
    suite = TestSuiteBuilder().build(str(TESTS))
    names = [t.name for t in suite.all_tests]
    bad = [n for n in names if "should" not in n.lower()]
    if not names:
        print("No test cases found in", TESTS)
        return 1
    if bad:
        print('Every Robot test name must contain the word "should". Offenders:')
        for n in bad:
            print("  -", n)
        return 1
    print(f'OK: all {len(names)} test names contain "should"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
