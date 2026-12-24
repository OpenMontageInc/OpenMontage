"""Тесты scripts/originality_check.py (GOAL_EVIDENCE трек C).

Фикстуры: два похожих сценария → высокая схожесть (флаг),
два разных → низкая. Без сети, без ключей.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.originality_check import check_originality  # noqa: E402


def _make_project(base: Path, project_id: str, *, thesis: str, question: str, hook: str, sections: list[str]) -> Path:
    project = base / project_id
    (project / "artifacts").mkdir(parents=True)
    proposal = {
        "version": "1.0",
        "editorial_thesis": thesis,
        "central_question": question,
        "concept_options": [
            {"id": "c1", "title": hook, "hook": hook}
        ],
        "selected_concept": {"concept_id": "c1", "rationale": "test"},
        "metadata": {"niche": "corporate-falls"},
    }
    (project / "artifacts" / "proposal_packet.json").write_text(
        json.dumps(proposal, ensure_ascii=False), encoding="utf-8"
    )
    script = {"sections": [{"id": s, "text": f"{s} текст"} for s in sections]}
    (project / "artifacts" / "script.json").write_text(
        json.dumps(script, ensure_ascii=False), encoding="utf-8"
    )
    return project


class TestSimilarProjects:
    def test_two_similar_projects_are_flagged(self, tmp_path):
        _make_project(
            tmp_path, "old-01",
            thesis="Как Sears потерял рынок из-за долгов и закрытия магазинов",
            question="Почему Sears обанкротился?",
            hook="Sears потерял рынок: история падения ритейлера",
            sections=["intro", "history", "collapse", "outro"],
        )
        _make_project(
            tmp_path, "new-01",
            thesis="Как Sears потерял рынок из-за долгов и закрытых магазинов",
            question="Почему Sears обанкротился?",
            hook="История падения Sears: как ритейлер потерял рынок",
            sections=["intro", "history", "collapse", "outro"],
        )
        report = check_originality("new-01", projects_dir=tmp_path, threshold=0.6)
        assert report["flagged"] is True
        assert report["max_similarity"] >= 0.6
        assert "подтверждение человека" in report["gate"]


class TestDifferentProjects:
    def test_two_different_projects_are_not_flagged(self, tmp_path):
        _make_project(
            tmp_path, "old-01",
            thesis="Как Sears потерял рынок из-за долгов и закрытия магазинов",
            question="Почему Sears обанкротился?",
            hook="Sears потерял рынок: история падения ритейлера",
            sections=["intro", "history", "collapse", "outro"],
        )
        _make_project(
            tmp_path, "new-02",
            thesis="Крах WeWork: оценка стартапа в 47 миллиардов и спасение SoftBank",
            question="Что случилось с WeWork после отмены IPO?",
            hook="WeWork стоил 47 миллиардов. Через год оценка упала до 8.",
            sections=["hook", "founding", "ipo-crisis", "bailout", "lessons"],
        )
        report = check_originality("new-02", projects_dir=tmp_path, threshold=0.6)
        assert report["flagged"] is False
        assert report["max_similarity"] < 0.6


class TestEdgeCases:
    def test_unknown_project_raises(self, tmp_path):
        try:
            check_originality("nope", projects_dir=tmp_path)
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("ожидалась ошибка для несуществующего проекта")

    def test_other_niche_projects_skipped(self, tmp_path):
        _make_project(
            tmp_path, "old-01",
            thesis="Как Sears потерял рынок из-за долгов и закрытия магазинов",
            question="Почему Sears обанкротился?",
            hook="Sears потерял рынок: история падения ритейлера",
            sections=["intro", "history", "collapse", "outro"],
        )
        # тот же текст, но другая ниша -> не сравнивается
        old = tmp_path / "old-01" / "artifacts" / "proposal_packet.json"
        data = json.loads(old.read_text(encoding="utf-8"))
        data["metadata"]["niche"] = "tech-history"
        old.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        _make_project(
            tmp_path, "new-01",
            thesis="Как Sears потерял рынок из-за долгов и закрытия магазинов",
            question="Почему Sears обанкротился?",
            hook="Sears потерял рынок: история падения ритейлера",
            sections=["intro", "history", "collapse", "outro"],
        )
        report = check_originality("new-01", projects_dir=tmp_path, threshold=0.6)
        assert report["matches"] == []
        assert report["flagged"] is False
