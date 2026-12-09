"""Privacy-conscious resume, discovery, matching, and application helpers."""
import hashlib
import html
import json
import os
import re
import time
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from io import BytesIO
from urllib.parse import urlsplit
from xml.etree import ElementTree

import requests
from cryptography.fernet import Fernet, InvalidToken

from database.database_backend import execute, fetch_all, fetch_one


MAX_RESUME_BYTES = 8 * 1024 * 1024
MAX_RESUME_TEXT = 300_000
ADZUNA_COUNTRIES = {
    "at", "au", "be", "br", "ca", "ch", "de", "es", "fr", "gb", "in",
    "it", "mx", "nl", "nz", "pl", "ru", "sg", "us", "za",
}
SKILL_TERMS = (
    "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
    "sql", "nosql", "react", "angular", "vue", "node.js", "flask", "django",
    "fastapi", "spring", "aws", "azure", "gcp", "docker", "kubernetes",
    "terraform", "linux", "git", "machine learning", "deep learning",
    "artificial intelligence", "generative ai", "agentic ai", "llm",
    "natural language processing", "computer vision", "pytorch", "tensorflow",
    "scikit-learn", "data analysis", "data engineering", "pandas", "excel",
    "power bi", "tableau", "financial analysis", "accounting", "payroll",
    "recruiting", "talent acquisition", "human resources", "marketing",
    "sales", "project management", "product management", "communication",
    "customer service", "seo", "digital marketing", "risk management",
    "compliance", "audit", "supply chain", "operations", "teaching",
    "healthcare", "nursing", "design", "figma", "cybersecurity", "testing",
    "quality assurance", "automation", "ci/cd", "agile", "scrum",
)


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def _strip_markup(value):
    parser = _TextExtractor()
    parser.feed(value or "")
    return re.sub(r"\s+", " ", html.unescape(" ".join(parser.parts))).strip()


def _cipher():
    secret = os.getenv("JOB_DATA_ENCRYPTION_KEY") or os.getenv("FLASK_SECRET_KEY")
    if not secret or len(secret) < 32:
        raise RuntimeError("Configure JOB_DATA_ENCRYPTION_KEY or a stable FLASK_SECRET_KEY.")
    digest = hashlib.sha256(("agentic-nexus-job-data:" + secret).encode("utf-8")).digest()
    return Fernet(__import__("base64").urlsafe_b64encode(digest))


def encrypt_private_data(value):
    return _cipher().encrypt(json.dumps(value, ensure_ascii=False).encode("utf-8")).decode("ascii")


def decrypt_private_data(value):
    try:
        decoded = _cipher().decrypt(value.encode("ascii"))
        result = json.loads(decoded.decode("utf-8"))
    except (InvalidToken, ValueError, TypeError, UnicodeError):
        raise RuntimeError("Private job data could not be decrypted.") from None
    if not isinstance(result, dict):
        raise RuntimeError("Private job data is invalid.")
    return result


def extract_document_text(filename, blob):
    extension = os.path.splitext(filename.lower())[1]
    if not isinstance(blob, bytes) or not blob or len(blob) > MAX_RESUME_BYTES:
        raise ValueError("Resume must be a non-empty file no larger than 8 MB.")
    if extension == ".txt":
        if b"\x00" in blob:
            raise ValueError("TXT resume contains invalid binary data.")
        text = blob.decode("utf-8-sig", errors="replace")
    elif extension == ".pdf":
        if not blob.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF resume.")
        from pypdf import PdfReader
        try:
            reader = PdfReader(BytesIO(blob), strict=True)
            if len(reader.pages) > 100:
                raise ValueError("Resume PDF must contain no more than 100 pages.")
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError("Resume PDF could not be read.") from exc
    elif extension == ".docx":
        if not blob.startswith(b"PK"):
            raise ValueError("Invalid DOCX resume.")
        try:
            with zipfile.ZipFile(BytesIO(blob)) as archive:
                item = archive.getinfo("word/document.xml")
                if item.file_size > MAX_RESUME_TEXT * 4 or item.compress_size > MAX_RESUME_BYTES:
                    raise ValueError("DOCX resume content exceeds the processing limit.")
                with archive.open(item) as source:
                    document = source.read(MAX_RESUME_TEXT * 4 + 1)
                if len(document) > MAX_RESUME_TEXT * 4:
                    raise ValueError("DOCX resume content exceeds the processing limit.")
                from defusedxml.ElementTree import fromstring as safe_xml_fromstring
                root = safe_xml_fromstring(document)
                text = "\n".join(
                    part.text or "" for part in root.iter()
                    if part.tag.endswith("}t")
                )
        except (KeyError, zipfile.BadZipFile, ValueError, ElementTree.ParseError):
            raise ValueError("Resume DOCX could not be read.") from None
    else:
        raise ValueError("Resume must be a PDF, DOCX, or TXT file.")
    text = text.replace("\x00", "")
    if not text.strip():
        raise ValueError("No readable text was found in the resume.")
    return text[:MAX_RESUME_TEXT]



