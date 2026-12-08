"""Job-agent nodes for the existing visual workflow execution engine."""
import json
import uuid
from datetime import datetime, timezone

from database.database_backend import database_session, execute, fetch_all, fetch_one
from agents.job_agents import (
    ApplicationPreparationAgent,
    ApplicationTrackingAgent,
    CareerIntelligenceAgent,
    CoverLetterGenerationAgent,
    JobDiscoveryAgent,
    JobMatchingAgent,
    JobVerificationAgent,
    decrypt_private_data,
    encrypt_private_data,
    get_preferences,
    get_profile,
    search_provider,
    store_job,
    write_log,
)


JOB_NODES = {
    "resume_upload", "resume_analyzer", "linkedin_profile_analyzer",
    "job_preferences", "job_search", "job_matching", "job_verification",
    "job_recommendations", "application_preparation", "cover_letter_generator",
    "job_application", "application_tracker",
}


def _resume(conn, uid, resume_id=""):
    if resume_id:
        row = fetch_one(conn, """
            SELECT id,encrypted_data FROM job_agent_resumes
            WHERE id=:id AND user_id=:uid
        """, {"id": resume_id, "uid": uid})
    else:
        row = fetch_one(conn, """
            SELECT id,encrypted_data FROM job_agent_resumes
            WHERE user_id=:uid ORDER BY created_at DESC LIMIT 1
        """, {"uid": uid})
    if not row:
        raise ValueError("Upload a resume in Job Agent before running this workflow.")
    return row["id"], decrypt_private_data(row["encrypted_data"])


def _previous_job_ids(previous, config):
    candidates = previous.get("jobs")
    if isinstance(candidates, list):
        return [item.get("id") for item in candidates if isinstance(item, dict) and item.get("id")][:20]
    if isinstance(previous.get("job_id"), str):
        return [previous["job_id"]]
    if isinstance(previous.get("id"), str):
        return [previous["id"]]
    job_id = config.get("job_id")
    return [job_id] if isinstance(job_id, str) and job_id else []


