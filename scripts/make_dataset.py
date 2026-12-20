"""Генерує data/large.jsonl: 200 000 вакансій із дублікатами й битими записами."""

import json
import pathlib
import random

random.seed(7)
roles = ["Python Developer", "Data Analyst", "QA Engineer", "DevOps Engineer"]
cities = ["Київ", "Львів", "Одеса", "Харків", "Дніпро"]
path = pathlib.Path("data/large.jsonl")

prev = None
with path.open("w", encoding="utf-8") as f:
    for i in range(200_000):
        if i % 10 == 3 and prev is not None:
            row = dict(prev)  # дублікат оголошення
        else:
            row = {
                "title": f"{random.choice(roles)} {i}",
                "company": f"Company {i % 4000}",
                "salary": str(random.randint(500, 5000)) if i % 7 else "за домовленістю",
                "city": random.choice(cities),
            }
        if i % 1000 == 0:
            row = dict(row, title="")  # некоректний запис
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        prev = row
