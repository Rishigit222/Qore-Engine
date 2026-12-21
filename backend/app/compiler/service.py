"""Only source-verified clauses may contribute mathematical facts."""

import re
from decimal import Decimal
from typing import Any

from pydantic import ValidationError

from app.compiler.contracts import (
    BadOutput,
    Clarification,
    InvalidRequest,
    PlacementDraft,
    Plan,
    Provider,
    RequestText,
    Result,
)
from app.schemas.documents import CloudCreate
from app.schemas.problems import ComputePolicy, Number, ProblemCreate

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
    if "." not in value:
        return int(value)
    parsed = float(value)
    if Decimal(str(parsed)) != Decimal(value):
        raise ValueError
    return parsed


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
    missing: dict[str, None] = {}

    def ask(field: str, question: str) -> None:
        if field not in missing:
            missing[field] = None
            questions.append(question)

    variables = []
    constraints = []
    objective = None
    feasible = False
    if plan.intent == "ambiguous":
        ask("problem.kind", "What single computational goal should this request address?")
    elif plan.intent not in ("optimization", "constraint_satisfaction"):
        ask(
            "problem",
            f"Can you provide the {plan.intent} details as structured QX-IR for validation?",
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
                ask(
                    f"clauses.{i - 1}",
                    f"Can you restate clause {i} as an explicit linear goal, domain or constraint?",
                )
        if not variables:
            ask("variables", "What are the variable names, types and both bounds?")
        if plan.intent == "optimization" and (objective is None or feasible):
            ask("objective", "What single expression should be minimized or maximized?")
        if plan.intent == "constraint_satisfaction" and (
            not feasible or not constraints or objective
        ):
            ask("constraints", "Can you confirm a feasibility goal and specify its constraints?")
    policy = request.policy
    for key, label in (
        ("time_limit_seconds", "time limit in seconds"),
        ("budget", "compute budget"),
        ("currency", "three-letter currency code"),
    ):
        if getattr(policy, key, None) is None:
            ask("policy." + key, f"What {label} should the compute policy use?")
    placement = request.placement
    cloud = (
        placement is not None
        or re.search(r"\b(?:cloud|workloads?|placement)\b", source, re.I) is not None
    )
    if cloud:
        for key, label in (
            ("workloads", "workloads with CPU, memory and allowed regions"),
            ("resources", "resources with capacities and regions"),
            ("affinities", "affinity rules (send [] for none)"),
        ):
            if getattr(placement, key, None) is None:
                ask("placement." + key, f"Can you supply {label}?")
    if isinstance(placement, PlacementDraft):
        for collection, items in (
            ("workloads", placement.workloads),
            ("resources", placement.resources),
        ):
            for index, item in enumerate(items or []):
                for name in type(item).model_fields:
                    if getattr(item, name) is None:
                        path = f"placement.{collection}.{index}.{name}"
                        ask(path, f"What is the value of {path}?")
    problem: ProblemCreate | CloudCreate | None = None
    assumptions: list[str] = []
    if not questions and policy is not None:
        candidate: dict[str, Any] = {
            "schema_version": "1.1.0" if cloud else "1.0.0",
            "metadata": {"title": parts[0], "description": source},
            "problem": {"kind": plan.intent},
            "variables": variables,
            "constraints": constraints,
            "objective": objective,
            "policy": policy.model_dump(exclude_unset=True),
        }
        try:
            if placement is not None:
                candidate["placement"] = placement.model_dump()
                problem = CloudCreate.model_validate(candidate)
            else:
                problem = ProblemCreate.model_validate(candidate)
        except ValidationError as exc:
            for error in exc.errors(include_input=False):
                field = ".".join(map(str, error["loc"])) or "problem"
                ask(field, f"Can you correct {field}? {error['msg']}")
        if problem:
            assumptions = [
                f"QX-IR default: policy.{name} = {getattr(problem.policy, name)}"
                for name in ComputePolicy.model_fields
                if name not in policy.model_fields_set
            ]
    return Result(
        provider=provider.name,
        status="compiled" if problem else "needs_clarification",
        plan=plan,
        questions=questions,
        missing_fields=list(missing),
        assumptions=assumptions,
        problem=problem,
    )
