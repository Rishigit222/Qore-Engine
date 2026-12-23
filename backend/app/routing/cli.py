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
from app.routing.learning import retrain, retrain_shared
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
    for flag in ("--grant-learning", "--revoke-learning", "--retrain-with"):
        action.add_argument(flag, type=UUID, nargs=2, metavar=("TENANT_UUID", "USER_UUID"))
    args = parser.parse_args()
    login = Login.model_validate(
        {"tenant_id": args.tenant, "username": args.username, "password": getpass()}
    )
    deps: Dependencies = create_app().state.dependencies
    try:
        user, cookie = deps.auth.login(login)
        try:
            if user.role == "viewer" and not args.revoke_learning:
                parser.error("Operator required")
            repo = Executions(deps.database, user.tenant_id, user.user_id)
            if deps.tenant_pin is not None and (args.grant_learning or args.retrain_with):
                parser.error("Shared learning is unavailable on a pinned deployment")
            if args.grant_learning or args.revoke_learning:
                tenant, account = args.grant_learning or args.revoke_learning
                Evidence(repo).consent(tenant, account, allow=bool(args.grant_learning))
                print(
                    "Learning consent recorded"
                    if args.grant_learning
                    else "Learning consent revoked"
                )
            elif args.benchmark:
                results = benchmark(repo, deps.solvers, args.benchmark)
                print(json.dumps([row.model_dump(mode="json") for row in results]))
            else:
                artifact = (
                    retrain_shared(Evidence(repo), *args.retrain_with)
                    if args.retrain_with
                    else retrain(Evidence(repo))
                )
                print(
                    artifact.model_dump_json(
                        exclude={"trees", "batches", "grant", "minimum", "maximum"}
                    )
                    if artifact
                    else "Insufficient paired evidence"
                )
        finally:
            deps.auth.logout(user, cookie)
    except PermissionError:
        parser.error("Active cross-tenant learning consent required")
    except (Denied, MissingProblem, ConfirmationRequired):
        parser.error("Authentication or confirmation missing for this account")
    finally:
        deps.database.dispose()
