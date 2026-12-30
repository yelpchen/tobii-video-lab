"""Suggest the next BIDS label without creating or updating a dataset."""
import csv
from pathlib import Path
import re

DEFAULTS = {"subject": "sub-01", "session": "ses-01", "task": "task-stim01"}


def _ids(path, column):
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                yield row.get(column) or ""


def _used(root, kind, subject):
    if kind == "subject":
        yield from _ids(root/"participants.tsv", "participant_id")
        # Reserve directories even when a recording is unfinished or interrupted.
        yield from (p.name for p in root.glob("sub-*"))
    elif kind == "session":
        if re.fullmatch(r"sub-[a-zA-Z0-9]+", subject):
            yield from (p.name for p in (root/subject).glob("ses-*"))
    else:
        yield from _ids(root/"stimuli/stimuli_manifest.tsv", "stimulus_id")
        for file in root.glob("sub-*/ses-*/eyetrack/*_task-*_*"):
            yield file.name.split("_")[2]


def next_label(root, kind="subject", subject="", previous=None):
    """Follow the greatest numeric suffix in the same series, retaining zero padding."""
    base = previous or DEFAULTS[kind]
    prefix = base.rstrip("0123456789")
    digits = base[len(prefix):]
    width = len(digits) or 2
    largest = int(digits) if previous and digits else 0
    for label in _used(Path(root), kind, subject):
        if not label.lower().startswith(prefix.lower()):
            continue
        suffix = label[len(prefix):]
        if suffix.isascii() and suffix.isdigit() and len(suffix) < 128:
            largest = max(largest, int(suffix))
            width = max(width, len(suffix))
    return f"{prefix}{largest+1:0{width}d}"
