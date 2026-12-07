# WEBSITE_AI_STATUS_V2
import threading

from agents.website_testing_agent import WebsiteTestingAgent


AI_LIMIT = threading.BoundedSemaphore(2)


def clean_text(value, limit=400):

    if not isinstance(value, str):
        return ""

    return "".join(
        char for char in value
        if char.isprintable()
    )[:limit].strip()


def attach_ai_analysis(report, model):

    report["ai_analysis"] = {
        "status": "unavailable",
        "recommendations": [],
        "note": "AI analysis could not be completed."
    }

    if not report.get("findings"):

        report["ai_analysis"] = {
            "status": "skipped",
            "recommendations": [],
            "note": "No findings available for AI analysis."
        }

        return report

    if not model:

        report["ai_analysis"]["note"] = (
            "Gemini model is not configured."
        )

        return report

    if not AI_LIMIT.acquire(blocking=False):

        report["ai_analysis"]["note"] = (
            "AI analysis is currently busy."
        )

        return report

    client = None

    try:

        from google import genai
        from google.genai import types

        client = genai.Client(
            http_options=types.HttpOptions(
                timeout=20000
            )
        )

        agent = WebsiteTestingAgent(
            client=client,
            model=model
        )

        prepared = agent.prepare_findings(report)

        if not prepared:

            report["ai_analysis"] = {
                "status": "skipped",
                "recommendations": [],
                "note": "No supported findings available."
            }

            return report

        allowed = {}

        for item in prepared:

            if not isinstance(item, dict):
                continue

            finding_id = item.get(
                "finding_id", item.get("id")
            )

            if isinstance(finding_id, str):

                allowed[finding_id] = {
                    "type": clean_text(
                        item.get("type"), 100
                    ),
                    "module": clean_text(
                        item.get("module"), 50
                    ),
                    "severity": clean_text(
                        item.get("severity"), 20
                    )
                }

        result = agent.analyze(report)

        if not isinstance(result, dict):
            return report

        if result.get("status") != "completed":

            report["ai_analysis"]["note"] = (
                clean_text(result.get("reason"))
                or "AI analysis could not be completed."
            )

            return report

        recommendations = result.get(
            "recommendations", []
        )

        if not isinstance(recommendations, list):
            return report

        safe_recommendations = []
        seen = set()

        for item in recommendations[:12]:

            if not isinstance(item, dict):
                continue

            finding_id = item.get("finding_id")

            if (
                not isinstance(finding_id, str)
                or finding_id not in allowed
                or finding_id in seen
            ):
                continue

            recommendation = {
                "finding_id": finding_id,
                **allowed[finding_id],
                "explanation": clean_text(
                    item.get("explanation")
                ),
                "possible_impact": clean_text(
                    item.get("possible_impact")
                ),
                "suggested_fix": clean_text(
                    item.get("suggested_fix")
                )
            }

            if not recommendation["suggested_fix"]:
                continue

            safe_recommendations.append(
                recommendation
            )

            seen.add(finding_id)

        if safe_recommendations:

            report["ai_analysis"] = {
                "status": "completed",
                "status": "completed",
                "model": model,
                "findings_analyzed": len(safe_recommendations),
                "total_findings": len(report.get("findings", [])),
                "recommendations": safe_recommendations,
                "note": (
                    "AI-generated suggestions based on "
                    "detected findings. Manual verification "
                    "is recommended."
                )
            }

    except Exception:

        report["ai_analysis"]["note"] = (
            "Gemini analysis unavailable. "
            "Website testing results remain valid."
        )

    finally:

        try:

            if client is not None:
                client.close()

        except Exception:
            pass

        finally:
            AI_LIMIT.release()

    return report
