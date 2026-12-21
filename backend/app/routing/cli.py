"""Offline account-scoped benchmark and model management."""

import argparse
import json
from getpass import getpass
from uuid import UUID

from app.compiler.confirmation import ConfirmationRequired
from app.core.dependencies import Dependencies
from app.main import create_app
from app.repositories.executions import Executions
from app.repositories.routing import Evidence
from app.routing.benchmarks import benchmark
from app.routing.learning import retrain
from app.schemas.auth import Login
from app.services.auth import Denied
from app.services.problems import MissingProblem


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tenant", type=UUID, required=True)
    parser.add_argument("--username", required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--benchmark", type=UUID, metavar="PROBLEM_ID")
    action.add_argument("--retrain", action="store_true")
    args = parser.parse_args()
    login = Login.model_validate(
        {"tenant_id": args.tenant, "username": args.username, "password": getpass()}
    )
    deps: Dependencies = create_app().state.dependencies
    try:
        user, cookie = deps.auth.login(login)
        try:
            repo = Executions(deps.database, user.tenant_id, user.user_id)
            if args.benchmark:
                results = benchmark(repo, deps.solvers, args.benchmark)
                print(json.dumps([row.model_dump(mode="json") for row in results]))
            else:
                artifact = retrain(Evidence(repo))
                print(
                    artifact.model_dump_json(exclude={"trees", "batches"})
                    if artifact
                    else "Insufficient paired evidence"
                )
        finally:
            deps.auth.logout(user, cookie)
    except (Denied, MissingProblem, ConfirmationRequired):
        parser.error("Authentication or confirmation missing for this account")
    finally:
        deps.database.dispose()
