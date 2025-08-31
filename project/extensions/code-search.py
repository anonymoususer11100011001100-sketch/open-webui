"""
---
id: code-search
name: Code Search
description: Search your indexed project files by keyword and return formatted results.
is_chat: true
---

"""

import requests
import json

API_URL = "http://code-search:7001/search"

def main(input: str) -> str:
    try:
        res = requests.post(API_URL, json={"query": input})
        res.raise_for_status()
        data = res.json()

        if not data.get("results"):
            return "No results found."

        output = []
        for r in data["results"]:
            output.append(f"**{r['filename']}** (line {r['line']}):\n```{r['lang']}\n{r['content']}\n```")

        return "\n\n".join(output)

    except Exception as e:
        return f"Error querying code-search: {str(e)}"
