"""Shared pytest fixtures for the MCP-DES test suite.

The dynamic template generator is a process-wide singleton whose template
``registry`` persists across calls (see ``mcp_des.dynamic_generator``). Without
an explicit reset, templates created by one test leak into the next, which makes
several composition/validation tests order-dependent (duplicate-name suffixing,
stale registry entries, early-return-on-missing-template hiding deadlock checks).

The autouse fixture below restores the generator's registry to just its built-in
templates before every test, giving each test a clean, deterministic starting
point. This is what makes the suite reproducible regardless of test order.
"""

import pytest

from mcp_des import dynamic_generator


@pytest.fixture(autouse=True)
def reset_template_registry():
    """Reset the global template-generator registry before each test."""
    gen = dynamic_generator._get_generator()
    gen.registry = {}
    gen._load_builtin_templates()
    yield
