# SPDX-License-Identifier: MPL-2.0
"""Read the Linux process I/O accounting used by the publication benchmarks."""
from pathlib import Path


def process_io():
    lines = Path("/proc/self/io").read_text().splitlines()
    return {key: int(value) for key, value in (line.split(":", 1) for line in lines)}