RESUME_SECTION_HEADINGS = {
    "education": (
        "education", "qualifications", "qualification",
        "academic qualifications", "academic background",
        "educational qualifications", "academic details",
        "educational background", "academic profile",
        "academic record", "education details"
    ),
    "experience": (
        "experience", "work experience",
        "professional experience", "employment history",
        "work history", "employment", "internship",
        "internships", "industrial training",
        "training experience", "professional history",
        "internship experience", "work experience and internships"
    ),
    "projects": (
        "project", "projects", "academic projects",
        "personal projects", "technical projects",
        "major projects", "minor projects",
        "project experience", "project work",
        "key projects", "professional projects"
    ),
    "certifications": (
        "certifications", "certification",
        "certificates", "certificate", "licenses",
        "licenses and certifications", "courses",
        "training and certifications",
        "certifications and achievements"
    ),
    "skills": (
        "skills", "technical skills", "core skills",
        "soft skills", "key skills", "hard skills",
        "technical proficiency", "competencies",
        "programming languages", "tools and technologies",
        "technical expertise", "skills and technologies"
    ),
    "companies": (
        "previous companies", "companies",
        "employers", "previous employers"
    ),
    "other": (
        "summary", "professional summary",
        "career objective", "objective", "profile",
        "about me", "personal details", "contact",
        "languages", "interests", "hobbies",
        "references", "declaration", "achievements",
        "awards", "publications", "activities",
        "extracurricular activities", "strengths"
    )
}


def _heading_category(value):
    normalized = re.sub(
        r"[^a-z0-9]+", " ", value.lower()
    ).strip()

    for category, names in RESUME_SECTION_HEADINGS.items():
        if normalized in names:
            return category

    return None


def _section(text, headings):
    targets = set()

    for heading in headings:
        category = _heading_category(heading)
        if category:
            targets.add(category)

    captured = []
    active = None

    for line in text.splitlines():
        clean = line.strip()

        if not clean:
            continue

        head, separator, rest = clean.partition(":")
        category = _heading_category(
            head if separator else clean
        )

        if category:
            active = category

            if active in targets and separator and rest.strip():
                captured.append(rest.strip()[:500])

            continue

        if active in targets:
            captured.append(clean[:500])

    return list(dict.fromkeys(captured))[:100]


