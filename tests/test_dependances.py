"""Les versions installées par pip sont celles que uv.lock a résolues."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]


def test_requirements_correspond_a_uv_lock() -> None:
    verrou = tomllib.loads((RACINE / "uv.lock").read_text(encoding="utf-8"))
    versions = {paquet["name"]: paquet["version"] for paquet in verrou["package"]}
    texte = (RACINE / "requirements.txt").read_text(encoding="utf-8")
    figees = dict(re.findall(r"^([\w.-]+)==([\w.]+)", texte, flags=re.MULTILINE))
    assert figees
    assert {nom: versions.get(nom) for nom in figees} == figees


def test_les_dependances_directes_sont_toutes_figees() -> None:
    projet = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    directes = {re.match(r"[\w.-]+", ligne)[0] for ligne in projet["dependencies"]}
    texte = (RACINE / "requirements.txt").read_text(encoding="utf-8")
    assert directes <= set(re.findall(r"^([\w.-]+)==", texte, flags=re.MULTILINE))
