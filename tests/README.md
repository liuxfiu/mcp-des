# MCP-DES Test Suite

This directory contains the comprehensive test suite for MCP-DES. All tests use pytest and can be run individually or in groups.

## Running Tests

### All Tests
```bash
pytest tests/ -v
```

### By Category
```bash
# Core primitives (19 tests)
pytest tests/test_primitives.py -v

# Composite templates (18 tests)
pytest tests/test_composites.py -v

# Data flow between templates (14 tests)
pytest tests/test_data_flow.py -v

# Dynamic template generation (13 tests)
pytest tests/test_dynamic.py -v

# Template composition (10 tests)
pytest tests/test_composition.py -v

# Integration tests (5 tests)
pytest tests/test_integration.py -v
```

### With Coverage
```bash
pytest tests/ --cov=mcp_des --cov-report=html --cov-report=term
```

### Specific Test
```bash
pytest tests/test_data_flow.py::TestHospitalScenario::test_hospital_three_department_flow -v
```

## Test Structure

### test_primitives.py
Tests for core DES primitives:
- `EntityGenerator`: Inter-arrival distributions, entity creation
- `ResourcePool`: FIFO/LIFO/priority queues, multi-server
- `Store`: Put/get operations, capacity constraints
- `EventScheduler`: Event coordination

### test_composites.py
Tests for composite templates validated against theoretical models:
- `MMcQueue`: M/M/c queueing formulas
- `InventorySystem`: (s,S) policy validation
- `AssemblyStation`: Multi-input assembly
- `ForkJoin`: Parallel processing synchronization

### test_data_flow.py
Tests for entity passing between composed templates:
- Single bridge between templates
- Hospital scenario (ED → OR → Pharmacy)
- Entity state preservation
- Time scales with entity flow
- Shared resources + data flow

### test_dynamic.py
Tests for LLM-based dynamic template generation:
- Intent recognition accuracy
- Parameter extraction
- 4-level validation pipeline

### test_composition.py
Tests for multi-template composition:
- Connection validation
- Deadlock detection
- Resource contention
- Time scale consistency

### test_integration.py
End-to-end integration tests:
- Full NL-to-simulation pipeline
- MCP tool discovery and invocation
- Result explanation

## Writing New Tests

Test template:

```python
def test_feature_description():
    """Test that feature works as expected"""
    # Setup
    sim = simulus.simulator()
    
    # Execute
    result = function_under_test()
    
    # Verify
    assert result.property == expected_value
```

## Continuous Integration

Tests run automatically on:
- Every push to main branch
- Every pull request
- Python versions: 3.9, 3.10, 3.11, 3.12
- Operating systems: Ubuntu, macOS, Windows

## Troubleshooting

### Tests timeout or hang
Some integration tests run simulations that may take time. Use timeout:
```bash
pytest tests/test_integration.py --timeout=60
```

### Import errors
Ensure you're in the project root and virtual environment is activated:
```bash
source venv/bin/activate
pip install -e .
```

### LLM tests fail
LLM-based tests require API keys. Set environment variables:
```bash
export ANTHROPIC_API_KEY=your_key
export OPENAI_API_KEY=your_key
```
Or tests will skip LLM-dependent cases.
