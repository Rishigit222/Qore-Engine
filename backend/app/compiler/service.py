"""Only source-verified clauses may contribute mathematical facts."""

import re
from typing import Any

from pydantic import ValidationError

from app.compiler.contracts import (
    BadOutput,
    Clarification,
    InvalidRequest,
    Plan,
    Provider,
    RequestText,
    Result,
)
from app.schemas.problems import Number, ProblemCreate

NAME = r"[A-Za-z_][A-Za-z0-9_]{0,63}"
NUM = r"-?[0-9]{1,15}(?:[.][0-9]{1,12})?"
DOMAIN = (
    rf"(?i:(?:let )?)({NAME}) (?i:(?:is |be )?(?:an? )?"
    rf"(integer|continuous|binary) (?:from|between)) ({NUM}) (?i:to|and) ({NUM})"
)
BOUND = (
    rf"(.+?) *(<=|>=|==|(?i:(?<![A-Za-z0-9_])"
    rf"(?:must be |is )?(?:at least|at most|exactly))) *({NUM})"
)
GOAL = r"(?i:(minimize|maximize)) (.+)"
OPS = {"at least": ">=", "at most": "<=", "exactly": "=="}


def number(value: str) -> Number:
    return float(value) if "." in value else int(value)


def terms(expression: str) -> dict[str, Number]:
    values: dict[str, Number] = {}
    for term in expression.split("+"):
        match = re.fullmatch(rf"(?:({NUM})(?: *\* *| +))?({NAME})", term.strip())
        if not match or match[2] in values:
            raise ValueError
        values[match[2]] = number(match[1]) if match[1] else 1
    return values


def decompose(text: str) -> list[str]:
    return [v.strip() for v in re.split(r"[;\n]|[.](?=\s|$)", text) if v.strip()] or [text]


def classify(provider: Provider, parts: list[str]) -> Plan:
    for repair in (False, True):
        raw = provider.extract(parts, repair=repair)
        try:
            plan = Plan.model_validate(raw)
        except ValidationError:
            continue
        if [c.quote for c in plan.clauses] == parts:
            return plan
    raise BadOutput()


def compile_request(provider: Provider, request: RequestText) -> Result:
    source = (
        "; ".join([request.text, *request.answers])
        if isinstance(request, Clarification)
        else request.text
    )
    if len(source) > 1024:
        raise InvalidRequest()
    parts = decompose(source)
    if len(parts) > 32:
        raise InvalidRequest()
    plan = classify(provider, parts)
    questions: list[str] = []
    variables = []
    constraints = []
    objective = None
    feasible = False
    if plan.intent == "ambiguous":
        questions.append("What single computational goal should this request address?")
    elif plan.intent not in ("optimization", "constraint_satisfaction"):
        questions.append(
            f"Can you provide the {plan.intent} details as structured QX-IR for validation?"
        )
    else:
        for i, clause in enumerate(plan.clauses, 1):
            text = " ".join(clause.quote.split())
            try:
                if clause.role == "domain" and (m := re.fullmatch(DOMAIN, text)):
                    variables.append(
                        {
                            "name": m[1],
                            "type": m[2].lower(),
                            "lower": number(m[3]),
                            "upper": number(m[4]),
                        }
                    )
                elif (
                    clause.role == "objective"
                    and (m := re.fullmatch(GOAL, text))
                    and objective is None
                ):
                    objective = {"direction": m[1].lower(), "coefficients": terms(m[2])}
                elif clause.role == "constraint" and (m := re.fullmatch(BOUND, text)):
                    op = m[2].lower().removeprefix("must be ").removeprefix("is ")
                    constraints.append(
                        {
                            "name": f"c{i}",
                            "coefficients": terms(m[1]),
                            "operator": OPS.get(op, op),
                            "rhs": number(m[3]),
                        }
                    )
                elif clause.role == "intent" and text.lower() in {
                    "find a feasible solution",
                    "satisfy all constraints",
                }:
                    feasible = True
                else:
                    raise ValueError
            except ValueError:
                questions.append(
                    f"Can you restate clause {i} as an explicit linear goal, domain or constraint?"
                )
        if not variables:
            questions.append("What are the variable names, types and both bounds?")
        if plan.intent == "optimization" and (objective is None or feasible):
            questions.append("What single expression should be minimized or maximized?")
        if plan.intent == "constraint_satisfaction" and (
            not feasible or not constraints or objective
        ):
            questions.append("Can you confirm a feasibility goal and specify its constraints?")
    if request.policy is None:
        questions.append("What time limit in seconds, budget and currency should the policy use?")
    problem = None
    if not questions:
        candidate: dict[str, Any] = {
            "schema_version": "1.0.0",
            "metadata": {"title": parts[0], "description": source},
            "problem": {"kind": plan.intent},
            "variables": variables,
            "constraints": constraints,
            "objective": objective,
            "policy": request.policy,
        }
        try:
            problem = ProblemCreate.model_validate(candidate)
        except ValidationError:
            questions.append(
                "Can you check bounds, duplicate names, zero terms or undeclared variables?"
            )
    return Result(
        provider=provider.name,
        status="compiled" if problem else "needs_clarification",
        plan=plan,
        questions=questions,
        problem=problem,
    )
