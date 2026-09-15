import pytest

from edith.evaluation.coding import FIXTURES, _run_hidden_checks, load_coding_fixtures


@pytest.mark.asyncio
async def test_independent_checks_reject_starter_and_validate_boundary_cases():
    fixture = load_coding_fixtures()[0]
    checks = (FIXTURES.parent / "checks" / f"{fixture.id}.py").read_text()
    failed = await _run_hidden_checks(fixture, fixture.starter, checks, 5)
    assert failed["passed"] is False
    assert failed["tests_run"] == 6
    source = (
        "def window_sums(values, window_size):\n"
        "    if window_size <= 0: raise ValueError()\n"
        "    return [sum(values[i:i+window_size]) for i in "
        "range(len(values)-window_size+1)]\n"
    )
    passed = await _run_hidden_checks(fixture, source, checks, 5)
    assert passed["passed"] is True
    assert passed["tests_run"] == 6


@pytest.mark.asyncio
async def test_hidden_check_timeout_is_failure():
    fixture = load_coding_fixtures()[0]
    result = await _run_hidden_checks(fixture, "while True: pass\n", "import windowing\n", 0.3)
    assert result["timed_out"] is True
    assert result["passed"] is False
