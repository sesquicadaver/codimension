# -*- coding: utf-8 -*-
"""L3: k8s profile jobs get a unique outfile in the job workspace."""

from __future__ import annotations

import json
import os

import parsers  # noqa: F401
from core.execution import build_request
from utils.k8s_execution import FakeK8sJobTransport, KubernetesExecutionTarget


def test_default_profile_outfile_is_unique_and_in_workspace() -> None:
    """Two profile plans must not share the old fixed /tmp name."""
    target = KubernetesExecutionTarget(FakeK8sJobTransport())
    first = target.prepare_profile(build_request("/app/x.py", cwd="/app"))
    second = target.prepare_profile(build_request("/app/x.py", cwd="/app"))
    assert "/tmp/codimension-profile.out" not in first.argv
    assert "/tmp/codimension-profile.out" not in second.argv
    out_first = first.argv[4]
    out_second = second.argv[4]
    assert out_first != out_second
    assert out_first.startswith("/app/codimension-profile-")
    assert out_first.endswith(".out")
    stub = json.loads(first.metadata["job_stub"])
    command = stub["spec"]["template"]["spec"]["containers"][0]["command"]
    assert out_first in command


def test_explicit_profile_outfile_is_kept() -> None:
    """An explicit profile_outfile stays unchanged in argv and the job stub."""
    target = KubernetesExecutionTarget(FakeK8sJobTransport())
    plan = target.prepare_profile(build_request("/app/x.py", profile_outfile="/tmp/out.prof"))
    assert "/tmp/out.prof" in plan.argv
    stub = json.loads(plan.metadata["job_stub"])
    command = stub["spec"]["template"]["spec"]["containers"][0]["command"]
    assert "/tmp/out.prof" in command
    assert os.path.basename("/tmp/out.prof") == "out.prof"
