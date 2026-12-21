"""Single-task sampling with local parameter training. No provider fallback."""

import json
from decimal import Decimal
from importlib import import_module
from time import sleep
from typing import Any
from uuid import UUID, uuid4

from app.config import BackendSettings
from app.quantum.circuit import gates
from app.quantum.maxcut import remaining
from app.schemas.problems import ComputePolicy
from app.schemas.quantum import Details, Options, Qubo


def quote(config: BackendSettings, policy: ComputePolicy, opts: Options) -> float:
    if not (
        config.quantum_enabled
        and config.braket_enabled
        and policy.allow_quantum
        and policy.allow_qpu
        and policy.currency == "USD"
        and opts.allow_paid
        and opts.max_cost_usd
    ):
        raise PermissionError
    total = Decimal(config.braket_task_microusd + opts.shots * config.braket_shot_microusd)
    usd = total / 1000000
    if total > config.braket_cap_microusd or usd > min(
        Decimal(str(opts.max_cost_usd)), Decimal(str(policy.budget))
    ):
        raise PermissionError
    return float(usd)


def program(q: Qubo, angles: list[float]) -> Any:
    circuit = import_module("braket.circuits").Circuit()
    for i in range(len(q.nodes)):
        circuit.h(i)
    for name, wires, angle in gates(q, angles):
        getattr(circuit, name)(*wires, angle)
    return circuit


def mock_samples(q: Qubo, angles: list[float], opts: Options) -> list[str]:
    device = import_module("braket.devices").LocalSimulator()
    result = device.run(program(q, angles), shots=opts.shots).result()
    return ["".join(map(str, row)) for row in result.measurements]


def client(service: str, region: str, deadline: float) -> Any:
    timeout = min(3.0, remaining(deadline) / 2)
    config = import_module("botocore.config").Config(
        connect_timeout=timeout, read_timeout=timeout, retries={"total_max_attempts": 1}
    )
    return import_module("boto3").client(service, region_name=region, config=config)


class Hardware:
    task_arn: str | None = None

    def sample(
        self,
        config: BackendSettings,
        policy: ComputePolicy,
        details: Details,
        deadline: float,
        job_id: UUID | None = None,
    ) -> list[str]:
        opts = details.options
        quote(config, policy, opts)
        arn = config.braket_device_arn
        region = arn.split(":")[3]
        circuit = program(details.qubo, details.angles or [])
        action = circuit.to_ir(
            ir_type=import_module("braket.circuits.serialization").IRType.OPENQASM
        ).json()
        api = client("braket", region, deadline)
        device = api.get_device(deviceArn=arn)
        if device["deviceType"] != "QPU" or device["deviceStatus"] != "ONLINE":
            raise RuntimeError
        token = str(job_id or uuid4())
        remaining(deadline)
        self.task_arn = api.create_quantum_task(
            deviceArn=arn,
            action=action,
            shots=opts.shots,
            outputS3Bucket=config.braket_bucket,
            outputS3KeyPrefix=f"qx/{token}",
            clientToken=token,
        )["quantumTaskArn"]
        while True:
            remaining(deadline)
            task = api.get_quantum_task(quantumTaskArn=self.task_arn)
            if task["status"] == "COMPLETED":
                break
            if task["status"] not in {"CREATED", "QUEUED", "RUNNING"}:
                raise RuntimeError
            sleep(min(1, remaining(deadline)))
        blob = client("s3", region, deadline).get_object(
            Bucket=config.braket_bucket, Key=task["outputS3Directory"] + "/results.json"
        )["Body"]
        data = json.loads(blob.read(4000000))
        if (
            data["taskMetadata"]["id"] != self.task_arn
            or data["taskMetadata"]["deviceId"] != arn
            or data["measuredQubits"] != list(range(details.qubits))
        ):
            raise ValueError
        rows = data["measurements"]
        if (
            not isinstance(rows, list)
            or len(rows) != opts.shots
            or any(
                not isinstance(row, list)
                or len(row) != details.qubits
                or any(type(x) is not int or x not in (0, 1) for x in row)
                for row in rows
            )
        ):
            raise ValueError
        return ["".join(map(str, row)) for row in rows]
