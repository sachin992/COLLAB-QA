import json
from pathlib import Path
from typing import Any

import requests


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "eval" / "golden_dataset.json"
OUTPUT = ROOT / "eval" / "scorecard.json"
API_URL = "http://localhost:8000/chat/query"


def score_answer(answer: str, keywords: list[str]) -> float:
    matched = sum(1 for key in keywords if key.lower() in answer.lower())
    return (matched / max(len(keywords), 1)) * 100


def run() -> dict[str, Any]:
    tasks = json.loads(DATASET.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []

    for task in tasks:
        payload = {
            "session_id": f"eval-{task['id']}",
            "user_id": "eval-user",
            "query": task["query"],
        }
        response = requests.post(API_URL, json=payload, timeout=60)
        response.raise_for_status()
        answer = response.json().get("answer", "")

        task_score = score_answer(answer, task.get("keywords", []))
        rows.append(
            {
                "id": task["id"],
                "score": round(task_score, 2),
                "answer_preview": answer[:300],
            }
        )

    overall = sum(row["score"] for row in rows) / max(len(rows), 1)
    result = {
        "overall_score": round(overall, 2),
        "passed": overall >= 70,
        "tasks": rows,
    }
    OUTPUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
