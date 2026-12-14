#!/usr/bin/env python3
"""Run the four-trial SSVEP block practice without triggers or saved data."""

import sys

from ssvep_block_main import main


if __name__ == "__main__":
    sys.exit(main(["--practice", *sys.argv[1:]]))
