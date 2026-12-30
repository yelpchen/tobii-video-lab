import csv
import gzip
import json
from pathlib import Path
from .bids_writer import sha256
from .schemas import RunID


class Run:
    def __init__(self, root, rid):
        self.root, self.id = Path(root), rid
        self.folder = self.root/rid.subject/rid.session/"eyetrack"
        self.deriv = self.root/"derivatives/eyetrack"/rid.subject/rid.session/"eyetrack"
        self.visual = self.root/"derivatives/visualizations"/rid.subject/rid.session/rid.task
        self.index = self.root/"derivatives/segments/segments_index.tsv"

    def path(self, suffix):
        return self.folder/(self.id.prefix+"_"+suffix)

    def meta(self, kind="gaze"):
        return json.loads(self.path(kind+"_eyetrack.json").read_text(encoding="utf-8"))

    def read(self, kind="gaze"):
        events = kind == "events"
        file = self.path("events.tsv" if events else kind+"_eyetrack.tsv.gz")
        meta = json.loads(self.path("events.json").read_text(encoding="utf-8")) if events else self.meta(kind)
        if not meta["Complete"] or sha256(file) != meta["SHA256"]:
            raise ValueError("文件未完成或校验失败")
        with (file.open("rt", encoding="utf-8") if events else gzip.open(file,"rt",encoding="utf-8")) as f:
            rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
        if len(rows) != meta["Rows"]:
            raise ValueError("行数不一致")
        return rows

    def segments(self):
        with self.index.open(encoding="utf-8") as f:
            return [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
                    if (r["participant_id"],r["session"],r["task"]) ==
                    (self.id.subject,self.id.session,self.id.task)]


def find_runs(root):
    for file in sorted(Path(root).glob("sub-*/ses-*/eyetrack/*_gaze_eyetrack.tsv.gz")):
        sub, ses, task, *_ = file.name.split("_")
        yield Run(root, RunID(subject=sub,session=ses,task=task))
