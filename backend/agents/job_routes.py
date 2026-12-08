"""Authenticated routes for resume analysis and assisted job applications."""
import json
import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit
from werkzeug.utils import secure_filename

from flask import jsonify, request
from flask_login import current_user, login_required

from database.database_backend import database_session, execute, fetch_all, fetch_one
from agents.job_agents import (
    ADZUNA_COUNTRIES,
    ApplicationPreparationAgent,
    ApplicationSubmissionAgent,
    ApplicationTrackingAgent,
    CareerIntelligenceAgent,
    CoverLetterGenerationAgent,
    JobDiscoveryAgent,
    JobMatchingAgent,
    JobVerificationAgent,
    InterviewPreparationAgent,
    ProfileAnalysisAgent,
    ResumeAnalysisAgent,
    decrypt_private_data,
    encrypt_private_data,
    get_preferences,
    get_profile,
    match_job,
    provider_status,
    search_locations,
    store_job,
    write_log,
)


APPLICATION_FIELDS = {
    "name", "email", "phone", "years_experience", "qualifications",
    "skills", "experience", "projects", "certifications",
    "previous_companies", "professional_domains", "linkedin_url",
    "job_title", "company", "job_url", "screening_answers",
}


def register_job_agent_routes(app, limiter, csrf_required):
    base = "/api/jobs"

    def private_response(**data):
        response = jsonify(**data)
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    def uid():
        return int(current_user.id)

    def stamp():
        return datetime.now(timezone.utc).isoformat()

    def clean_profile(value):
        if not isinstance(value, dict) or set(value) - {
            "name", "email", "phone", "qualifications", "skills", "experience",
            "years_experience", "projects", "certifications", "previous_companies",
            "professional_domains",
        }:
            raise ValueError("Invalid resume profile fields.")
        clean = {}
        for key in ("name", "email", "phone"):
            item = value.get(key, "")
            if not isinstance(item, str) or len(item) > 254:
                raise ValueError("Invalid profile text.")
            clean[key] = item.strip()
        if clean["email"] and not re.fullmatch(r"[^@\s]{1,128}@[^@\s]{1,128}\.[^@\s]{2,63}", clean["email"]):
            raise ValueError("Enter a valid email address.")
        for key in ("qualifications", "skills", "experience", "projects",
                    "certifications", "previous_companies", "professional_domains"):
            values = value.get(key, [])
            if not isinstance(values, list) or len(values) > 100 or any(
                not isinstance(item, str) or len(item) > 500 for item in values
            ):
                raise ValueError("Invalid profile list.")
            clean[key] = [item.strip() for item in values if item.strip()]
        years = value.get("years_experience")
        if years is not None and (type(years) not in (int, float) or not 0 <= years <= 80):
            raise ValueError("Invalid years of experience.")
        clean["years_experience"] = years
        return clean

    def clean_linkedin_url(value):
        if not isinstance(value, str) or len(value) > 500:
            raise ValueError("Invalid LinkedIn profile URL.")
        if not value:
            return ""
        parsed = urlsplit(value)
        if parsed.scheme != "https" or parsed.hostname not in ("linkedin.com", "www.linkedin.com") or not parsed.path.startswith("/in/") or parsed.username or parsed.password:
            raise ValueError("Enter an HTTPS LinkedIn profile URL. Profiles are not scraped.")
        return value

    def clean_application_fields(value):
        if not isinstance(value, dict) or set(value) - APPLICATION_FIELDS:
            raise ValueError("Unsupported application field.")
        clean = {}
        list_fields = {
            "qualifications", "skills", "experience", "projects",
            "certifications", "previous_companies", "professional_domains",
        }
        for key, item in value.items():
            if key in list_fields:
                if not isinstance(item, list) or len(item) > 100 or any(
                    not isinstance(part, str) or len(part) > 500 for part in item
                ):
                    raise ValueError("Application list fields must contain up to 100 text items.")
                clean[key] = [part.strip() for part in item if part.strip()]
            elif key == "years_experience":
                if item is not None and (type(item) not in (int, float) or not 0 <= item <= 80):
                    raise ValueError("Invalid application experience.")
                clean[key] = item
            elif key == "screening_answers":
                if not isinstance(item, dict) or len(item) > 30 or any(
                    not isinstance(question, str) or not question.strip() or len(question) > 300 or
                    not isinstance(answer, str) or len(answer) > 2000
                    for question, answer in item.items()
                ):
                    raise ValueError("Screening questions and answers must be editable text.")
                clean[key] = item
            else:
                if not isinstance(item, str) or len(item) > 2000:
                    raise ValueError("Application text fields must be no more than 2,000 characters.")
                clean[key] = item.strip()
        return clean

    def load_job(conn, job_id):
        row = fetch_one(conn, """
            SELECT id,job_data FROM job_agent_discovered_jobs
            WHERE id=:id AND user_id=:uid
        """, {"id": job_id, "uid": uid()})
        if not row:
            return None
        data = json.loads(row["job_data"])
        data["id"] = row["id"]
        return data

    @app.get(base + "/provider")
    @login_required
    def job_agent_provider():
        return private_response(**provider_status())

    @app.get(base + "/profile")
    @login_required
    def job_agent_profile():
        try:
            with database_session(read_only=True) as conn:
                profile = get_profile(conn, uid())
        except RuntimeError:
            return private_response(error="Private resume data could not be decrypted."), 503
        return private_response(resume=profile)

    @app.post(base + "/resumes")
    @login_required
    @csrf_required
    @limiter.limit("10 per hour")
    def job_agent_upload_resume():
        upload = request.files.get("resume")
        if upload is None:
            return private_response(error="Select a PDF, DOCX, or TXT resume."), 400
        try:
            source_filename = upload.filename or ""
            if len(source_filename) > 200 or "\x00" in source_filename:
                raise ValueError("Invalid resume filename.")
            filename = secure_filename(source_filename)
            if not filename:
                raise ValueError("Invalid resume filename.")
            text = ResumeAnalysisAgent.extract(filename, upload.read(8 * 1024 * 1024 + 1))
            profile = ResumeAnalysisAgent.analyze(text)
            linkedin_url = clean_linkedin_url(request.form.get("linkedin_url", "").strip())
            linkedin_information = request.form.get("linkedin_information", "")
            if len(linkedin_information) > 20_000:
                raise ValueError("User-provided LinkedIn information must be no more than 20,000 characters.")
            if linkedin_information.strip():
                supplied = ProfileAnalysisAgent.analyze(linkedin_information)
                for key in ("qualifications", "skills", "experience", "projects",
                            "certifications", "previous_companies", "professional_domains"):
                    profile[key] = list(dict.fromkeys(profile.get(key, []) + supplied.get(key, [])))
                if profile.get("years_experience") is None:
                    profile["years_experience"] = supplied.get("years_experience")
                for key in ("name", "email", "phone"):
                    if not profile.get(key):
                        profile[key] = supplied.get(key, "")
            encrypted = encrypt_private_data({
                "profile": profile,
                "linkedin_url": linkedin_url,
                "linkedin_information": linkedin_information.strip(),
                "resume_text": text,
            })
        except ValueError as exc:
            return private_response(error=str(exc)), 400
        except RuntimeError as exc:
            app.logger.warning("Job resume encryption is not configured (%s).", type(exc).__name__)
            return private_response(error="Resume storage is unavailable. Configure a stable encryption key."), 503
        ident = uuid.uuid4().hex
        created = stamp()
        with database_session(write_lock=True) as conn:
            execute(conn, """
                INSERT INTO job_agent_resumes(id,user_id,filename,encrypted_data,created_at)
                VALUES(:id,:uid,:filename,:data,:created)
            """, {"id": ident, "uid": uid(), "filename": filename[:200],
                  "data": encrypted, "created": created})
            write_log(conn, uid(), "resume_analysis", "completed", {"resume_id": ident})
        return private_response(resume={
            "id": ident, "filename": filename[:200], "created_at": created,
            "profile": profile, "linkedin_url": linkedin_url,
        }), 201

    @app.put(base + "/profile")
    @login_required
    @csrf_required
    @limiter.limit("30 per minute")
    def job_agent_update_profile():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or set(body) != {"profile", "linkedin_url"}:
            return private_response(error="Expected profile and linkedin_url fields."), 400
        try:
            profile = clean_profile(body["profile"])
            linkedin_url = clean_linkedin_url(body["linkedin_url"])
        except ValueError as exc:
            return private_response(error=str(exc)), 400
        try:
            with database_session(write_lock=True) as conn:
                row = fetch_one(conn, """
                    SELECT id,encrypted_data FROM job_agent_resumes
                    WHERE user_id=:uid ORDER BY created_at DESC LIMIT 1
                """, {"uid": uid()})
                if not row:
                    return private_response(error="Upload a resume before editing its profile."), 404
                private = decrypt_private_data(row["encrypted_data"])
                private["profile"] = profile
                private["linkedin_url"] = linkedin_url
                execute(conn, "UPDATE job_agent_resumes SET encrypted_data=:data WHERE id=:id AND user_id=:uid",
                        {"data": encrypt_private_data(private), "id": row["id"], "uid": uid()})
                write_log(conn, uid(), "profile_review", "completed", {"resume_id": row["id"]})
        except RuntimeError:
            return private_response(error="Private resume data could not be updated."), 503
        return private_response(ok=True, profile=profile, linkedin_url=linkedin_url)

    @app.delete(base + "/profile")
    @login_required
    @csrf_required
    @limiter.limit("10 per hour")
    def job_agent_delete_profile():
        with database_session(write_lock=True) as conn:
            execute(conn, "DELETE FROM job_agent_resumes WHERE user_id=:uid", {"uid": uid()})
            write_log(conn, uid(), "resume_delete", "completed")
        return private_response(ok=True)

    @app.get(base + "/roles")
    @login_required
    def job_agent_roles():
        try:
            with database_session(read_only=True) as conn:
                profile = get_profile(conn, uid())
        except RuntimeError:
            return private_response(error="Private resume data could not be decrypted."), 503
        return private_response(roles=CareerIntelligenceAgent.role_suggestions(
            profile["profile"] if profile else {}
        ))

    @app.get(base + "/locations")
    @login_required
    @limiter.limit("60 per minute")
    def job_agent_location_suggestions():
        country = request.args.get("country", "")
        query = request.args.get("q", "")
        try:
            locations = search_locations(country, query)
        except ValueError as exc:
            return private_response(error=str(exc)), 400
        except RuntimeError:
            return private_response(error="Location suggestions are temporarily unavailable."), 503
        return private_response(locations=locations)

    @app.get(base + "/preferences")
    @login_required
    def job_agent_get_preferences():
        with database_session(read_only=True) as conn:
            preferences = get_preferences(conn, uid())
        return private_response(preferences=preferences)

    @app.put(base + "/preferences")
    @login_required
    @csrf_required
    @limiter.limit("30 per minute")
    def job_agent_save_preferences():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return private_response(error="Invalid job preferences."), 400
        experience_type = body.get("experience_type")
        country = body.get("country")
        locations = body.get("locations", [])
        work_modes = body.get("work_modes", [])
        employment = body.get("employment_types", [])
        roles = body.get("preferred_roles", [])
        if experience_type not in ("fresher", "experienced"):
            return private_response(error="Choose fresher or experienced."), 400
        if not isinstance(country, str) or not re.fullmatch(r"[a-zA-Z]{2}", country):
            return private_response(error="Choose a country."), 400
        if not all(isinstance(values, list) and len(values) <= 10 and
                   all(isinstance(x, str) and 1 <= len(x.strip()) <= 100 for x in values)
                   for values in (locations, work_modes, employment, roles)):
            return private_response(error="Invalid locations or job preferences."), 400
        if any(x not in ("remote", "hybrid", "on_site") for x in work_modes):
            return private_response(error="Invalid work mode."), 400
        if any(x not in ("full_time", "part_time", "internship", "contract") for x in employment):
            return private_response(error="Invalid employment type."), 400
        years = body.get("years_experience")
        if experience_type == "experienced" and (type(years) not in (int, float) or not 0 <= years <= 80):
            return private_response(error="Enter total years of experience."), 400
        if experience_type == "fresher":
            years = 0
        salary = body.get("salary_min")
        if salary is not None and (type(salary) not in (int, float) or not 0 <= salary <= 10_000_000):
            return private_response(error="Invalid minimum salary."), 400
        for key in ("anywhere", "relocation", "visa_sponsorship"):
            if type(body.get(key, False)) is not bool:
                return private_response(error="Invalid preference option."), 400
        preferences = {
            "experience_type": experience_type, "years_experience": years,
            "country": country.lower(), "locations": list(dict.fromkeys(x.strip() for x in locations)),
            "anywhere": body.get("anywhere", False), "work_modes": list(dict.fromkeys(work_modes)),
            "employment_types": list(dict.fromkeys(employment)), "salary_min": salary,
            "preferred_roles": list(dict.fromkeys(x.strip() for x in roles)),
            "relocation": body.get("relocation", False),
            "visa_sponsorship": body.get("visa_sponsorship", False),
        }
        with database_session(write_lock=True) as conn:
            execute(conn, """
                INSERT INTO job_agent_preferences(user_id,preferences_json,updated_at)
                VALUES(:uid,:data,:stamp)
                ON CONFLICT(user_id) DO UPDATE SET
                    preferences_json=excluded.preferences_json,updated_at=excluded.updated_at
            """, {"uid": uid(), "data": json.dumps(preferences, allow_nan=False), "stamp": stamp()})
            write_log(conn, uid(), "preferences_saved", "completed")
        return private_response(preferences=preferences)

    @app.post(base + "/search")
    @login_required
    @csrf_required
    @limiter.limit("10 per minute")
    def job_agent_search():
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return private_response(error="Invalid job search request."), 400
        page = body.get("page", 1)
        if type(page) is not int or not 1 <= page <= 50:
            return private_response(error="Invalid page."), 400
        try:
            with database_session(read_only=True) as conn:
                profile_record = get_profile(conn, uid())
                preferences = get_preferences(conn, uid())
        except RuntimeError:
            return private_response(error="Private resume data could not be decrypted."), 503
        if not profile_record:
            return private_response(error="Upload and review your resume before searching."), 409
        if not preferences:
            return private_response(error="Complete job preferences before searching."), 409
        country = body.get("country", preferences["country"])
        if not isinstance(country, str) or country.lower() not in ADZUNA_COUNTRIES:
            return private_response(error="The configured job provider does not support this country yet."), 422
        search_roles = body.get("roles") or preferences.get("preferred_roles")
        if not search_roles:
            search_roles = CareerIntelligenceAgent.role_suggestions(profile_record["profile"])
        if not isinstance(search_roles, list) or not search_roles or len(search_roles) > 5 or any(
            not isinstance(item, str) or not 1 <= len(item.strip()) <= 100 for item in search_roles
        ):
            return private_response(error="Choose one or more valid job roles."), 400
        location_terms = [""] if preferences.get("anywhere") else preferences.get("locations") or [""]
        jobs_by_id = {}
        try:
            for role in search_roles[:3]:
                for location in location_terms[:3]:
                    query_terms = [role]
                    if len(preferences.get("work_modes", [])) == 1:
                        query_terms.append(preferences["work_modes"][0].replace("_", " "))
                    if len(preferences.get("employment_types", [])) == 1:
                        query_terms.append(preferences["employment_types"][0].replace("_", " "))
                    results, _ = JobDiscoveryAgent.search(
                        " ".join(query_terms), country, location, page=page, results_per_page=20,
                        salary_min=preferences.get("salary_min"),
                    )
                    for job in results:
                        job["country"] = country.lower()
                        jobs_by_id[(job["source"], job["external_id"])] = job
            jobs = list(jobs_by_id.values())
            with database_session(write_lock=True) as conn:
                for job in jobs:
                    match = JobMatchingAgent.match(profile_record["profile"], preferences, job)
                    job["match"] = match
                    job["availability_verified"] = JobVerificationAgent.verify(job)
                    job["id"] = store_job(conn, uid(), job, match)
                write_log(conn, uid(), "job_search", "completed", {"result_count": len(jobs), "provider": "Adzuna"})
        except ValueError as exc:
            return private_response(error=str(exc)), 400
        except RuntimeError as exc:
            message = str(exc)
            if "adzuna_app_id" in message.casefold():
                return private_response(error=message), 503
            app.logger.warning("Job provider request failed (%s).", type(exc).__name__)
            return private_response(error="The job provider is temporarily unavailable. Retry the search."), 503
        from services.live_progress import publish_progress
        publish_progress(f"Job search completed: {len(jobs)} source listings received.")
        return private_response(jobs=sorted(jobs, key=lambda x: x["match"]["match_percent"], reverse=True),
                                page=page, provider="Adzuna", count=len(jobs))

    @app.get(base + "/list")
    @login_required
    def job_agent_list_jobs():
        query = request.args.get("q", "").strip()[:100]
        saved_only = request.args.get("saved") == "true"
        page = request.args.get("page", "1")
        sort = request.args.get("sort", "match")
        if not page.isdigit() or not 1 <= int(page) <= 1000 or sort not in ("match", "date", "salary"):
            return private_response(error="Invalid job filters."), 400
        params = {"uid": uid()}
        sql = """
            SELECT j.id,j.job_data,j.last_seen_at,
                   CASE WHEN s.job_id IS NULL THEN 0 ELSE 1 END AS saved
            FROM job_agent_discovered_jobs j
            LEFT JOIN job_agent_saved_jobs s ON s.job_id=j.id AND s.user_id=j.user_id
            WHERE j.user_id=:uid
        """
        if saved_only:
            sql += " AND s.job_id IS NOT NULL"
        with database_session(read_only=True) as conn:
            rows = fetch_all(conn, sql, params)
        jobs = []
        for row in rows:
            job = json.loads(row["job_data"])
            job.update(id=row["id"], saved=bool(row["saved"]), last_seen_at=row["last_seen_at"])
            if not query or query.casefold() in " ".join(
                [job.get("title", ""), job.get("company", ""), job.get("location", ""),
                 job.get("description", "")]
            ).casefold():
                jobs.append(job)
        if sort == "date":
            jobs.sort(key=lambda x: x.get("created", ""), reverse=True)
        elif sort == "salary":
            jobs.sort(key=lambda x: x.get("salary_max") or x.get("salary_min") or 0, reverse=True)
        else:
            jobs.sort(key=lambda x: (x.get("match") or {}).get("match_percent", 0), reverse=True)
        total = len(jobs)
        start = (int(page) - 1) * 20
        return private_response(jobs=jobs[start:start + 20], page=int(page), page_size=20, total=total)

    @app.get(base + "/<job_id>")
    @login_required
    def job_agent_get_job(job_id):
        with database_session(read_only=True) as conn:
            job = load_job(conn, job_id)
            if job:
                saved = fetch_one(conn, "SELECT 1 AS found FROM job_agent_saved_jobs WHERE user_id=:uid AND job_id=:job",
                                  {"uid": uid(), "job": job_id})
                job["saved"] = bool(saved)
        if not job:
            return private_response(error="Job not found."), 404
        return private_response(job=job)

    @app.get(base + "/<job_id>/interview-preparation")
    @login_required
    @limiter.limit("30 per minute")
    def job_agent_interview_preparation(job_id):
        try:
            with database_session(read_only=True) as conn:
                job = load_job(conn, job_id)
                profile_record = get_profile(conn, uid())
        except RuntimeError:
            return private_response(error="Private resume data could not be decrypted."), 503
        if not job:
            return private_response(error="Job not found."), 404
        profile = profile_record["profile"] if profile_record else {}
        return private_response(preparation=InterviewPreparationAgent.prepare(job, profile))

    @app.post(base + "/saved")
    @login_required
    @csrf_required
    @limiter.limit("60 per hour")
    def job_agent_save_job():
        body = request.get_json(silent=True)
        job_id = body.get("job_id") if isinstance(body, dict) else None
        if not isinstance(job_id, str) or not re.fullmatch(r"[a-f0-9]{64}", job_id):
            return private_response(error="Invalid job."), 400
        with database_session(write_lock=True) as conn:
            if not fetch_one(conn, "SELECT id FROM job_agent_discovered_jobs WHERE id=:job AND user_id=:uid",
                             {"job": job_id, "uid": uid()}):
                return private_response(error="Job not found."), 404
            execute(conn, """
                INSERT INTO job_agent_saved_jobs(user_id,job_id,created_at)
                VALUES(:uid,:job,:stamp) ON CONFLICT(user_id,job_id) DO NOTHING
            """, {"uid": uid(), "job": job_id, "stamp": stamp()})
        return private_response(saved=True)

    @app.delete(base + "/saved/<job_id>")
    @login_required
    @csrf_required
    @limiter.limit("60 per hour")
    def job_agent_unsave_job(job_id):
        with database_session(write_lock=True) as conn:
            execute(conn, "DELETE FROM job_agent_saved_jobs WHERE user_id=:uid AND job_id=:job",
                    {"uid": uid(), "job": job_id})
        return private_response(saved=False)

    @app.get(base + "/applications")
    @login_required
    def job_agent_applications():
        try:
            with database_session(read_only=True) as conn:
                rows = fetch_all(conn, """
                    SELECT a.id,a.status,a.status_note,a.submitted_at,a.created_at,a.updated_at,
                           j.id AS job_id,j.job_data
                    FROM job_agent_applications a
                    JOIN job_agent_discovered_jobs j ON j.id=a.job_id AND j.user_id=a.user_id
                    WHERE a.user_id=:uid ORDER BY a.updated_at DESC LIMIT 200
                """, {"uid": uid()})
                applications = []
                for row in rows:
                    job = json.loads(row["job_data"])
                    applications.append({
                        "id": row["id"], "status": row["status"],
                        "status_note": decrypt_private_data(row["status_note"])["note"] if row["status_note"] else "",
                        "submitted_at": row["submitted_at"],
                        "created_at": row["created_at"], "updated_at": row["updated_at"],
                        "job_id": row["job_id"], "title": job.get("title"),
                        "company": job.get("company"), "url": job.get("url"),
                    })
        except RuntimeError:
            return private_response(error="Private application data could not be decrypted."), 503
        return private_response(applications=applications)

    @app.post(base + "/applications")
    @login_required
    @csrf_required
    @limiter.limit("20 per hour")
    def job_agent_prepare_application():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or set(body) - {"job_id", "fields", "generate_cover_letter"}:
            return private_response(error="Invalid application preparation request."), 400
        job_id = body.get("job_id")
        fields = body.get("fields", {})
        if not isinstance(job_id, str) or not re.fullmatch(r"[a-f0-9]{64}", job_id) or not isinstance(fields, dict):
            return private_response(error="Invalid application information."), 400
        try:
            fields = clean_application_fields(fields)
            json.dumps(fields, allow_nan=False)
            if len(json.dumps(fields, allow_nan=False).encode("utf-8")) > 16_000:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            return private_response(error="Application information is too large or invalid."), 400
        try:
            with database_session(read_only=True) as conn:
                job = load_job(conn, job_id)
                profile_record = get_profile(conn, uid())
        except RuntimeError:
            return private_response(error="Private resume data could not be decrypted."), 503
        if not job:
            return private_response(error="Job not found."), 404
        profile = profile_record["profile"] if profile_record else {}
        try:
            prepared = ApplicationPreparationAgent.prepare(profile, current_user.email, job)
            prepared["fields"].update(fields)
            if body.get("generate_cover_letter") is True:
                prepared["cover_letter"] = CoverLetterGenerationAgent.generate(prepared["fields"])
            else:
                prepared["cover_letter"] = str(fields.get("cover_letter", ""))[:12000]
            screening = prepared["fields"].get("screening_answers", {})
            if not isinstance(screening, dict):
                return private_response(error="Screening questions and answers must be editable text."), 400
            prepared["missing_mandatory"] = [
                key for key in ("name", "email")
                if not str(prepared["fields"].get(key, "")).strip()
            ]
            prepared["submission_mode"] = "assisted"
            encrypted = encrypt_private_data(prepared)
        except RuntimeError:
            return private_response(error="Private application data could not be encrypted."), 503
        application_id = uuid.uuid4().hex
        draft_id = uuid.uuid4().hex
        timestamp = stamp()
        try:
            with database_session(write_lock=True) as conn:
                existing = fetch_one(conn, """
                    SELECT id,status FROM job_agent_applications
                    WHERE user_id=:uid AND job_id=:job
                """, {"uid": uid(), "job": job_id})
                if existing and existing["status"] != "draft":
                    return private_response(error="An application already exists for this job; duplicate applications are blocked."), 409
                if existing:
                    application_id = existing["id"]
                    draft = fetch_one(conn, "SELECT id FROM job_agent_application_drafts WHERE user_id=:uid AND job_id=:job",
                                      {"uid": uid(), "job": job_id})
                    draft_id = draft["id"]
                    execute(conn, """
                        UPDATE job_agent_application_drafts SET encrypted_payload=:payload,
                            updated_at=:stamp WHERE id=:id AND user_id=:uid
                    """, {"payload": encrypted, "stamp": timestamp, "id": draft_id, "uid": uid()})
                    execute(conn, """
                        UPDATE job_agent_applications SET updated_at=:stamp
                        WHERE id=:id AND user_id=:uid AND status='draft'
                    """, {"stamp": timestamp, "id": application_id, "uid": uid()})
                else:
                    execute(conn, """
                        INSERT INTO job_agent_application_drafts(
                            id,user_id,job_id,encrypted_payload,status,created_at,updated_at
                        ) VALUES(:id,:uid,:job,:payload,'draft',:stamp,:stamp)
                    """, {"id": draft_id, "uid": uid(), "job": job_id, "payload": encrypted, "stamp": timestamp})
                    execute(conn, """
                        INSERT INTO job_agent_applications(
                            id,user_id,job_id,draft_id,status,created_at,updated_at
                        ) VALUES(:id,:uid,:job,:draft,'draft',:stamp,:stamp)
                    """, {"id": application_id, "uid": uid(), "job": job_id, "draft": draft_id, "stamp": timestamp})
                write_log(conn, uid(), "application_preparation", "completed", {"job_id": job_id})
        except RuntimeError:
            return private_response(error="Private application data could not be saved."), 503
        return private_response(
            application_id=application_id, status="draft",
            fields=prepared["fields"], cover_letter=prepared["cover_letter"],
            missing_mandatory=prepared["missing_mandatory"], submission_mode="assisted",
            screening_answers=prepared["fields"].get("screening_answers", {}),
        ), 201 if not existing else 200

    @app.put(base + "/applications/<application_id>")
    @login_required
    @csrf_required
    @limiter.limit("30 per minute")
    def job_agent_update_application(application_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or set(body) - {"fields", "cover_letter"}:
            return private_response(error="Invalid application draft."), 400
        with database_session(read_only=True) as conn:
            row = fetch_one(conn, """
                SELECT d.id,d.encrypted_payload,a.status
                FROM job_agent_applications a
                JOIN job_agent_application_drafts d ON d.id=a.draft_id AND d.user_id=a.user_id
                WHERE a.id=:id AND a.user_id=:uid
            """, {"id": application_id, "uid": uid()})
        if not row:
            return private_response(error="Application draft not found."), 404
        if row["status"] != "draft":
            return private_response(error="Only draft applications can be edited."), 409
        try:
            prepared = decrypt_private_data(row["encrypted_payload"])
            fields = clean_application_fields(body.get("fields", prepared.get("fields", {})))
            prepared["fields"] = fields
            if "cover_letter" in body:
                if not isinstance(body["cover_letter"], str) or len(body["cover_letter"]) > 12000:
                    return private_response(error="Invalid cover letter."), 400
                prepared["cover_letter"] = body["cover_letter"]
            prepared["missing_mandatory"] = [
                key for key in ("name", "email") if not str(fields.get(key, "")).strip()
            ]
            encrypted = encrypt_private_data(prepared)
        except RuntimeError:
            return private_response(error="Private application data could not be updated."), 503
        with database_session(write_lock=True) as conn:
            execute(conn, """
                UPDATE job_agent_application_drafts SET encrypted_payload=:payload,updated_at=:stamp
                WHERE id=:id AND user_id=:uid
            """, {"payload": encrypted, "stamp": stamp(), "id": row["id"], "uid": uid()})
            execute(conn, "UPDATE job_agent_applications SET updated_at=:stamp WHERE id=:id AND user_id=:uid",
                    {"stamp": stamp(), "id": application_id, "uid": uid()})
        return private_response(ok=True, missing_mandatory=prepared["missing_mandatory"])

    @app.post(base + "/applications/<application_id>/open")
    @login_required
    @csrf_required
    @limiter.limit("20 per hour")
    def job_agent_open_application(application_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or body.get("final_confirmation") is not True:
            return private_response(error="Review and confirm the application before opening the employer page."), 400
        with database_session(read_only=True) as conn:
            row = fetch_one(conn, """
                SELECT a.job_id,a.status,d.id AS draft_id,d.encrypted_payload,j.job_data
                FROM job_agent_applications a
                JOIN job_agent_application_drafts d ON d.id=a.draft_id AND d.user_id=a.user_id
                JOIN job_agent_discovered_jobs j ON j.id=a.job_id AND j.user_id=a.user_id
                WHERE a.id=:id AND a.user_id=:uid
            """, {"id": application_id, "uid": uid()})
        if not row:
            return private_response(error="Application not found."), 404
        if row["status"] != "draft":
            return private_response(error="This application is no longer an editable draft."), 409
        try:
            prepared = decrypt_private_data(row["encrypted_payload"])
        except RuntimeError:
            return private_response(error="Private application data could not be read."), 503
        if prepared.get("missing_mandatory"):
            return private_response(error="Complete mandatory fields before continuing.",
                                    missing_mandatory=prepared["missing_mandatory"]), 400
        job = json.loads(row["job_data"])
        link = urlsplit(job.get("url", ""))
        if link.scheme != "https" or not link.hostname:
            return private_response(error="The original application page is unavailable."), 409
        timestamp = stamp()
        with database_session(write_lock=True) as conn:
            execute(conn, """
                UPDATE job_agent_applications SET status='awaiting_confirmation',updated_at=:stamp
                WHERE id=:id AND user_id=:uid AND status='draft'
            """, {"stamp": timestamp, "id": application_id, "uid": uid()})
            execute(conn, """
                UPDATE job_agent_application_drafts SET status='awaiting_confirmation',updated_at=:stamp
                WHERE id=:id AND user_id=:uid
            """, {"stamp": timestamp, "id": row["draft_id"], "uid": uid()})
            write_log(conn, uid(), "assisted_application_open", "awaiting_confirmation", {"job_id": row["job_id"]})
        submission = ApplicationSubmissionAgent.submit()
        return private_response(status="awaiting_confirmation", submitted=submission["submitted"],
                                url=job["url"], submission_mode="assisted",
                                message=submission["message"])

    @app.put(base + "/applications/<application_id>/status")
    @login_required
    @csrf_required
    @limiter.limit("60 per hour")
    def job_agent_update_application_status(application_id):
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or set(body) - {"status", "note", "user_confirmed_submission"}:
            return private_response(error="Invalid application status update."), 400
        try:
            status = ApplicationTrackingAgent.normalize_status(body.get("status"))
        except ValueError as exc:
            return private_response(error=str(exc)), 400
        note = body.get("note", "")
        if not isinstance(note, str) or len(note) > 1000:
            return private_response(error="Status note cannot exceed 1,000 characters."), 400
        if status == "submitted" and body.get("user_confirmed_submission") is not True:
            return private_response(error="Confirm that you submitted the application on the employer's website."), 400
        timestamp = stamp()
        with database_session(write_lock=True) as conn:
            row = fetch_one(conn, "SELECT id FROM job_agent_applications WHERE id=:id AND user_id=:uid",
                            {"id": application_id, "uid": uid()})
            if not row:
                return private_response(error="Application not found."), 404
            try:
                protected_note = encrypt_private_data({"note": note.strip()}) if note.strip() else ""
            except RuntimeError:
                return private_response(error="Private status notes could not be encrypted."), 503
            execute(conn, """
                UPDATE job_agent_applications SET status=:status,status_note=:note,
                    submitted_at=CASE WHEN :status='submitted' THEN :stamp ELSE submitted_at END,
                    updated_at=:stamp WHERE id=:id AND user_id=:uid
            """, {"status": status, "note": protected_note, "stamp": timestamp,
                  "id": application_id, "uid": uid()})
            write_log(conn, uid(), "application_status_update", "completed", {"status": status})
        return private_response(status=status, user_updated=True)

    @app.get(base + "/history")
    @login_required
    def job_agent_history():
        with database_session(read_only=True) as conn:
            logs = fetch_all(conn, """
                SELECT action,status,details_json,created_at
                FROM job_agent_execution_logs WHERE user_id=:uid
                ORDER BY created_at DESC LIMIT 100
            """, {"uid": uid()})
        return private_response(logs=[{
            "action": row["action"], "status": row["status"],
            "details": json.loads(row["details_json"]), "created_at": row["created_at"],
        } for row in logs])

