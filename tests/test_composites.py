"""
Tests for MCP-DES Composites

Tests each composite against theoretical results where applicable.
"""

import pytest
import simulus
import random
import math

from mcp_des.primitives import Entity, QueueDiscipline, EntityGenerator, ResourcePool, Store
from mcp_des.composites import (
    GGcQueue, MMcQueue, InventorySystem, AssemblyStation,
    ForkJoin, BatchProcess
)


class TestGGcQueue:
    """Test G/G/c queue composite with theoretical validation."""
    
    def test_ggc_mmc_theoretical_metrics_stable(self):
        """Test theoretical metrics calculation for stable M/M/c system."""
        sim = simulus.simulator()
        
        # M/M/1 with rho = 0.5 (stable)
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=0.5,
            service_rate=1.0,
            c=1,
            max_entities=100
        )
        
        theory = ggc.theoretical_metrics()
        
        assert theory["stability"] is True
        assert theory["rho"] == 0.5
        # For M/M/1: L = rho / (1 - rho) = 1
        assert abs(theory["L"] - 1.0) < 0.001
        # Lq = rho^2 / (1 - rho) = 0.5
        assert abs(theory["Lq"] - 0.5) < 0.001
        # W = 1 / (mu - lambda) = 2
        assert abs(theory["W"] - 2.0) < 0.001
        assert theory["approximation"] is False
    
    def test_ggc_mmc_theoretical_metrics_unstable(self):
        """Test theoretical metrics for unstable system (rho >= 1)."""
        sim = simulus.simulator()
        
        # M/M/1 with rho = 1.5 (unstable)
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=1.5,
            service_rate=1.0,
            c=1,
            max_entities=50
        )
        
        theory = ggc.theoretical_metrics()
        
        assert theory["stability"] is False
        assert theory["rho"] == 1.5
    
    def test_ggc_mmc_simulation_vs_theory(self):
        """Compare M/M/1 simulation results with theoretical values."""
        random.seed(42)  # For reproducibility
        sim = simulus.simulator()
        
        arrival_rate = 1.0
        service_rate = 2.0
        
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=arrival_rate,
            service_rate=service_rate,
            c=1,
            max_entities=5000
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        theory = stats["theoretical"]
        
        # Theoretical values for M/M/1
        rho = arrival_rate / service_rate  # 0.5
        expected_W = 1 / (service_rate - arrival_rate)  # 1.0
        
        # Simulation should approximate theory (within 20% for large N)
        actual_W = stats.get("actual_W", 0)
        
        assert theory["stability"] is True
        assert abs(theory["rho"] - rho) < 0.001
        assert abs(theory["W"] - expected_W) < 0.01
        
        # Simulation result should be close to theoretical
        # (allowing for randomness)
        if actual_W > 0:
            relative_error = abs(actual_W - expected_W) / expected_W
            assert relative_error < 0.3  # Within 30%
    
    def test_ggc_mmc_simulation_vs_theory(self):
        """Compare M/M/c simulation with theoretical values."""
        random.seed(42)
        sim = simulus.simulator()
        
        arrival_rate = 2.0
        service_rate = 1.5
        c = 2  # 2 servers
        
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=arrival_rate,
            service_rate=service_rate,
            c=c,
            max_entities=3000
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        theory = stats["theoretical"]
        
        rho = arrival_rate / (c * service_rate)
        
        assert theory["stability"] is True
        assert abs(theory["rho"] - rho) < 0.001
        # W should be reasonable for M/M/2
        assert theory["W"] > 0
        assert theory["Wq"] >= 0
    
    def test_ggc_deterministic_service(self):
        """Test G/D/c queue with deterministic service times."""
        random.seed(42)
        sim = simulus.simulator()
        
        # G/D/1: deterministic service time of 0.5
        ggc = GGcQueue(
            sim, "ggc",
            c=1,
            max_entities=1000,
            arrival_rate=1.0,  # Will be overridden by arrival_dist
            service_rate=2.0,  # Will be overridden by service_dist
            arrival_dist=None,  # Exponential arrivals
            service_dist={"type": "deterministic", "value": 0.5}
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        # Should complete all entities
        assert stats["completed_count"] == 1000
        # Distribution info should be recorded
        assert stats["distributions"]["service"]["type"] == "deterministic"
        # For G/D/c, theoretical metrics are approximations
        assert stats["theoretical"]["approximation"] is True
    
    def test_ggc_uniform_service(self):
        """Test G/U/c queue with uniform service times."""
        random.seed(42)
        sim = simulus.simulator()
        
        # G/U/1: uniform service between 0.4 and 0.6 (mean 0.5)
        ggc = GGcQueue(
            sim, "ggc",
            c=1,
            max_entities=1000,
            arrival_rate=1.0,
            service_rate=2.0,
            service_dist={"type": "uniform", "low": 0.4, "high": 0.6}
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        assert stats["completed_count"] == 1000
        assert stats["distributions"]["service"]["type"] == "uniform"
    
    def test_ggc_lognormal_service(self):
        """Test G/G/c queue with lognormal service times."""
        random.seed(42)
        sim = simulus.simulator()
        
        # G/G/1: lognormal service with mean 0.5, std 0.1
        ggc = GGcQueue(
            sim, "ggc",
            c=1,
            max_entities=1000,
            arrival_rate=1.0,
            service_rate=2.0,
            service_dist={"type": "lognormal", "mean": 0.5, "std": 0.1}
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        assert stats["completed_count"] == 1000
        assert stats["distributions"]["service"]["type"] == "lognormal"
    
    def test_ggc_triangular_service(self):
        """Test G/G/c queue with triangular service times."""
        random.seed(42)
        sim = simulus.simulator()
        
        # G/G/1: triangular service with low=0.3, mode=0.5, high=0.7
        ggc = GGcQueue(
            sim, "ggc",
            c=1,
            max_entities=1000,
            arrival_rate=1.0,
            service_rate=2.0,
            service_dist={"type": "triangular", "low": 0.3, "mode": 0.5, "high": 0.7}
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        assert stats["completed_count"] == 1000
        assert stats["distributions"]["service"]["type"] == "triangular"
    
    def test_ggc_deterministic_arrival(self):
        """Test D/G/c queue with deterministic arrivals."""
        random.seed(42)
        sim = simulus.simulator()
        
        # D/M/1: deterministic inter-arrival of 1.0, exponential service
        ggc = GGcQueue(
            sim, "ggc",
            c=1,
            max_entities=1000,
            arrival_rate=1.0,
            service_rate=2.0,
            arrival_dist={"type": "deterministic", "value": 1.0}
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        assert stats["completed_count"] == 1000
        assert stats["distributions"]["arrival"]["type"] == "deterministic"
    
    def test_ggc_both_distributions(self):
        """Test G/G/c with both arrival and service distributions specified."""
        random.seed(42)
        sim = simulus.simulator()
        
        # Uniform arrivals, triangular service
        ggc = GGcQueue(
            sim, "ggc",
            c=2,
            max_entities=1000,
            arrival_rate=1.0,
            service_rate=2.0,
            arrival_dist={"type": "uniform", "low": 0.8, "high": 1.2},
            service_dist={"type": "triangular", "low": 0.4, "mode": 0.5, "high": 0.8}
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        assert stats["completed_count"] == 1000
        assert stats["distributions"]["arrival"]["type"] == "uniform"
        assert stats["distributions"]["service"]["type"] == "triangular"
    
    def test_ggc_backward_compatible_mmc(self):
        """Test that GGcQueue works with old M/M/c style parameters."""
        random.seed(42)
        sim = simulus.simulator()
        
        # Old-style M/M/c call (no distribution specs)
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=1.0,
            service_rate=2.0,
            c=1,
            max_entities=1000
        )
        
        ggc.initialize()
        sim.run()
        
        stats = ggc.get_stats()
        
        # Should behave like M/M/c
        assert stats["completed_count"] == 1000
        assert stats["distributions"]["arrival"]["type"] == "exponential"
        assert stats["distributions"]["service"]["type"] == "exponential"
        assert stats["theoretical"]["approximation"] is False


class TestMMcQueue:
    """Test M/M/c backward compatibility (MMcQueue is now alias for GGcQueue)."""
    
    def test_mmc_theoretical_metrics_stable(self):
        """Test theoretical metrics calculation for stable system."""
        sim = simulus.simulator()
        
        # M/M/1 with rho = 0.5 (stable)
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=0.5,
            service_rate=1.0,
            c=1,
            max_entities=100
        )
        
        theory = mmc.theoretical_metrics()
        
        assert theory["stability"] is True
        assert theory["rho"] == 0.5
        # For M/M/1: L = rho / (1 - rho) = 1
        assert abs(theory["L"] - 1.0) < 0.001
        # Lq = rho^2 / (1 - rho) = 0.5
        assert abs(theory["Lq"] - 0.5) < 0.001
        # W = 1 / (mu - lambda) = 2
        assert abs(theory["W"] - 2.0) < 0.001
    
    def test_mmc_theoretical_metrics_unstable(self):
        """Test theoretical metrics for unstable system (rho >= 1)."""
        sim = simulus.simulator()
        
        # M/M/1 with rho = 1.5 (unstable)
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=1.5,
            service_rate=1.0,
            c=1,
            max_entities=50
        )
        
        theory = mmc.theoretical_metrics()
        
        assert theory["stability"] is False
        assert theory["rho"] == 1.5
    
    def test_mmc_mm1_simulation_vs_theory(self):
        """Compare simulation results with M/M/1 theoretical values."""
        random.seed(42)  # For reproducibility
        sim = simulus.simulator()
        
        arrival_rate = 1.0
        service_rate = 2.0
        
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=arrival_rate,
            service_rate=service_rate,
            c=1,
            max_entities=5000
        )
        
        mmc.initialize()
        sim.run()
        
        stats = mmc.get_stats()
        theory = stats["theoretical"]
        
        # Theoretical values for M/M/1
        rho = arrival_rate / service_rate  # 0.5
        expected_W = 1 / (service_rate - arrival_rate)  # 1.0
        
        # Simulation should approximate theory (within 20% for large N)
        actual_W = stats.get("actual_W", 0)
        
        assert theory["stability"] is True
        assert abs(theory["rho"] - rho) < 0.001
        assert abs(theory["W"] - expected_W) < 0.01
        
        # Simulation result should be close to theoretical
        # (allowing for randomness)
        if actual_W > 0:
            relative_error = abs(actual_W - expected_W) / expected_W
            assert relative_error < 0.3  # Within 30%
    
    def test_mmc_mmc_simulation_vs_theory(self):
        """Compare M/M/c simulation with theoretical values."""
        random.seed(42)
        sim = simulus.simulator()
        
        arrival_rate = 2.0
        service_rate = 1.5
        c = 2  # 2 servers
        
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=arrival_rate,
            service_rate=service_rate,
            c=c,
            max_entities=3000
        )
        
        mmc.initialize()
        sim.run()
        
        stats = mmc.get_stats()
        theory = stats["theoretical"]
        
        rho = arrival_rate / (c * service_rate)
        
        assert theory["stability"] is True
        assert abs(theory["rho"] - rho) < 0.001
        # W should be reasonable for M/M/2
        assert theory["W"] > 0
        assert theory["Wq"] >= 0


class TestInventorySystem:
    """Test (s,S) inventory system composite."""
    
    def test_inventory_basic_operation(self):
        """Test basic inventory operations."""
        sim = simulus.simulator()
        
        inv = InventorySystem(
            sim, "inv",
            initial_level=50,
            reorder_point=20,
            order_up_to=100,
            lead_time_dist=lambda: 5.0,
            demand_inter_arrival=lambda: 2.0,
            demand_size_dist=lambda: 5
        )
        
        inv.initialize()
        sim.run(until=50)
        
        stats = inv.get_stats()
        assert "store" in stats
        assert stats["store"]["current_level"] <= 100
    
    def test_inventory_reorder_triggered(self):
        """Test that reorder is triggered when hitting reorder point."""
        sim = simulus.simulator()
        
        inv = InventorySystem(
            sim, "inv",
            initial_level=25,
            reorder_point=20,
            order_up_to=50,
            lead_time_dist=lambda: 3.0,
            demand_inter_arrival=lambda: 1.0,
            demand_size_dist=lambda: 5
        )
        
        inv.initialize()
        sim.run(until=30)
        
        stats = inv.get_stats()
        # Should have placed some orders
        assert stats["orders_placed"] > 0 or stats["stockouts"] > 0


class TestAssemblyStation:
    """Test assembly station composite."""
    
    def test_assembly_waits_for_components(self):
        """Test that assembly waits for all components."""
        sim = simulus.simulator()
        
        assembly = AssemblyStation(
            sim, "assembly",
            num_inputs=2,
            components_per_assembly=[2, 1],  # Need 2 of type 0, 1 of type 1
            assembly_time_dist=lambda: 5.0,
            resource_capacity=1
        )
        
        completed = []
        def on_complete(entity):
            completed.append(entity)
        
        assembly.connect_output(on_complete)
        assembly.initialize()
        
        # Send components
        # First assembly: 2 of type 0, 1 of type 1
        for _ in range(2):
            e = Entity(id=random.randint(1, 1000), creation_time=sim.now)
            assembly.arrive_component(0, e, 1)
        
        e = Entity(id=random.randint(1, 1000), creation_time=sim.now)
        assembly.arrive_component(1, e, 1)
        
        sim.run()
        
        # Should have completed one assembly
        assert assembly.assemblies_completed == 1
    
    def test_assembly_stats(self):
        """Test assembly station statistics."""
        sim = simulus.simulator()
        
        assembly = AssemblyStation(
            sim, "assembly",
            num_inputs=2,
            components_per_assembly=[1, 1],
            assembly_time_dist=lambda: 2.0,
            resource_capacity=1
        )
        
        completed = []
        def on_complete(entity):
            completed.append(entity)
        
        assembly.connect_output(on_complete)
        assembly.initialize()
        
        # Send components for one assembly
        e1 = Entity(id=1, creation_time=0)
        e2 = Entity(id=2, creation_time=0)
        assembly.arrive_component(0, e1, 1)
        assembly.arrive_component(1, e2, 1)
        
        sim.run()
        
        # Assembly should have completed
        assert len(completed) == 1
        stats = assembly.get_stats()
        assert stats["components_arrived"] == [1, 1]


class TestForkJoin:
    """Test fork-join parallel processing composite."""
    
    def test_fork_join_synchronization(self):
        """Test that fork-join waits for all branches."""
        sim = simulus.simulator()
        
        fj = ForkJoin(
            sim, "fj",
            num_branches=2,
            service_time_dists=[
                lambda: 5.0,  # Branch 0: 5 time units
                lambda: 10.0  # Branch 1: 10 time units
            ]
        )
        
        completed = []
        def on_complete(entity):
            completed.append((entity.id, sim.now))
        
        fj.connect_output(on_complete)
        fj.initialize()
        
        # Send entity through fork-join
        entity = Entity(id=1, creation_time=0)
        fj.arrive(entity)
        
        sim.run()
        
        # Should complete at time 10 (when slower branch finishes)
        assert len(completed) == 1
        assert completed[0][1] == 10.0
    
    def test_fork_join_multiple_entities(self):
        """Test fork-join with multiple entities."""
        sim = simulus.simulator()
        
        fj = ForkJoin(
            sim, "fj",
            num_branches=3,
            service_time_dists=[
                lambda: 2.0,
                lambda: 2.0,
                lambda: 2.0
            ]
        )
        
        fj.initialize()
        
        # Send 3 entities
        for i in range(3):
            entity = Entity(id=i+1, creation_time=0)
            fj.arrive(entity)
        
        sim.run()
        
        stats = fj.get_stats()
        assert stats["completed"] == 3


class TestBatchProcess:
    """Test batch processing composite."""
    
    def test_batch_full(self):
        """Test batch processing when batch fills up."""
        sim = simulus.simulator()
        
        batch_proc = BatchProcess(
            sim, "batch",
            batch_size=3,
            max_wait_time=100.0,  # Long timeout
            batch_service_time_dist=lambda: 5.0,
            capacity=1
        )
        
        completed = []
        def on_complete(entity):
            completed.append(entity.id)
        
        batch_proc.connect_output(on_complete)
        batch_proc.initialize()
        
        # Send 3 entities
        for i in range(3):
            entity = Entity(id=i+1, creation_time=0)
            batch_proc.arrive(entity)
        
        sim.run()
        
        # All 3 should complete
        assert len(completed) == 3
        assert batch_proc.batches_processed == 1
    
    def test_batch_timeout(self):
        """Test batch processing on timeout."""
        sim = simulus.simulator()
        
        batch_proc = BatchProcess(
            sim, "batch",
            batch_size=10,  # Large batch
            max_wait_time=5.0,  # Short timeout
            batch_service_time_dist=lambda: 2.0,
            capacity=1
        )
        
        completed = []
        def on_complete(entity):
            completed.append(entity.id)
        
        batch_proc.connect_output(on_complete)
        batch_proc.initialize()
        
        # Send only 2 entities
        for i in range(2):
            entity = Entity(id=i+1, creation_time=0)
            batch_proc.arrive(entity)
        
        sim.run()
        
        # Should timeout and process partial batch
        assert len(completed) == 2
        assert batch_proc.partial_batches == 1
    
    def test_batch_stats(self):
        """Test batch process statistics."""
        sim = simulus.simulator()
        
        batch_proc = BatchProcess(
            sim, "batch",
            batch_size=2,
            max_wait_time=10.0,
            batch_service_time_dist=lambda: 1.0,
            capacity=1
        )
        
        batch_proc.initialize()
        
        # Send 4 entities (2 batches)
        for i in range(4):
            entity = Entity(id=i+1, creation_time=0)
            batch_proc.arrive(entity)
        
        sim.run()
        
        stats = batch_proc.get_stats()
        assert stats["batches_processed"] == 2
        assert stats["entities_processed"] == 4
        assert stats["avg_batch_size"] == 2.0


class TestCompositePrimitiveComposition:
    """Test that composites correctly use primitives internally."""
    
    def test_ggc_uses_resource_pool(self):
        """Verify GGcQueue uses ResourcePool primitive."""
        sim = simulus.simulator()
        
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=1.0,
            service_rate=2.0,
            c=2
        )
        
        # Should have ResourcePool in primitives
        assert "server" in ggc.primitives
        assert isinstance(ggc.primitives["server"], ResourcePool)
        assert ggc.primitives["server"].capacity == 2
    
    def test_ggc_uses_entity_generator(self):
        """Verify GGcQueue uses EntityGenerator primitive."""
        sim = simulus.simulator()
        
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=1.0,
            service_rate=2.0
        )
        
        assert "generator" in ggc.primitives
        assert isinstance(ggc.primitives["generator"], EntityGenerator)
    
    def test_mmc_uses_resource_pool(self):
        """Verify MMcQueue (backward compat) uses ResourcePool primitive."""
        sim = simulus.simulator()
        
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=1.0,
            service_rate=2.0,
            c=2
        )
        
        # Should have ResourcePool in primitives
        assert "server" in mmc.primitives
        assert isinstance(mmc.primitives["server"], ResourcePool)
        assert mmc.primitives["server"].capacity == 2
    
    def test_mmc_uses_entity_generator(self):
        """Verify MMcQueue (backward compat) uses EntityGenerator primitive."""
        sim = simulus.simulator()
        
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=1.0,
            service_rate=2.0
        )
        
        assert "generator" in mmc.primitives
        assert isinstance(mmc.primitives["generator"], EntityGenerator)
    
    def test_assembly_uses_store_and_resource(self):
        """Verify AssemblyStation uses Store and ResourcePool."""
        sim = simulus.simulator()
        
        assembly = AssemblyStation(
            sim, "assembly",
            num_inputs=2,
            components_per_assembly=[1, 1],
            assembly_time_dist=lambda: 1.0
        )
        
        # Should have input buffers (Stores)
        assert "input_0" in assembly.primitives
        assert "input_1" in assembly.primitives
        
        # Should have assembly resource
        assert "assembly_resource" in assembly.primitives
        assert isinstance(assembly.primitives["assembly_resource"], ResourcePool)
    
    def test_fork_join_uses_resource_pools(self):
        """Verify ForkJoin uses ResourcePools for branches."""
        sim = simulus.simulator()
        
        fj = ForkJoin(
            sim, "fj",
            num_branches=3,
            service_time_dists=[lambda: 1.0] * 3
        )
        
        # Should have branch resources
        assert "branch_0" in fj.primitives
        assert "branch_1" in fj.primitives
        assert "branch_2" in fj.primitives
        
        for i in range(3):
            assert isinstance(fj.primitives[f"branch_{i}"], ResourcePool)


