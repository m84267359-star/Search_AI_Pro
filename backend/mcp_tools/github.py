import os
import requests

# MCP_PUBLIC_PROCESS_V2
import sys
from pathlib import Path
if Path(sys.argv[0]).resolve() == Path(__file__).resolve().with_name("server.py"):
    os.environ.pop("GITHUB_TOKEN", None)
    os.environ["MCP_PUBLIC_GITHUB_ONLY"] = "1"


# Verify visibility using an unauthenticated request. Never load .env here.
def public_repo(repository):
    from github_tools.github_client import parse_repository, get_repository, get_repository_tree, get_languages
    owner, repo = parse_repository(repository)
    response = requests.get(f"https://api.github.com/repos/{owner}/{repo}", headers={"Accept":"application/vnd.github+json", "User-Agent":"Search-AI-Pro-MCP"}, timeout=10, allow_redirects=False)
    if response.status_code != 200 or response.json().get("private") is not False:
        raise ValueError("Public repository verification failed")
    # Existing backend must operate without a shared private-access token.
    if os.getenv("MCP_PUBLIC_GITHUB_ONLY") != "1":
        raise ValueError("MCP GitHub tools require an unauthenticated process")
    return f"{owner}/{repo}"

def github_repository_info(repository: str) -> dict:
    """Return metadata for a public GitHub repository."""
    from github_tools.github_client import parse_repository, get_repository, get_repository_tree, get_languages
    return get_repository(public_repo(repository))

def github_list_files(repository: str) -> dict:
    """List up to 100 files in a public repository."""
    from github_tools.github_client import parse_repository, get_repository, get_repository_tree, get_languages
    result = get_repository_tree(public_repo(repository))
    return {"files": result["files"][:100], "total_files": result.get("total_files"), "limited": len(result["files"]) > 100 or bool(result.get("truncated"))}

def github_search_code(repository: str, query: str, mode: str = "code") -> dict:
    """Search a public repository by code, filename, function or class."""
    from github_tools.repository_search import search_repository, get_file_content
    result = search_repository(public_repo(repository), query, mode)
    result["results"] = result["results"][:30]
    return result

def github_read_file(repository: str, path: str) -> dict:
    """Read a bounded excerpt of a public repository text file."""
    from github_tools.repository_search import search_repository, get_file_content
    result = get_file_content(public_repo(repository), path)
    content = result["content"]
    result["content"] = content[:12000]
    result["excerpt_truncated"] = len(content) > 12000
    return result

def github_analyze_repository(repository: str) -> dict:
    """Return a compact structural analysis of a public repository."""
    from github_tools.repository_analyzer import analyze_repository
    result = analyze_repository(public_repo(repository))
    return {k: result[k] for k in ("repository", "total_files", "total_folders", "total_bytes", "truncated", "categories", "duplicate_group_count", "largest_files") if k in result}

def github_languages(repository: str) -> dict:
    """Return programming language statistics for a public repository."""
    from github_tools.github_client import parse_repository, get_repository, get_repository_tree, get_languages
    return get_languages(public_repo(repository))