def analyze_resume(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Resume text is required.")
    email = re.search(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", text, re.I)
    phone = re.search(r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,4}[\s.-]?\d{4}(?!\w)", text)
    lines = [line.strip(" |,-") for line in text.splitlines() if line.strip()]
    name = next((line for line in lines[:8] if len(line) <= 80 and
                 not re.search(r"@|https?://|resume|curriculum|linkedin", line, re.I) and
                 not re.search(r"\d{3}", line)), "")
    skills = sorted({
        skill for skill in SKILL_TERMS
        if re.search(r"(?<![A-Za-z0-9+#])" + re.escape(skill) + r"(?![A-Za-z0-9+#])", text, re.I)
    })
    experience_match = re.search(r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b", text, re.I)

    qualifications = _section(text, ("education",))
    projects = _section(text, ("projects",))
    certifications = _section(text, ("certifications",))
    experience = _section(text, ("experience",))

    # Preserve explicitly listed skills beyond the fixed dictionary.
    listed_skills = _section(text, ("skills",))

    for line in listed_skills:
        for item in re.split(r"[,;|]", line):
            item = item.strip(" -?\t")

            if 1 < len(item) <= 120:
                skills.append(item)

    skills = sorted(
        dict.fromkeys(item.lower() for item in skills)
    )[:100]

    # Recover degree details when education headings are missing.
    if not qualifications:
        degree_pattern = (
            r"\b(?:bachelor|master|diploma|"
            r"b\.?\s?tech|m\.?\s?tech|"
            r"bca|mca|bsc|msc|mba|bba|"
            r"b\.?\s?com|m\.?\s?com|"
            r"university|college|"
            r"secondary school)\b"
        )

        qualifications = [
            line[:500] for line in lines
            if re.search(degree_pattern, line, re.I)
        ][:100]

    # Extract explicitly identified employers.
    companies = _section(text, ("companies",))

    company_patterns = [
        r"(?:company|organization|organisation|employer)\s*[:\-]\s*(.+)",
        r"(?:\bat\b|@)\s+([A-Z][A-Za-z0-9&., -]{1,100})",
        r"([A-Z][A-Za-z0-9&., -]{1,80}\b(?:Pvt\.?\s*Ltd\.?|Private Limited|Limited|LLP|Inc\.?|Corporation|Technologies|Solutions))"
    ]

    for line in experience:
        for pattern in company_patterns:
            found = re.search(pattern, line, re.I)

            if found:
                company = found.group(1)
                company = company.split(" | ")[0]
                company = company.strip(" ,.-")

                if company:
                    companies.append(company[:500])

    companies = list(dict.fromkeys(companies))[:100]

    domains = {
        "AI/ML": ("machine learning", "deep learning", "artificial intelligence", "pytorch", "tensorflow"),
        "Agentic AI": ("agentic ai", "multi-agent", "llm agent", "ai agent"),
        "Software Development": ("software", "developer", "programming", "react", "java", "python"),
        "Finance": ("finance", "accounting", "financial", "audit", "banking"),
        "HR": ("human resources", "recruiting", "talent acquisition", "hr"),
        "Marketing": ("marketing", "seo", "campaign", "digital marketing"),
        "Healthcare": ("healthcare", "nursing", "clinical", "patient care"),
        "Education": ("teaching", "education", "curriculum", "instructor"),
        "Operations": ("operations", "supply chain", "logistics", "procurement"),
    }
    matched_domains = [
        domain for domain, terms in domains.items()
        if any(re.search(r"\b" + re.escape(term) + r"\b", text, re.I) for term in terms)
    ]
    tech_domains = {"AI/ML", "Agentic AI", "Software Development"}
    if any(domain in tech_domains for domain in matched_domains):
        matched_domains.append("IT")
    elif matched_domains:
        matched_domains.append("Non-IT")
    return {
        "name": name,
        "email": email.group(0) if email else "",
        "phone": phone.group(0).strip() if phone else "",
        "qualifications": qualifications,
        "skills": skills,
        "experience": experience,
        "years_experience": float(experience_match.group(1)) if experience_match else None,
        "projects": projects,
        "certifications": certifications,
        "previous_companies": companies,
        "professional_domains": matched_domains or ["Other"],
    }



# RESUME_CLASSIFICATION_V2

_original_analyze_resume = analyze_resume


def _clean_resume_qualifications(text, extracted):
    degree_pattern = re.compile(
        r"\b(?:BCA|MCA|BBA|MBA|BSc|MSc|BCom|MCom|"
        r"B\.?\s*Tech|M\.?\s*Tech|B\.?\s*E|"
        r"bachelor|master|diploma|PhD|"
        r"secondary|senior secondary|"
        r"10th|12th|matriculation|"
        r"class\s*(?:10|12|XII|X))\b",
        re.I
    )

    summary_pattern = re.compile(
        r"\b(?:with skills|skilled in|proficient in|"
        r"passionate about|seeking opportunities|"
        r"hands-on experience|experienced in|"
        r"knowledge of|looking for)\b",
        re.I
    )

    table_headers = re.compile(
        r"^(?:qualification|board|university|"
        r"percentage|year|marks|grade|result|"
        r"institution|education|course|cgpa|"
        r"passing year|school|college)"
        r"(?:[\s/|,:.-]+(?:qualification|board|"
        r"university|percentage|year|marks|grade|"
        r"result|institution|education|course|"
        r"cgpa|passing year|school|college))*"
        r"[\s/|,:.-]*$",
        re.I
    )

    result = []

    def add(line):
        line = re.sub(r"\s+", " ", line).strip(" |,-")

        if not line:
            return

        if summary_pattern.search(line):
            return

        if table_headers.fullmatch(line):
            return

        if line not in result:
            result.append(line[:500])

    # Keep valid education section entries.
    for item in extracted or []:
        add(str(item))

    # Recover missing academic rows from the resume.
    for line in text.splitlines():

        if summary_pattern.search(line):
            continue

        if degree_pattern.search(line):

            if re.search(
                r"\b(?:developed|implemented|built|"
                r"designed|seeking|project|graduate with)\b",
                line,
                re.I
            ):
                continue

            add(line)

    return result[:100]


def analyze_resume(text):

    profile = _original_analyze_resume(text)

    profile["qualifications"] = (
        _clean_resume_qualifications(
            text,
            profile.get("qualifications", [])
        )
    )

    additional_skills = (
        "REST APIs",
        "REST API",
        "LangGraph",
        "LangChain",
        "PyTest",
        "Postman",
        "GitLab",
        "GitHub",
        "PostgreSQL",
        "MySQL",
        "MongoDB",
        "SQLite",
        "HTML",
        "CSS",
        "FastAPI",
        "Flask",
        "Docker",
        "Redis",
        "MCP",
        "RAG",
        "API Testing",
        "Unit Testing",
        "Software Testing",
        "Prompt Engineering",
        "Teamwork",
        "Problem Solving",
        "Leadership",
        "Time Management",
        "Microsoft Office",
        "Tally",
        "Bookkeeping",
        "Data Entry"
    )

    skills = {
        str(skill).strip().lower()
        for skill in profile.get("skills", [])
        if str(skill).strip()
    }

    for skill in additional_skills:

        pattern = (
            r"(?<![A-Za-z0-9+#])"
            + re.escape(skill)
            + r"(?![A-Za-z0-9+#])"
        )

        if re.search(pattern, text, re.I):
            skills.add(skill.lower())

    if "rest apis" in skills:
        skills.discard("rest api")

    profile["skills"] = sorted(skills)[:100]

    # Remove exact duplicate entries.
    for key in (
        "qualifications",
        "experience",
        "projects",
        "certifications",
        "previous_companies",
        "professional_domains"
    ):
        values = profile.get(key, [])

        if isinstance(values, list):
            profile[key] = list(
                dict.fromkeys(
                    str(value).strip()
                    for value in values
                    if str(value).strip()
                )
            )

    return profile



def provider_status():
    ready = bool(os.getenv("ADZUNA_APP_ID", "").strip() and os.getenv("ADZUNA_APP_KEY", "").strip())
    return {
        "provider": "Adzuna",
        "configured": ready,
        "supported_countries": sorted(ADZUNA_COUNTRIES),
        "submission_integration": False,
        "linkedin_integration": False,
    }


def _country_code(value):
    if not isinstance(value, str) or value.strip().lower() not in ADZUNA_COUNTRIES:
        raise ValueError("Adzuna currently supports search in selected countries only.")
    return value.strip().lower()


def search_locations(country, query):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 100:
        raise ValueError("Enter a location search.")
    if not provider_status()["configured"]:
        return []
    country = _country_code(country)
    params = {
        "app_id": os.environ["ADZUNA_APP_ID"].strip(),
        "app_key": os.environ["ADZUNA_APP_KEY"].strip(),
        "what": query.strip(),
        "content-type": "application/json",
    }
    try:
        response = requests.get(
            f"https://api.adzuna.com/v1/api/locations/{country}",
            params=params, timeout=(4, 10),
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise RuntimeError("Location suggestions are temporarily unavailable.") from exc
    raw = payload.get("locations", payload.get("results", [])) if isinstance(payload, dict) else []
    found = []
    for item in raw[:30] if isinstance(raw, list) else []:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            location = item.get("location", item)
            if isinstance(location, dict):
                name = location.get("display_name") or location.get("name") or ""
            elif isinstance(location, list):
                name = ", ".join(str(part) for part in location if isinstance(part, str))
            else:
                name = str(location) if location else ""
        else:
            name = ""
        name = re.sub(r"\s+", " ", str(name)).strip()
        if name and len(name) <= 100 and name.casefold() not in {x.casefold() for x in found}:
            found.append(name)
    return found[:15]


def search_provider(query, country, location="", page=1, results_per_page=20, salary_min=None):
    state = provider_status()
    if not state["configured"]:
        raise RuntimeError("Job search is unavailable: configure ADZUNA_APP_ID and ADZUNA_APP_KEY.")
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
        raise ValueError("Enter a job title or skills search.")
    if type(page) is not int or not 1 <= page <= 50:
        raise ValueError("Invalid job search page.")
    country = _country_code(country)
    limit = max(1, min(20, int(results_per_page)))
    params = {
        "app_id": os.environ["ADZUNA_APP_ID"].strip(),
        "app_key": os.environ["ADZUNA_APP_KEY"].strip(),
        "results_per_page": limit,
        "what": query.strip(),
        "content-type": "application/json",
    }
    if location:
        params["where"] = location[:100]
    if salary_min is not None:
        params["salary_min"] = int(salary_min)
    url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
    response = None
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, timeout=(4, 15))
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(0.25 * (attempt + 1))
                continue
            response.raise_for_status()
            break
        except requests.RequestException as exc:
            if attempt == 2:
                raise RuntimeError("Adzuna job search failed; retry later.") from exc
            time.sleep(0.25 * (attempt + 1))
    try:
        payload = response.json()
    except (ValueError, AttributeError) as exc:
        raise RuntimeError("Adzuna returned an invalid response.") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise RuntimeError("Adzuna returned an unexpected response.")
    jobs = []
    for item in payload["results"][:limit]:
        if not isinstance(item, dict):
            continue
        external_id = str(item.get("id", ""))[:100]
        link = item.get("redirect_url", "")
        try:
            parsed = urlsplit(link)
        except ValueError:
            continue
        if not external_id or parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            continue
        company = item.get("company") or {}
        location_data = item.get("location") or {}
        description = _strip_markup(str(item.get("description", "")))[:12000]
        required_years = re.search(r"\b(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)\b", description, re.I)
        jobs.append({
            "source": "Adzuna",
            "external_id": external_id,
            "title": str(item.get("title", ""))[:240],
            "company": str(company.get("display_name", "Not provided"))[:200],
            "location": str(location_data.get("display_name", "Not provided"))[:240],
            "description": description,
            "url": link[:2000],
            "salary_min": item.get("salary_min"),
            "salary_max": item.get("salary_max"),
            "vacancy_count": item.get("vacancies") if type(item.get("vacancies")) is int and item.get("vacancies") >= 0 else None,
            "required_experience": float(required_years.group(1)) if required_years else None,
            "work_modes": [
                mode for mode, pattern in (
                    ("remote", r"\bremote\b"),
                    ("hybrid", r"\bhybrid\b"),
                    ("on_site", r"\bon[- ]site\b|\bin[- ]office\b"),
                ) if re.search(pattern, (str(item.get("title", "")) + " " + description), re.I)
            ],
            "created": str(item.get("created", ""))[:80],
            "contract_type": str(item.get("contract_type", ""))[:80],
            "category": str((item.get("category") or {}).get("label", ""))[:120],
            "skills": extract_job_skills(description),
            "availability_verified_at": datetime.now(timezone.utc).isoformat(),
        })
    count = payload.get("count", len(jobs))
    return jobs, count if type(count) is int and count >= 0 else len(jobs)


def extract_job_skills(description):
    return sorted({
        skill for skill in SKILL_TERMS
        if re.search(r"(?<![A-Za-z0-9+#])" + re.escape(skill) + r"(?![A-Za-z0-9+#])", description, re.I)
    })


def match_job(profile, preferences, job):
    profile = profile or {}
    preferences = preferences or {}
    resume_skills = {str(s).casefold() for s in profile.get("skills", []) if isinstance(s, str)}
    requirements = set(job.get("skills") or extract_job_skills(job.get("description", "")))
    matched = sorted(skill for skill in requirements if skill.casefold() in resume_skills)
    missing = sorted(skill for skill in requirements if skill.casefold() not in resume_skills)
    skill_score = 0 if not requirements else len(matched) / len(requirements)
    score = 55 * skill_score
    reasons = []
    if requirements:
        reasons.append(f"{len(matched)} of {len(requirements)} identified skills match.")
    else:
        reasons.append("The listing did not expose identifiable skills for comparison.")
    experience_years = profile.get("years_experience")
    required_experience = job.get("required_experience")
    if required_experience is None:
        requirement_match = re.search(r"(\d+(?:\.\d+)?)\s*\+?\s*(?:years?|yrs?)", job.get("description", ""), re.I)
        required_experience = float(requirement_match.group(1)) if requirement_match else None
    eligible = None
    if required_experience is not None and experience_years is not None:
        need = float(required_experience)
        eligible = float(experience_years) >= need
        score += 15 if eligible else 0
        reasons.append("Experience requirement is met." if eligible else "Experience requirement exceeds the resume's stated years.")
    elif required_experience is None and experience_years is not None:
        score += 7.5
        reasons.append("Resume includes stated experience; listing has no clear minimum.")
    else:
        reasons.append("Experience eligibility needs user review.")
    domains = [str(x).casefold() for x in profile.get("professional_domains", [])]
    category = str(job.get("category", "")).casefold()
    title = str(job.get("title", "")).casefold()
    if domains and any(d in (category + " " + title) or
                       (d == "software development" and any(w in title for w in ("developer", "engineer", "software"))) or
                       (d == "ai/ml" and any(w in title for w in ("machine learning", "ai ", "data scientist")))
                       for d in domains):
        score += 10
        reasons.append("Role title or provider category aligns with a detected professional domain.")
    else:
        reasons.append("Domain alignment is not established by the available listing.")
    locations = preferences.get("locations", [])
    wanted_country = str(preferences.get("country", "")).casefold()
    wanted = " ".join(str(item) for item in locations).casefold()
    actual_location = str(job.get("location", "")).casefold()
    location_match = preferences.get("anywhere", False) or not wanted_country or (
        str(job.get("country", "")).casefold() == wanted_country
    ) or wanted_country in actual_location or any(
        word in actual_location for word in re.findall(r"[a-z0-9]+", wanted) if len(word) > 2
    )
    score += 10 if location_match else 0
    reasons.append("Location matches the selected region." if location_match else "Location does not match the selected region.")
    score += 10 if profile.get("qualifications") else 0
    if profile.get("qualifications"):
        reasons.append("Resume includes education or qualifications for review.")
    return {
        "match_percent": round(min(100, score)),
        "matched_skills": matched,
        "missing_skills": missing,
        "eligible": eligible,
        "reasons": reasons,
    }


def store_job(conn, uid, job, match):
    encoded = json.dumps({**job, "match": match}, ensure_ascii=False, allow_nan=False)
    ident = hashlib.sha256(
        (str(uid) + ":" + job["source"] + ":" + job["external_id"]).encode()
    ).hexdigest()
    execute(conn, """
        INSERT INTO job_agent_discovered_jobs(
            id,user_id,source,external_id,title,company,location,job_data,first_seen_at,last_seen_at
        ) VALUES(:id,:uid,:source,:external,:title,:company,:location,:data,:stamp,:stamp)
        ON CONFLICT(user_id,source,external_id) DO UPDATE SET
            title=excluded.title, company=excluded.company, location=excluded.location,
            job_data=excluded.job_data, last_seen_at=excluded.last_seen_at
    """, {
        "id": ident, "uid": uid, "source": job["source"], "external": job["external_id"],
        "title": job["title"], "company": job["company"], "location": job["location"],
        "data": encoded, "stamp": datetime.now(timezone.utc).isoformat(),
    })
    row = fetch_one(conn, """
        SELECT id FROM job_agent_discovered_jobs
        WHERE user_id=:uid AND source=:source AND external_id=:external
    """, {"uid": uid, "source": job["source"], "external": job["external_id"]})
    return row["id"]


def get_profile(conn, uid):
    row = fetch_one(conn, """
        SELECT id,filename,encrypted_data,created_at
        FROM job_agent_resumes WHERE user_id=:uid ORDER BY created_at DESC LIMIT 1
    """, {"uid": uid})
    if not row:
        return None
    private = decrypt_private_data(row["encrypted_data"])
    return {"id": row["id"], "filename": row["filename"], "created_at": row["created_at"],
            "profile": private["profile"], "linkedin_url": private.get("linkedin_url", "")}


def get_preferences(conn, uid):
    row = fetch_one(conn, "SELECT preferences_json FROM job_agent_preferences WHERE user_id=:uid", {"uid": uid})
    return json.loads(row["preferences_json"]) if row else {}


def write_log(conn, uid, action, status, details=None):
    execute(conn, """
        INSERT INTO job_agent_execution_logs(id,user_id,action,status,details_json,created_at)
        VALUES(:id,:uid,:action,:status,:details,:stamp)
    """, {
        "id": __import__("uuid").uuid4().hex, "uid": uid, "action": action,
        "status": status, "details": json.dumps(details or {}, allow_nan=False),
        "stamp": datetime.now(timezone.utc).isoformat(),
    })


class ResumeAnalysisAgent:
    analyze = staticmethod(analyze_resume)
    extract = staticmethod(extract_document_text)


class ProfileAnalysisAgent:
    """Uses only resume facts and information the user explicitly supplied."""
    analyze = staticmethod(analyze_resume)


class CareerIntelligenceAgent:
    @staticmethod
    def role_suggestions(profile):
        skills = {str(item).casefold() for item in profile.get("skills", [])}
        domains = {str(item).casefold() for item in profile.get("professional_domains", [])}
        roles = []
        if "agentic ai" in domains:
            roles.extend(["Agentic AI Engineer", "AI Agent Developer"])
        if "ai/ml" in domains or skills.intersection({"machine learning", "pytorch", "tensorflow"}):
            roles.extend(["Machine Learning Engineer", "Data Scientist"])
        if "software development" in domains:
            roles.extend(["Software Developer", "Backend Engineer"])
        if "finance" in domains:
            roles.extend(["Financial Analyst", "Accountant"])
        if "hr" in domains:
            roles.extend(["HR Specialist", "Recruiter"])
        if "marketing" in domains:
            roles.extend(["Marketing Specialist", "Digital Marketing Manager"])
        return list(dict.fromkeys(roles or ["Professional"]))


class JobDiscoveryAgent:
    search = staticmethod(search_provider)


class JobMatchingAgent:
    match = staticmethod(match_job)


class JobVerificationAgent:
    @staticmethod
    def verify(job):
        return bool(job.get("availability_verified_at") and job.get("url") and job.get("source"))


class ApplicationPreparationAgent:
    @staticmethod
    def prepare(profile, account_email, job):
        values = dict(profile or {})
        values["email"] = values.get("email") or account_email
        values["job_title"] = job.get("title", "")
        values["company"] = job.get("company", "")
        values["job_url"] = job.get("url", "")
        required = ["name", "email"]
        missing = [field for field in required if not str(values.get(field, "")).strip()]
        return {"fields": values, "missing_mandatory": missing, "submission_mode": "assisted"}


class CoverLetterGenerationAgent:
    @staticmethod
    def generate(fields):
        name = str(fields.get("name", "")).strip()
        title = str(fields.get("job_title", "")).strip()
        company = str(fields.get("company", "")).strip()
        skills = [str(item) for item in fields.get("skills", []) if isinstance(item, str)][:8]
        greeting = "Dear Hiring Team,"
        intro = f"I am writing to apply for the {title or 'open position'}"
        if company:
            intro += f" at {company}"
        intro += "."
        body = "The skills I have listed in my resume include " + ", ".join(skills) + "." if skills else (
            "Please review my attached resume for details about my experience and qualifications."
        )
        return "\n\n".join([greeting, intro, body, "Thank you for your consideration.", "Sincerely,\n" + (name or "[Your name]")])


class ApplicationSubmissionAgent:
    @staticmethod
    def submit(*_args, **_kwargs):
        return {"submitted": False, "mode": "assisted",
                "message": "No authorized application submission integration is configured. Continue on the employer's application page."}


class ApplicationTrackingAgent:
    STATUSES = (
        "saved", "draft", "ready_to_apply", "awaiting_confirmation", "submitted",
        "submission_failed", "under_review", "interview_scheduled", "rejected",
        "selected", "withdrawn",
    )

    @staticmethod
    def normalize_status(value):
        if not isinstance(value, str) or value not in ApplicationTrackingAgent.STATUSES:
            raise ValueError("Unsupported application status.")
        return value


class InterviewPreparationAgent:
    @staticmethod
    def prepare(job, profile):
        return {
            "job_title": job.get("title", ""),
            "company": job.get("company", ""),
            "practice_topics": list(job.get("skills") or []),
            "resume_skills": list((profile or {}).get("skills", [])),
            "note": "Practice suggestions use published job skills and user-provided resume information.",
        }
