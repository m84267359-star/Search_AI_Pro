import io
import json
import sqlite3

import pytest

from test_app import app_module, login_client, test_users
from agents.job_agents import analyze_resume, extract_document_text, match_job, search_provider
from workflows.visual_workflow_engine import validate_execution


RESUME = b"""Asha Example
asha@example.com
+1 415 555 0134
Software Developer
Skills: Python, SQL, Machine Learning, Docker
Experience
3 years software engineering
Education
Bachelor of Science in Computer Science
Projects
Job matching platform
"""


def upload_resume(client, csrf, filename="resume.txt", content=RESUME):
    return client.post(
        "/api/jobs/resumes",
        data={
            "resume": (io.BytesIO(content), filename),
            "linkedin_url": "https://www.linkedin.com/in/asha-example",
            "linkedin_information": "",
        },
        headers={"X-CSRF-Token": csrf},
        content_type="multipart/form-data",
    )


def test_resume_analysis_extracts_and_allows_review():
    profile = analyze_resume(RESUME.decode())
    assert profile["name"] == "Asha Example"
    assert profile["email"] == "asha@example.com"
    assert "python" in profile["skills"]
    assert profile["professional_domains"] == [
        "AI/ML", "Software Development", "Education", "IT",
    ]
    assert profile["years_experience"] == 3
    with pytest.raises(ValueError):
        extract_document_text("resume.exe", b"not a resume")
    with pytest.raises(ValueError):
        extract_document_text("resume.pdf", b"not a pdf")


def test_match_score_ignores_contact_and_name():
    job = {
        "title": "Machine Learning Engineer", "category": "IT",
        "country": "us", "location": "New York",
        "description": "Python machine learning Docker 2 years",
        "skills": ["python", "machine learning", "docker"],
        "required_experience": 2,
    }
    prefs = {"country": "us", "locations": ["New York"], "anywhere": False}
    profile = {
        "name": "Asha", "email": "asha@example.com", "phone": "111",
        "skills": ["python", "machine learning", "docker"],
        "years_experience": 3, "professional_domains": ["AI/ML"],
        "qualifications": ["BSc"],
    }
    first = match_job(profile, prefs, job)
    profile.update(name="Changed", email="other@example.com", phone="999")
    assert match_job(profile, prefs, job) == first
    assert first["eligible"] is True
    assert first["matched_skills"] == ["docker", "machine learning", "python"]


