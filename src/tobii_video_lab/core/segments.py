from ..storage.bids_writer import table
from ..storage.schemas import SEGMENTS

class SegmentManager:
    def __init__(self, run):
        self.run = run
        self.active = None

    def start(self, s):
        if self.active:
            raise ValueError("请先结束当前时段")
        key = f"seg-{len(self.run.segments())+1:03}"
        self.active = (key, s)
        return key

    def end(self, s, name="", note=""):
        if not self.active or s <= self.active[1]:
            raise ValueError("结束时间需晚于开始时间")
        key, start = self.active
        self.save(key, start, s, name, note)
        self.active = None
        return key

    def save(self, key, start, end, name, note):
        rid = self.run.id
        table(self.run.index, SEGMENTS, [rid.subject,rid.session,rid.task,key,start,end,name,note],4)
