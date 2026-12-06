# SPDX-License-Identifier: MPL-2.0
"""Run the original E19 external probes against their portable review inputs."""
import argparse
import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
PREDICTION = HERE / "prediction"


def first_reply():
    sys.path.insert(0, str(PREDICTION))
    import verify

    verify.AUDIT = HERE
    sys.argv = [str(PREDICTION / "verify.py"), "--probe-only"]
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        verify.main()
    results = json.loads(output.getvalue())
    result = results["first_replies"]
    assert result["sends_with_expectation"] == 29
    assert round(result["brier"]["with_expectation"], 5) == 0.23081
    print(output.getvalue(), end="")


def expiry():
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory) / "source" / "prediction"
        work.mkdir(parents=True)
        for source in PREDICTION.glob("*.py"):
            shutil.copyfile(source, work / source.name)
        for protocol in ["freshness-protocol.md", "freshness-bank.md"]:
            shutil.copyfile(PREDICTION / (protocol + ".txt"), work / protocol)
        output = work / "result.json"
        subprocess.run([sys.executable, str(work / "freshness.py"),
                        str(PREDICTION / "freshness-receipts.jsonl.gz"), str(output)], check=True)
        if output.read_bytes() != (PREDICTION / "freshness-results.json").read_bytes():
            raise ValueError("Fitted results differ from the archived JSON in this numerical environment.")
        print("The six fits reproduce the archived results byte for byte.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["reply", "expiry"])
    args = parser.parse_args()
    if args.task == "reply":
        first_reply()
    else:
        expiry()