def test_adzuna_search_uses_source_data_and_retries(monkeypatch):
    monkeypatch.setenv("ADZUNA_APP_ID", "test-app-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "test-app-key")
    calls = []

    class Response:
        def __init__(self, status, payload=None):
            self.status_code = status
            self.payload = payload

        def raise_for_status(self):
            if self.status_code >= 400:
                import requests
                raise requests.HTTPError("provider unavailable", response=self)

        def json(self):
            return self.payload

    payload = {
        "count": 1,
        "results": [{
            "id": "public-job-1", "title": "ML Engineer",
            "redirect_url": "https://jobs.example.com/1",
            "company": {"display_name": "Example Co"},
            "location": {"display_name": "New York"},
            "description": "Python, machine learning. 4 years experience. Remote.",
            "salary_min": 90000, "salary_max": 120000, "created": "2026-01-01",
            "contract_type": "full_time", "category": {"label": "IT"},
        }],
    }

    def fake_get(url, params, timeout):
        calls.append((url, params, timeout))
        return Response(503) if len(calls) < 3 else Response(200, payload)

    monkeypatch.setattr("agents.job_agents.requests.get", fake_get)
    jobs, count = search_provider("Machine Learning Engineer", "us", page=2)
    assert len(calls) == 3
    assert calls[-1][0].endswith("/us/search/2")
    assert count == 1
    assert jobs[0]["source"] == "Adzuna"
    assert jobs[0]["external_id"] == "public-job-1"
    assert jobs[0]["required_experience"] == 4
    assert jobs[0]["work_modes"] == ["remote"]


def test_job_application_workflow_requires_human_approval():
    trigger = {"id": "start", "node_type": "trigger", "config": {"input": ""}}
    approval = {"id": "approve", "node_type": "human_approval", "config": {"message": "Review"}}
    application = {"id": "apply", "node_type": "job_application", "config": {}}
    end = {"id": "end", "node_type": "end", "config": {}}
    with pytest.raises(ValueError, match="Human Approval"):
        validate_execution({
            "nodes": [trigger, application, end],
            "edges": [
                {"source_node": "start", "target_node": "apply", "condition_value": ""},
                {"source_node": "apply", "target_node": "end", "condition_value": ""},
            ],
        })
    ordered = validate_execution({
        "nodes": [trigger, approval, application, end],
        "edges": [
            {"source_node": "start", "target_node": "approve", "condition_value": ""},
            {"source_node": "approve", "target_node": "apply", "condition_value": ""},
            {"source_node": "apply", "target_node": "end", "condition_value": ""},
        ],
    })
    assert [node["node_type"] for node in ordered] == [
        "trigger", "human_approval", "job_application", "end",
    ]


def test_resume_upload_is_encrypted_and_user_scoped(test_users, monkeypatch):
    monkeypatch.setenv("JOB_DATA_ENCRYPTION_KEY", "job-agent-test-key-with-sufficient-length")
    alice, csrf = login_client(*test_users["alice"])
    uploaded = upload_resume(alice, csrf)
    assert uploaded.status_code == 201
    resume_id = uploaded.json["resume"]["id"]
    assert uploaded.json["resume"]["profile"]["email"] == "asha@example.com"
    assert alice.put(
        "/api/jobs/profile",
        json={
            "profile": {**uploaded.json["resume"]["profile"], "name": "Reviewed Name"},
            "linkedin_url": "https://www.linkedin.com/in/asha-example",
        },
        headers={"X-CSRF-Token": csrf},
    ).status_code == 200

    with sqlite3.connect(app_module.DB) as connection:
        encrypted = connection.execute(
            "SELECT encrypted_data FROM job_agent_resumes WHERE id=?", (resume_id,)
        ).fetchone()[0]
    assert "asha@example.com" not in encrypted
    assert "Reviewed Name" not in encrypted

    bob, _ = login_client(*test_users["bob"])
    assert bob.get("/api/jobs/profile").json["resume"] is None
    assert bob.get(f"/api/jobs/{'a' * 64}").status_code == 404


def test_invalid_resume_upload_and_provider_not_configured(test_users, monkeypatch):
    monkeypatch.setenv("JOB_DATA_ENCRYPTION_KEY", "job-agent-test-key-with-sufficient-length")
    monkeypatch.delenv("ADZUNA_APP_ID", raising=False)
    monkeypatch.delenv("ADZUNA_APP_KEY", raising=False)
    client, csrf = login_client(*test_users["alice"])
    invalid = upload_resume(client, csrf, "bad.pdf", b"not a pdf")
    assert invalid.status_code == 400
    assert client.get("/api/jobs/provider").json["configured"] is False

    assert upload_resume(client, csrf).status_code == 201
    preferences = {
        "experience_type": "experienced", "years_experience": 3,
        "country": "us", "locations": ["New York", "Boston"],
        "anywhere": False, "work_modes": ["hybrid"],
        "employment_types": ["full_time"], "salary_min": None,
        "preferred_roles": ["Machine Learning Engineer"],
        "relocation": False, "visa_sponsorship": True,
    }
    assert client.put(
        "/api/jobs/preferences", json=preferences,
        headers={"X-CSRF-Token": csrf},
    ).status_code == 200
    unavailable = client.post(
        "/api/jobs/search", json={"page": 1},
        headers={"X-CSRF-Token": csrf},
    )
    assert unavailable.status_code == 503
    assert "ADZUNA_APP_ID" in unavailable.json["error"]


def test_application_requires_confirmation_and_blocks_duplicate(test_users, monkeypatch):
    monkeypatch.setenv("JOB_DATA_ENCRYPTION_KEY", "job-agent-test-key-with-sufficient-length")
    alice, csrf = login_client(*test_users["alice"])
    assert upload_resume(alice, csrf).status_code == 201
    with sqlite3.connect(app_module.DB) as connection:
        user_id = connection.execute(
            "SELECT id FROM users WHERE email=?", (test_users["alice"][0],)
        ).fetchone()[0]
        job_id = "a" * 64
        job_data = {
            "id": job_id, "source": "Adzuna", "external_id": "test-123",
            "title": "Machine Learning Engineer", "company": "Example Co",
            "location": "New York", "url": "https://example.com/apply",
            "description": "Python and machine learning",
            "skills": ["python", "machine learning"], "match": {"match_percent": 80},
        }
        connection.execute(
            """INSERT INTO job_agent_discovered_jobs(
                id,user_id,source,external_id,title,company,location,job_data,first_seen_at,last_seen_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (job_id, user_id, "Adzuna", "test-123", "Machine Learning Engineer",
             "Example Co", "New York", json.dumps(job_data), "2026-01-01", "2026-01-01"),
        )

    prepared = alice.post(
        "/api/jobs/applications",
        json={"job_id": job_id, "fields": {}, "generate_cover_letter": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert prepared.status_code == 201
    assert "asha@example.com" == prepared.json["fields"]["email"]
    assert "Asha Example" in prepared.json["cover_letter"]
    application_id = prepared.json["application_id"]

    unconfirmed = alice.post(
        f"/api/jobs/applications/{application_id}/open",
        json={"final_confirmation": False},
        headers={"X-CSRF-Token": csrf},
    )
    assert unconfirmed.status_code == 400
    opened = alice.post(
        f"/api/jobs/applications/{application_id}/open",
        json={"final_confirmation": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert opened.status_code == 200
    assert opened.json["submitted"] is False
    duplicate = alice.post(
        "/api/jobs/applications",
        json={"job_id": job_id, "fields": {}},
        headers={"X-CSRF-Token": csrf},
    )
    assert duplicate.status_code == 409

    not_confirmed = alice.put(
        f"/api/jobs/applications/{application_id}/status",
        json={"status": "submitted"},
        headers={"X-CSRF-Token": csrf},
    )
    assert not_confirmed.status_code == 400
    confirmed = alice.put(
        f"/api/jobs/applications/{application_id}/status",
        json={"status": "submitted", "user_confirmed_submission": True},
        headers={"X-CSRF-Token": csrf},
    )
    assert confirmed.status_code == 200
    assert confirmed.json["user_updated"] is True
