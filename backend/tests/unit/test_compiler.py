from unittest.mock import Mock

import pytest

from app.compiler.contracts import RequestText
from app.compiler.providers import BedrockProvider, MockProvider
from app.compiler.service import compile_request, decompose
from app.schemas.problems import ComputePolicy


def request(text: str) -> RequestText:
    return RequestText(
        text=text, policy=ComputePolicy(time_limit_seconds=30, budget=1.5, currency="USD")
    )


@pytest.mark.parametrize(
    "text",
    [
        "improve this",
        "schedule jobs",
        "reduce costs",
        "minimize x; x integer from 9 to 2",
        "minimize x; x integer from 0 to 5; y >= 1",
        "maximize x; x integer from 0 to 4; x != 3",
        "minimize x; maximize x; x integer from 1 to 3",
        "find a feasible solution",
    ],
)
def test_no_assumptions(text: str) -> None:
    result = compile_request(MockProvider(), request(text))
    assert result.questions and result.problem is None


def test_feasible() -> None:
    result = compile_request(
        MockProvider(),
        request("Find a feasible solution. x continuous between 0 and 3.5. x <= 1.5"),
    )
    assert result.problem and result.problem.constraints[0].rhs == 1.5


def test_repair() -> None:
    source = request("Maximize x + 2*y; x binary from 0 to 1; y integer from 0 to 4")
    sdk = Mock()

    def response(text: str) -> object:
        data = MockProvider().extract(decompose(text), repair=False)
        tool = {"name": "classify", "input": data}
        return {"stopReason": "tool_use", "output": {"message": {"content": [{"toolUse": tool}]}}}

    sdk.converse.side_effect = [response(source.text + "; x >= 1"), response(source.text)]
    result = compile_request(BedrockProvider("test", "test", sdk), source)
    assert result.problem and not result.problem.constraints
    assert sdk.converse.call_count == 2


def test_missing_fields_and_no_guessed_data() -> None:
    result = compile_request(MockProvider(), RequestText(text="Optimize cloud placement"))
    assert result.problem is None
    assert {
        "placement.workloads",
        "placement.resources",
        "placement.affinities",
        "variables",
        "objective",
    } <= set(result.missing_fields)
    assert result.confirmation_required and not result.assumptions


def test_precision_and_constraint_errors() -> None:
    for goal in ["Minimize 999999999999999.999999999999 x", "Minimize x; x != 3"]:
        result = compile_request(MockProvider(), request(goal + "; x integer from 0 to 9"))
        assert result.problem is None and result.missing_fields


def test_explicit_policy_has_no_defaults() -> None:
    body = request("maximize x; x binary from 0 to 1")
    result = compile_request(MockProvider(), RequestText.model_validate(body.model_dump()))
    assert result.problem and result.assumptions == [] and result.confirmation_required