def execute_job_node(kind, config, previous, uid):
    if type(uid) is not int or uid <= 0:
        raise ValueError("Job workflow requires an authenticated user.")
    resume_id = config.get("resume_id", "")
    with database_session(read_only=True) as conn:
        if kind == "resume_upload":
            ident, _ = _resume(conn, uid, resume_id)
            return {"resume_id": ident, "status": "available"}
        if kind == "resume_analyzer":
            ident, private = _resume(conn, uid, resume_id or previous.get("resume_id", ""))
            profile = private["profile"]
            return {
                "resume_id": ident,
                "skills": profile.get("skills", []),
                "professional_domains": profile.get("professional_domains", []),
                "years_experience": profile.get("years_experience"),
                "qualification_count": len(profile.get("qualifications", [])),
            }
        if kind == "linkedin_profile_analyzer":
            _, private = _resume(conn, uid, resume_id or previous.get("resume_id", ""))
            return {
                "profile_url_provided": bool(private.get("linkedin_url")),
                "access_method": "user-provided information only",
                "scraping_used": False,
            }
        if kind == "job_preferences":
            preferences = get_preferences(conn, uid)
            if not preferences:
                raise ValueError("Complete Job Agent preferences before running this workflow.")
            return {"preferences": preferences}
        profile_record = get_profile(conn, uid)
        if kind in ("job_search", "job_matching", "job_verification", "job_recommendations"):
            preferences = get_preferences(conn, uid)
            if not profile_record or not preferences:
                raise ValueError("Upload a resume and complete Job Agent preferences first.")
            profile = profile_record["profile"]
        else:
            profile = profile_record["profile"] if profile_record else {}

    if kind == "job_search":
        roles = config.get("roles") or get_preferences_from_profile(profile)
        if not isinstance(roles, list) or not roles or len(roles) > 5:
            raise ValueError("Configure up to five job roles for the search node.")
        locations = [""] if preferences.get("anywhere") else preferences.get("locations") or [""]
        found = {}
        for role in roles[:3]:
            for location in locations[:3]:
                items, _ = search_provider(
                    role, preferences["country"], location,
                    page=1, results_per_page=20, salary_min=preferences.get("salary_min"),
                )
                for item in items:
                    item["country"] = preferences["country"]
                    found[(item["source"], item["external_id"])] = item
        jobs = list(found.values())
        with database_session(write_lock=True) as conn:
            for job in jobs:
                job["match"] = JobMatchingAgent.match(profile, preferences, job)
                job["availability_verified"] = JobVerificationAgent.verify(job)
                job["id"] = store_job(conn, uid, job, job["match"])
            write_log(conn, uid, "workflow_job_search", "completed", {"result_count": len(jobs)})
        return {"provider": "Adzuna", "count": len(jobs), "jobs": jobs}

    if kind in ("job_matching", "job_verification", "job_recommendations"):
        ids = _previous_job_ids(previous, config)
        with database_session(read_only=True) as conn:
            jobs = []
            for job_id in ids:
                row = fetch_one(conn, """
                    SELECT id,job_data FROM job_agent_discovered_jobs
                    WHERE id=:id AND user_id=:uid
                """, {"id": job_id, "uid": uid})
                if row:
                    job = json.loads(row["job_data"])
                    job["id"] = row["id"]
                    jobs.append(job)
            if not jobs and kind == "job_recommendations":
                rows = fetch_all(conn, """
                    SELECT id,job_data FROM job_agent_discovered_jobs
                    WHERE user_id=:uid ORDER BY last_seen_at DESC LIMIT 100
                """, {"uid": uid})
                for row in rows:
                    job = json.loads(row["job_data"])
                    job["id"] = row["id"]
                    jobs.append(job)
        if kind == "job_matching":
            ranked = []
            for job in jobs:
                job["match"] = JobMatchingAgent.match(profile, preferences, job)
                ranked.append(job)
            return {"jobs": sorted(ranked, key=lambda item: item["match"]["match_percent"], reverse=True)}
        if kind == "job_verification":
            return {"jobs": [{
                "id": job["id"], "source": job.get("source"),
                "verified": JobVerificationAgent.verify(job),
                "verified_at": job.get("availability_verified_at"),
            } for job in jobs]}
        ranked = sorted(jobs, key=lambda item: (item.get("match") or {}).get("match_percent", 0), reverse=True)
        return {"jobs": ranked[:20], "count": len(ranked)}

    if kind == "application_preparation":
        job_ids = _previous_job_ids(previous, config)
        if not job_ids:
            raise ValueError("Connect a job result or configure a discovered job ID.")
        job_id = job_ids[0]
        with database_session(read_only=True) as conn:
            job_row = fetch_one(conn, """
                SELECT job_data FROM job_agent_discovered_jobs WHERE id=:id AND user_id=:uid
            """, {"id": job_id, "uid": uid})
        if not job_row:
            raise ValueError("Job was not discovered for this user.")
        job = json.loads(job_row["job_data"])
        prepared = ApplicationPreparationAgent.prepare(profile, "", job)
        prepared["missing_mandatory"] = [
            field for field in ("name", "email") if not str(prepared["fields"].get(field, "")).strip()
        ]
        prepared["cover_letter"] = ""
        prepared["submission_mode"] = "assisted"
        timestamp = datetime.now(timezone.utc).isoformat()
        draft_id = uuid.uuid4().hex
        application_id = uuid.uuid4().hex
        with database_session(write_lock=True) as conn:
            existing = fetch_one(conn, """
                SELECT id,status,draft_id FROM job_agent_applications
                WHERE user_id=:uid AND job_id=:job
            """, {"uid": uid, "job": job_id})
            if existing and existing["status"] != "draft":
                raise ValueError("An application already exists for this job.")
            if existing:
                application_id = existing["id"]
                draft_id = existing["draft_id"]
                execute(conn, """
                    UPDATE job_agent_application_drafts SET encrypted_payload=:payload,updated_at=:stamp
                    WHERE id=:id AND user_id=:uid
                """, {"payload": encrypt_private_data(prepared), "stamp": timestamp,
                      "id": draft_id, "uid": uid})
            else:
                execute(conn, """
                    INSERT INTO job_agent_application_drafts(
                        id,user_id,job_id,encrypted_payload,status,created_at,updated_at
                    ) VALUES(:id,:uid,:job,:payload,'draft',:stamp,:stamp)
                """, {"id": draft_id, "uid": uid, "job": job_id,
                      "payload": encrypt_private_data(prepared), "stamp": timestamp})
                execute(conn, """
                    INSERT INTO job_agent_applications(
                        id,user_id,job_id,draft_id,status,created_at,updated_at
                    ) VALUES(:id,:uid,:job,:draft,'draft',:stamp,:stamp)
                """, {"id": application_id, "uid": uid, "job": job_id,
                      "draft": draft_id, "stamp": timestamp})
            write_log(conn, uid, "workflow_application_preparation", "completed", {"job_id": job_id})
        return {"application_id": application_id, "status": "draft",
                "missing_mandatory": prepared["missing_mandatory"], "submission_mode": "assisted"}

    if kind in ("cover_letter_generator", "job_application", "application_tracker"):
        application_id = previous.get("application_id") or config.get("application_id")
        if not isinstance(application_id, str) or not application_id:
            raise ValueError("Connect an application-preparation result or configure an application ID.")
        with database_session(read_only=True) as conn:
            row = fetch_one(conn, """
                SELECT a.id,a.status,a.draft_id,d.encrypted_payload,j.job_data
                FROM job_agent_applications a
                JOIN job_agent_application_drafts d ON d.id=a.draft_id AND d.user_id=a.user_id
                JOIN job_agent_discovered_jobs j ON j.id=a.job_id AND j.user_id=a.user_id
                WHERE a.id=:id AND a.user_id=:uid
            """, {"id": application_id, "uid": uid})
        if not row:
            raise ValueError("Application was not found for this user.")
        if kind == "application_tracker":
            return {"application_id": application_id, "status": row["status"],
                    "updated_by": "user", "external_status_verified": False}
        prepared = decrypt_private_data(row["encrypted_payload"])
        job = json.loads(row["job_data"])
        if kind == "cover_letter_generator":
            prepared["cover_letter"] = CoverLetterGenerationAgent.generate(prepared.get("fields", {}))
            with database_session(write_lock=True) as conn:
                execute(conn, """
                    UPDATE job_agent_application_drafts SET encrypted_payload=:payload,updated_at=:stamp
                    WHERE id=:id AND user_id=:uid
                """, {"payload": encrypt_private_data(prepared),
                      "stamp": datetime.now(timezone.utc).isoformat(),
                      "id": row["draft_id"], "uid": uid})
            return {"application_id": application_id, "cover_letter_generated": True,
                    "status": row["status"]}
        return {
            "application_id": application_id,
            "status": row["status"],
            "submission_mode": "assisted",
            "submitted": False,
            "original_job_url": job.get("url"),
            "user_confirmation_required": True,
        }

    raise ValueError("Unsupported job workflow node.")


def get_preferences_from_profile(profile):
    return CareerIntelligenceAgent.role_suggestions(profile)
