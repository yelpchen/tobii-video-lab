from pydantic import BaseModel, Field

class RunID(BaseModel):
    subject: str = Field(pattern=r"^sub-[A-Za-z0-9]+$")
    session: str = Field(pattern=r"^ses-[A-Za-z0-9]+$")
    task: str = Field(pattern=r"^task-[A-Za-z0-9]+$")

    @property
    def prefix(self):
        return "_".join((self.subject, self.session, self.task))

GAZE = """device_timestamp_us host_monotonic_us clock_offset_us video_time_s video_frame_idx
gaze_x_norm gaze_y_norm gaze_screen_x_px gaze_screen_y_px gaze_video_x_norm gaze_video_y_norm
gaze_video_x_px gaze_video_y_px on_video vdx_deg vdy_deg validity user_presence
origin_left_x_mm origin_left_y_mm origin_left_z_mm origin_right_x_mm origin_right_y_mm origin_right_z_mm
origin_left_valid origin_right_valid video_rect_x_px video_rect_y_px video_rect_w_px video_rect_h_px""".split()
HEAD = """device_timestamp_us host_monotonic_us video_time_s head_pos_x_mm head_pos_y_mm
head_pos_z_mm head_pos_valid head_rot_x_rad head_rot_y_rad head_rot_z_rad head_rot_valid""".split()
PUPIL = "device_timestamp_us host_monotonic_us video_time_s pupil_left_mm pupil_right_mm".split()
EVENTS = "onset duration trial_type value video_time_s host_monotonic_us note".split()
SEGMENTS = "participant_id session task segment_id start_s end_s name note".split()
PARTICIPANTS = "participant_id species Sex Age Tired Vision".split()
MANIFEST = "stimulus_id filename duration_s width_px height_px fps has_audio sha256".split()

def columns(names):
    result = {}
    for name in names:
        suffix = name.split('_')[-1]
        unit = {"us":"us","mm":"mm","deg":"degree","s":"s","px":"px","rad":"rad",
                "fps":"Hz","Age":"years","onset":"s","duration":"s"}.get(suffix)
        entry = dict(Description=name.replace("_", " "))
        if unit:
            entry["Units"] = unit
        if name.endswith(("_valid", "validity")):
            entry["Levels"] = {"0":"invalid","1":"valid"}
        if name == "on_video":
            entry["Levels"] = {"0":"outside or invalid","1":"inside"}
        if name == "user_presence":
            entry["Levels"] = {"0":"unknown","1":"away","2":"present"}
        result[name] = entry
    return result