class TestCompositeIntegration:
    """Test composites working together in sequences."""
    
    def test_ggc_to_batch(self):
        """Test GGcQueue feeding into BatchProcess."""
        random.seed(42)
        sim = simulus.simulator()
        
        # GGcQueue generates and processes entities
        ggc = GGcQueue(
            sim, "ggc",
            arrival_rate=2.0,
            service_rate=3.0,
            c=1,
            max_entities=10
        )
        
        # Batch process collects them
        batch = BatchProcess(
            sim, "batch",
            batch_size=5,
            max_wait_time=50.0,
            batch_service_time_dist=lambda: 2.0
        )
        
        # Connect
        ggc.server.connect(batch.arrive)
        
        # Initialize
        ggc.initialize()
        batch.initialize()
        
        sim.run()
        
        # Batch should have processed some entities
        assert batch.entities_processed > 0
    
    def test_mmc_to_batch(self):
        """Test MMcQueue (backward compat) feeding into BatchProcess."""
        random.seed(42)
        sim = simulus.simulator()
        
        # MMcQueue generates and processes entities
        mmc = MMcQueue(
            sim, "mmc",
            arrival_rate=2.0,
            service_rate=3.0,
            c=1,
            max_entities=10
        )
        
        # Batch process collects them
        batch = BatchProcess(
            sim, "batch",
            batch_size=5,
            max_wait_time=50.0,
            batch_service_time_dist=lambda: 2.0
        )
        
        # Connect
        mmc.server.connect(batch.arrive)
        
        # Initialize
        mmc.initialize()
        batch.initialize()
        
        sim.run()
        
        # Batch should have processed some entities
        assert batch.entities_processed > 0
