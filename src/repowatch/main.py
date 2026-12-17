from datetime import datetime

import requests

url = "https://api.github.com/search/repositories"

params = {"q": "stars:>1000", "sort": "stars", "order": "desc", "per_page": 10}


def format_date(iso_date):
    return datetime.fromisoformat(iso_date).strftime("%b %d, %Y")


def get_last_commit_date(full_name):
    response = requests.get(
        f"https://api.github.com/repos/{full_name}/commits",
        params={"per_page": 1},
        timeout=10,
    )
    if not response.ok:
        return f"unavailable (HTTP {response.status_code})"

    commits = response.json()
    if not commits:
        return "no commits"

    return format_date(commits[0]["commit"]["committer"]["date"])


response = requests.get(url, params=params)
data = response.json()

for repo in data["items"]:
    created = format_date(repo["created_at"])
    last_commit = get_last_commit_date(repo["full_name"])
    print(f"{repo['full_name']} | Created: {created} | Last commit: {last_commit}")
