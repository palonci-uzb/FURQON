"""Loyiha ta'riflari: har biri bitta umumiy ko'prik protokolida gaplashadi (/api/furqon/...)."""
from __future__ import annotations

from dataclasses import dataclass, field

PREFIX = "/api/furqon"


@dataclass(frozen=True)
class Project:
    name: str            # ichki nom, env prefiksi: AIOS_URL, DISCIPLINE_URL ...
    label: str
    what: str            # /connectors da ko'rinadigan qisqa tavsif
    actions: dict = field(default_factory=dict)  # action -> (METHOD, path_shablon)
    batch: tuple = ()    # bitta so'rovga jamlash mumkin bo'lgan amallar


PROJECTS: dict[str, Project] = {
    "aios": Project(
        "aios", "AIOS", "IELTS/lug'at ilovasi",
        {"vocab.add": ("POST", f"{PREFIX}/vocab/add")}, batch=("vocab.add",)),
    "discipline": Project(
        "discipline", "Discipline", "kunlik vazifa/odat ilovasi",
        {"task.add": ("POST", f"{PREFIX}/tasks"),
         "task.complete": ("POST", f"{PREFIX}/tasks/{{id}}/complete"),
         "task.update": ("PATCH", f"{PREFIX}/tasks/{{id}}"),
         "task.delete": ("DELETE", f"{PREFIX}/tasks/{{id}}")}),
    "exercise": Project(
        "exercise", "Exercise", "mashq ilovasi",
        {"workout.add": ("POST", f"{PREFIX}/workouts")}),
}
