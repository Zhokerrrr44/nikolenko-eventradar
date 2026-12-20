"""Генерує data/extra.csv: 5000 вакансій, роздільник «;», поле location замість city."""

import csv
import pathlib
import random

random.seed(11)
roles = ["Backend Developer", "Frontend Developer", "ML Engineer", "Support Engineer"]
cities = ["Київ", "Львів", "Одеса", "Харків", "Дніпро"]
path = pathlib.Path("data/extra.csv")

prev: dict[str, str] | None = None
with path.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=["title", "company", "salary", "location"], delimiter=";")
    writer.writeheader()
    for i in range(5000):
        if i % 10 == 3 and prev is not None:
            row = dict(prev)  # дублікат
        else:
            row = {
                "title": f"{random.choice(roles)} csv-{i}",
                "company": f"Studio {i % 700}",
                "salary": str(random.randint(600, 6000)) if i % 7 else "за домовленістю",
                "location": random.choice(cities),
            }
        if i % 500 == 0:
            row = dict(row, title="")  # некоректний запис
        writer.writerow(row)
        prev = row
