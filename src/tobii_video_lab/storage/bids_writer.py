import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median
from .schemas import (GAZE, HEAD, PUPIL, EVENTS, PARTICIPANTS, MANIFEST, SEGMENTS, columns)


def atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name+".part")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def dump(path, value):
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def field(x):
    if x is None or (isinstance(x, float) and not math.isfinite(x)) or str(x) == "":
        return "n/a"
    return str(x).replace("\t", " ").replace("\r", " ").replace("\n", " ")


def line(values):
    return "\t".join(map(field, values))+"\n"


def table(path, header, row=None, keys=1):
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            if next(reader) != header:
                raise ValueError(f"表头不兼容，未覆盖 {path}")
            rows = list(reader)
    if row:
        row = list(map(field, row))
        for i, old in enumerate(rows):
            if old[:keys] == row[:keys]:
                rows[i] = [a if b == "n/a" else b for a,b in zip(old,row)]
                break
        else:
            rows.append(row)
    atomic(path, line(header)+"".join(map(line, rows)))
    if not path.with_suffix(".json").exists():
        dump(path.with_suffix(".json"), columns(header))


def check_stimulus(root, rid, video):
    manifest = root/"stimuli/stimuli_manifest.tsv"
    if manifest.exists():
        for row in manifest.read_text(encoding="utf-8-sig").splitlines()[1:]:
            fields = row.split("\t")
            if fields[0] == rid.task and fields[-1] != field(video.get("sha256")):
                raise ValueError("任务已绑定其他视频，请使用新任务编号")


def initialize(root, rid, video, person):
    root.mkdir(exist_ok=True, parents=True)
    for folder in ("segments", "eyetrack", "visualizations", "aoi"):
        (root/"derivatives"/folder).mkdir(parents=True, exist_ok=True)
    for path, kind in ((root,"raw"),(root/"derivatives/eyetrack","derivative")):
        if not (path/"dataset_description.json").exists():
            dump(path/"dataset_description.json", dict(Name=root.name, BIDSVersion="1.10.0",
                 DatasetType=kind, GeneratedBy=[{"Name":"TobiiVideoLab"}]))
    for name, body in [(".bidsignore","sub-*/ses-*/eyetrack/\nphenotype/\n"),
                       ("README.md","# TobiiVideoLab\n\n视频眼动实验。缺失值统一为 n/a。\n")]:
        if not (root/name).exists():
            atomic(root/name, body)
    table(root/"participants.tsv", PARTICIPANTS, [rid.subject,"homo sapiens",
          *(person.get(k) for k in PARTICIPANTS[2:])])
    manifest = root/"stimuli/stimuli_manifest.tsv"
    table(manifest, MANIFEST, [rid.task, *(video.get(k) for k in MANIFEST[1:])])
    for suffix, col in [("", "response"), ("_scores","score")]:
        table(root/f"phenotype/stimuli_questionnaire{suffix}.tsv", ["participant_id","session","task",col])
    table(root/"derivatives/segments/segments_index.tsv", SEGMENTS)


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def finalize(tmp, recovered=False):
    plain = tmp.with_suffix("")
    packed = not plain.name.endswith("_events.tsv")
    dest = plain.with_suffix(".tsv.gz") if packed else plain
    side = plain.with_suffix(".json")
    meta = json.loads(side.read_text(encoding="utf-8"))
    count = valid = 0
    prev = None
    deltas, offsets = [], []
    digest = hashlib.sha256()
    # A crash can cut through a UTF-8 character in the last line.
    with tmp.open("rb") as f:
        header = f.readline()
        names = header.decode().strip().split("\t")
        if names not in (GAZE, HEAD, PUPIL, EVENTS) or not header.endswith(b"\n"):
            raise ValueError(f"损坏的表头 {tmp}")
        digest.update(header)
        for raw in f:
            if recovered and not raw.endswith(b"\n"):
                break
            row = raw.decode().rstrip("\r\n").split("\t")
            if len(row) != len(names) or not raw.endswith(b"\n"):
                raise ValueError(f"行不完整 {count+2}")
            count += 1
            digest.update(raw)
            if packed:
                ts = int(row[0])
                if prev is not None and ts > prev:
                    deltas.append(ts-prev)
                prev = ts
                if names == GAZE:
                    offsets.append(int(row[2]))
                    valid += int(row[16])
        length = f.tell()
    part = dest.with_name(dest.name+".part")
    with tmp.open("rb") as src, (gzip.open(part,"wb",compresslevel=5) if packed else part.open("wb")) as out:
        for i in range(count+1):
            out.write(src.readline())
    check = hashlib.sha256()
    with (gzip.open(part,"rb") if packed else part.open("rb")) as f:
        lines = 0
        for block in iter(lambda:f.read(1<<20),b""):
            check.update(block)
            lines += block.count(b"\n")
    if check.digest() != digest.digest() or lines != count+1 or tmp.stat().st_size != length:
        raise IOError("行数、CRC 或 SHA256 不一致")
    if dest.exists():
        if not recovered:
            raise FileExistsError(dest)
        # The process may have exited between the data rename and metadata rename.
        previous = hashlib.sha256()
        with (gzip.open(dest,"rb") if packed else dest.open("rb")) as existing:
            for block in iter(lambda:existing.read(1<<20),b""):
                previous.update(block)
        if previous.digest() != digest.digest():
            part.unlink(missing_ok=True)
            raise FileExistsError(f"恢复目标已有不同内容，保留临时文件 {dest}")
    meta.update(Rows=count, SHA256=sha256(part), Recovered=recovered, Complete=True)
    if packed:
        meta.update(SamplingFrequency=1e6/median(deltas) if deltas else None)
    if offsets:
        drift = [abs(x-offsets[0])/1000 for x in offsets]
        meta.update(ValidRatio=valid/count, ClockSyncSummary=dict(max_ms=max(drift),median_ms=median(drift)))
    part.replace(dest)
    dump(side, meta)
    tmp.unlink()
    return meta


class StreamFile:
    def __init__(self, base, names, meta):
        self.tmp = base.with_suffix(".tsv.tmp")
        self.names = names
        dump(base.with_suffix(".json"), dict(meta, Columns=columns(names), Complete=False))
        self.f = self.tmp.open("x",encoding="utf-8",newline="")
        self.f.write(line(names))
        self.flush()

    def write(self, row):
        if len(row) != len(self.names):
            raise ValueError("列数错误")
        self.f.write(line(row))

    def flush(self):
        self.f.flush()
        os.fsync(self.f.fileno())
