import os, json, time, requests
from typing import Dict, Any, List
from groq import Groq

# -------- GitHub context --------
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]
EVENT_PATH = os.environ.get("GITHUB_EVENT_PATH", "")
with open(EVENT_PATH, "r", encoding="utf-8") as f:
    event = json.load(f)

REPO_FULL = event["repository"]["full_name"]
PR_NUMBER = event["number"]
API_BASE = "https://api.github.com"

# -------- Config --------
LLM_MODEL = os.getenv("LLM_MODEL", "mixtral-8x7b-32768")
REVIEW_MAX_TOKENS = int(os.getenv("REVIEW_MAX_TOKENS", "3000"))
REVIEW_SEVERITY = os.getenv("REVIEW_SEVERITY", "medium")
REVIEW_INCLUDE_TEST_HINTS = os.getenv("REVIEW_INCLUDE_TEST_HINTS", "true").lower() == "true"
FILE_SIZE_LIMIT_KB = int(os.getenv("FILE_SIZE_LIMIT_KB", "256"))

client = Groq(api_key=os.environ["GROQ_API_KEY"])

S = requests.Session()
S.headers.update({"Authorization": f"token {GITHUB_TOKEN}",
                  "Accept": "application/vnd.github+json"})

def gh(url: str, method="GET", **kwargs):
    r = S.request(method, url, **kwargs)
    if r.status_code >= 400:
        raise RuntimeError(f"GitHub API error {r.status_code}: {r.text}")
    return r

def list_changed_files() -> List[Dict[str, Any]]:
    url = f"{API_BASE}/repos/{REPO_FULL}/pulls/{PR_NUMBER}/files?per_page=100"
    files = []
    while url:
        r = gh(url)
        files.extend(r.json())
        url = r.links.get("next", {}).get("url")
    return files

def get_pr_meta():
    r = gh(f"{API_BASE}/repos/{REPO_FULL}/pulls/{PR_NUMBER}")
    pr = r.json()
    return {
        "title": pr["title"],
        "body": pr.get("body") or "",
        "base": pr["base"]["ref"],
        "head": pr["head"]["ref"],
        "author": pr["user"]["login"],
        "additions": pr["additions"],
        "deletions": pr["deletions"],
        "changed_files": pr["changed_files"]
    }

def build_prompt(pr_meta, file_chunks):
    policy = f"""
You are a senior software engineer doing **strict code review**.
Severity mode: {REVIEW_SEVERITY}.
Respond in GitHub Markdown with concrete fixes.

For each file:
- Point out bugs, risks, security issues
- Give small code suggestions using ```suggestion fences```
- Highlight test gaps and propose test cases

If everything looks good, say so briefly.
"""
    if REVIEW_INCLUDE_TEST_HINTS:
        policy += "\nAlso propose useful unit/integration tests.\n"

    parts = [policy, f"\nPR Title: {pr_meta['title']}", f"Body:\n{pr_meta['body']}\n"]
    for f in file_chunks:
        parts.append(f"\n=== FILE: {f['filename']} ===\n{f['content']}")
    return "\n".join(parts)

def call_groq(prompt: str) -> str:
    resp = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": "You are a precise code reviewer."},
            {"role": "user", "content": prompt}
        ],
        max_tokens=REVIEW_MAX_TOKENS,
        temperature=0.2,
    )
    return resp.choices[0].message.content

def post_issue_comment(body_md: str):
    url = f"{API_BASE}/repos/{REPO_FULL}/issues/{PR_NUMBER}/comments"
    gh(url, method="POST", json={"body": body_md})

def should_include(file: Dict[str, Any]) -> bool:
    if file.get("status") == "removed":
        return False
    if file.get("changes", 0) == 0:
        return False
    if len((file.get("patch") or "").encode("utf-8"))/1024 > FILE_SIZE_LIMIT_KB:
        return False
    return True

def main():
    pr_meta = get_pr_meta()
    files = [f for f in list_changed_files() if should_include(f)]
    if not files:
        post_issue_comment("🤖 AI Review (Groq): No text changes to review.")
        return

    file_chunks = [{"filename": f["filename"], "content": f.get("patch") or ""} for f in files]
    prompt = build_prompt(pr_meta, file_chunks)

    try:
        review = call_groq(prompt)
    except Exception as e:
        review = f"LLM call failed: {e}"

    body = (
        f"## 🤖 AI Code Review (Groq)\n"
        f"- **Title:** {pr_meta['title']}\n"
        f"- **Author:** @{pr_meta['author']}\n"
        f"- **Files:** {pr_meta['changed_files']} "
        f"| +{pr_meta['additions']} / -{pr_meta['deletions']}\n\n"
        f"---\n{review}"
    )
    post_issue_comment(body[:60000])  # GitHub comment limit safeguard

if __name__ == "__main__":
    main()
