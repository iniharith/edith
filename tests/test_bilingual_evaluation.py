from pathlib import Path

import pytest

from edith.evaluation.bilingual import evaluate_bilingual_suite, load_fixtures
from edith.evaluation.dataset import load_bilingual_examples

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_reference_bilingual_suite_is_a_hard_gate() -> None:
    path = ROOT / "evaluations" / "bilingual" / "v1" / "fixtures.jsonl"
    report = await evaluate_bilingual_suite(path)
    assert report.passed
    assert report.fixtures_passed == report.fixtures_total == 10
    assert all(result.passed for result in report.results)


def test_bilingual_dataset_is_reviewed_split_and_held_out(tmp_path: Path) -> None:
    del tmp_path
    examples = load_bilingual_examples(
        ROOT / "training" / "datasets" / "bilingual" / "v1" / "examples.jsonl"
    )
    fixtures = load_fixtures(ROOT / "evaluations" / "bilingual" / "v1" / "fixtures.jsonl")
    assert len(examples) == 9
    assert all(example.human_reviewed for example in examples)
    assert not ({example.id for example in examples} & {fixture.id for fixture in fixtures})
    assert {example.input_language for example in examples} == {"en", "ms", "mixed"}
