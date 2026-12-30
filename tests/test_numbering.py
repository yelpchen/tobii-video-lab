from tobii_video_lab.storage.numbering import next_label


def test_next_subject_from_table_and_unfinished_folders(tmp_path):
    assert next_label(tmp_path) == "sub-01"
    (tmp_path/"sub-03").mkdir()
    (tmp_path/"sub-08").mkdir()
    (tmp_path/"sub-Group9").mkdir()
    assert next_label(tmp_path) == "sub-09"
    (tmp_path/"participants.tsv").write_text("participant_id\tAge\nsub-010\t26\n", encoding="utf-8-sig")
    assert next_label(tmp_path) == "sub-011"
    assert next_label(tmp_path, previous="sub-Group09") == "sub-Group10"
    assert next_label(tmp_path, previous="sub-999") == "sub-1000"


def test_session_local_task_shared(tmp_path):
    folder=tmp_path/"sub-01/ses-04/eyetrack"
    folder.mkdir(parents=True)
    (folder/"sub-01_ses-04_task-stim09_gaze_eyetrack.tsv.tmp").touch()
    assert next_label(tmp_path,"session","sub-01") == "ses-05"
    assert next_label(tmp_path,"session","sub-02") == "ses-01"
    assert next_label(tmp_path,"task") == "task-stim10"
    (tmp_path/"stimuli").mkdir()
    (tmp_path/"stimuli/stimuli_manifest.tsv").write_text("stimulus_id\tfilename\ntask-stim21\tx.mp4\n")
    assert next_label(tmp_path,"task") == "task-stim22"


def test_rejected_video_does_not_consume_subject_number(tmp_path):
    import pytest
    from types import SimpleNamespace
    from tobii_video_lab.core.recorder import Recorder
    from tobii_video_lab.storage.bids_loader import Run, RunID

    (tmp_path/"stimuli").mkdir()
    (tmp_path/"stimuli/stimuli_manifest.tsv").write_text(
        "stimulus_id\tfilename\tsha256\ntask-stim01\tfirst.mp4\tabc\n")
    run=Run(tmp_path,RunID(subject="sub-01",session="ses-01",task="task-stim01"))
    ready=SimpleNamespace(is_set=lambda: True)
    backend=SimpleNamespace(ready=ready,error=None)
    with pytest.raises(ValueError,match="任务已绑定"):
        Recorder(backend,run,None,dict(sha256="other"))
    assert next_label(tmp_path)=="sub-01"
    assert not (tmp_path/"participants.tsv").exists()
