#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rhBatch412: no-op sentinel that re-queues a build after the Actions stall.

Edits no source file. Marks that the chain reached batch412 so a fresh run can be
observed in snapshot/diag branches.
"""
import os
import sys

MARK = "rh-batch412"


def main():
    print("[batch412] sentinel " + MARK + " cwd=" + os.getcwd())
    print("[batch412] DONE")


if __name__ == "__main__":
    main()
