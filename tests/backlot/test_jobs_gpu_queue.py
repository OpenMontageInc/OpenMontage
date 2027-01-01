from __future__ import annotations

from backlot import jobs


def test_gpu_queue_triggers_at_threshold_and_postpone_does_not_block_count(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    for index in range(20):
        jobs.create("admin", {"processing_mode": "gpu", "pipeline": f"pipe-{index}"})
    jobs.postpone_gpu_queue(now=1_000_000)
    status = jobs.gpu_queue_status(now=1_000_001)
    assert status["queued"] == 20
    assert status["trigger"] == "count"
    assert status["should_start"] is True


def test_gpu_queue_age_trigger_can_be_postponed_a_further_day(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    job = jobs.create("admin", {"processing_mode": "gpu", "pipeline": "animation"})
    created = float(job["created"])
    status = jobs.gpu_queue_status(now=created + 86401)
    assert status["trigger"] == "age"
    postponed = jobs.postpone_gpu_queue(now=created + 86401)
    assert postponed["should_start"] is False
    assert postponed["postponed_until"] == created + 86401 + 86400


def test_postpone_adds_full_day_to_the_existing_deadline(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    job = jobs.create("admin", {"processing_mode": "gpu", "pipeline": "animation"})
    created = float(job["created"])
    first = jobs.postpone_gpu_queue(now=created + 100)
    second = jobs.postpone_gpu_queue(now=created + 200)
    assert first["postponed_until"] == created + 86400 + 86400
    assert second["postponed_until"] == first["postponed_until"] + 86400


def test_regular_jobs_can_run_while_gpu_jobs_wait_for_batch_threshold(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    gpu = jobs.create("admin", {"processing_mode": "gpu", "pipeline": "cinematic"})
    regular = jobs.create("admin", {"processing_mode": "vps", "pipeline": "animation"})
    assert jobs.next_queued(allow_gpu=False) == regular["id"]
    assert jobs.get(gpu["id"])["status"] == "queued"


def test_admin_gpu_queue_distinguishes_waiting_from_running_jobs(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    job = jobs.create("admin", {"processing_mode": "gpu", "job_type": "wan2gp_direct",
                                 "model_type": "ltx2_25_22B"})
    assert jobs.gpu_queue_status()["queued"] == 1
    assert jobs.gpu_queue_status()["running"] == 0
    # Direct Wan2GP jobs are claimed by their dedicated runner, never by the
    # pipeline loop (which an agent could be waiting on -> deadlock).
    assert jobs.next_queued() is None
    assert jobs.count_queued_wan2gp() == 1
    assert jobs.next_queued_wan2gp() == job["id"]
    assert jobs.count_queued_wan2gp() == 0
    status = jobs.gpu_queue_status()
    assert status["queued"] == 0
    assert status["running"] == 1
    assert jobs.gpu_running_jobs()[0]["model_type"] == "ltx2_25_22B"


def test_manual_start_is_persisted_until_scheduler_clears_it(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    jobs.create("admin", {"processing_mode": "gpu", "pipeline": "hybrid"})
    status = jobs.request_gpu_queue_start(now=3_000_000)
    assert status["should_start"] is True
    assert status["trigger"] == "manual"
    jobs.clear_gpu_queue_start_request(now=3_000_001)
    assert jobs.gpu_queue_status(now=3_000_002)["should_start"] is False


def test_direct_wan2gp_queue_request_is_idempotent_per_owner_and_kind(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "DB_PATH", tmp_path / "jobs.sqlite3")
    payload = {"job_type": "wan2gp_direct", "processing_mode": "gpu", "client_request_id": "request-0001"}
    job = jobs.create("admin", payload)
    found = jobs.find_by_client_request_id("admin", "request-0001", job_type="wan2gp_direct")
    assert found["id"] == job["id"]
    assert jobs.find_by_client_request_id("another-owner", "request-0001", job_type="wan2gp_direct") is None
    assert jobs.find_by_client_request_id("admin", "request-0001", job_type="pipeline") is None
