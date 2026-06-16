"""
Tests for new composite templates in MCP-DES.

Tests JobRouter, Sequencer, and LoadBalancer composites.
"""

import pytest
import simulus
from mcp_des.composites import JobRouter, Sequencer, LoadBalancer, MMcQueue
from mcp_des.primitives import Entity


class TestJobRouter:
    """Test the JobRouter composite."""
    
    def test_job_router_creation(self):
        """Test creating a JobRouter."""
        sim = simulus.simulator()
        router = JobRouter(
            sim, "test_router",
            routing_rules={"job_type == 'urgent'": "urgent_port", "default": "normal_port"},
            default_route="normal_port"
        )
        
        assert router.name == "test_router"
        assert router.default_route == "normal_port"
        assert "urgent_port" in router.routing_rules.values()
    
    def test_job_router_simple_condition(self):
        """Test routing with simple equality condition."""
        sim = simulus.simulator()
        router = JobRouter(
            sim, "test_router",
            routing_rules={"job_type == 'urgent'": "urgent_port"},
            default_route="normal_port"
        )
        
        # Create test entity
        entity = Entity(id=1, creation_time=0)
        entity.attributes["job_type"] = "urgent"
        
        # Track routed entities
        routed = {"urgent_port": [], "normal_port": []}
        
        def make_handler(port):
            def handler(e):
                routed[port].append(e)
            return handler
        
        router.connect_output("urgent_port", make_handler("urgent_port"))
        router.connect_output("normal_port", make_handler("normal_port"))
        
        # Route entity
        router.route_entity(entity)
        
        assert len(routed["urgent_port"]) == 1
        assert len(routed["normal_port"]) == 0
    
    def test_job_router_default_route(self):
        """Test that unmatched entities go to default route."""
        sim = simulus.simulator()
        router = JobRouter(
            sim, "test_router",
            routing_rules={"job_type == 'urgent'": "urgent_port"},
            default_route="normal_port"
        )
        
        # Create test entity with non-matching attribute
        entity = Entity(id=1, creation_time=0)
        entity.attributes["job_type"] = "standard"
        
        routed = {"urgent_port": [], "normal_port": []}
        
        def make_handler(port):
            def handler(e):
                routed[port].append(e)
            return handler
        
        router.connect_output("urgent_port", make_handler("urgent_port"))
        router.connect_output("normal_port", make_handler("normal_port"))
        
        router.route_entity(entity)
        
        assert len(routed["urgent_port"]) == 0
        assert len(routed["normal_port"]) == 1
    
    def test_job_router_numeric_comparison(self):
        """Test routing with numeric comparison."""
        sim = simulus.simulator()
        router = JobRouter(
            sim, "test_router",
            routing_rules={"priority > 5": "high_priority"},
            default_route="low_priority"
        )
        
        # High priority entity
        entity_high = Entity(id=1, creation_time=0)
        entity_high.attributes["priority"] = 8
        
        # Low priority entity
        entity_low = Entity(id=2, creation_time=0)
        entity_low.attributes["priority"] = 3
        
        routed = {"high_priority": [], "low_priority": []}
        
        def make_handler(port):
            def handler(e):
                routed[port].append(e)
            return handler
        
        router.connect_output("high_priority", make_handler("high_priority"))
        router.connect_output("low_priority", make_handler("low_priority"))
        
        router.route_entity(entity_high)
        router.route_entity(entity_low)
        
        assert len(routed["high_priority"]) == 1
        assert len(routed["low_priority"]) == 1
    
    def test_job_router_stats(self):
        """Test JobRouter statistics."""
        sim = simulus.simulator()
        router = JobRouter(
            sim, "test_router",
            routing_rules={"type == 'A'": "port_a", "type == 'B'": "port_b"},
            default_route="default_port"
        )
        
        # Route several entities
        for i in range(5):
            entity = Entity(id=i, creation_time=0)
            entity.attributes["type"] = "A" if i < 3 else ("B" if i < 4 else "C")
            router.route_entity(entity)
        
        stats = router.get_stats()
        
        assert stats["entities_routed"] == 5
        assert stats["route_counts"]["port_a"] == 3
        assert stats["route_counts"]["port_b"] == 1
        assert stats["route_counts"]["default_port"] == 1
    
    def test_job_router_multiple_conditions(self):
        """Test routing with multiple conditions."""
        sim = simulus.simulator()
        router = JobRouter(
            sim, "test_router",
            routing_rules={
                "priority == 10": "critical",
                "priority >= 7": "high",
                "priority >= 4": "medium"
            },
            default_route="low"
        )
        
        entities = [
            (1, 10, "critical"),
            (2, 8, "high"),
            (3, 5, "medium"),
            (4, 2, "low")
        ]
        
        routed = {k: [] for k in ["critical", "high", "medium", "low"]}
        
        for port in routed:
            router.connect_output(port, lambda e, p=port: routed[p].append(e))
        
        for id, priority, expected in entities:
            entity = Entity(id=id, creation_time=0)
            entity.attributes["priority"] = priority
            router.route_entity(entity)
        
        assert len(routed["critical"]) == 1
        assert len(routed["high"]) == 1
        assert len(routed["medium"]) == 1
        assert len(routed["low"]) == 1


class TestSequencer:
    """Test the Sequencer composite."""
    
    def test_sequencer_creation(self):
        """Test creating a Sequencer."""
        sim = simulus.simulator()
        sequencer = Sequencer(
            sim, "test_sequencer",
            sequence_attribute="seq_num",
            batch_size=1
        )
        
        assert sequencer.name == "test_sequencer"
        assert sequencer.sequence_attribute == "seq_num"
        assert sequencer.batch_size == 1
    
    def test_sequencer_in_order(self):
        """Test sequencing entities in order."""
        sim = simulus.simulator()
        sequencer = Sequencer(
            sim, "test_sequencer",
            sequence_attribute="seq_num",
            batch_size=1
        )
        
        released = []
        sequencer.connect_output(lambda e: released.append(e))
        
        # Arrive in order
        for i in range(1, 4):
            entity = Entity(id=i, creation_time=0)
            entity.attributes["seq_num"] = i
            sequencer.arrive(entity)
        
        assert len(released) == 3
        assert [e.attributes["seq_num"] for e in released] == [1, 2, 3]
    
    def test_sequencer_out_of_order(self):
        """Test sequencing entities arriving out of order."""
        sim = simulus.simulator()
        sequencer = Sequencer(
            sim, "test_sequencer",
            sequence_attribute="seq_num",
            batch_size=1
        )
        
        released = []
        sequencer.connect_output(lambda e: released.append(e))
        
        # Arrive out of order: 2, 3, 1
        entity2 = Entity(id=2, creation_time=0)
        entity2.attributes["seq_num"] = 2
        sequencer.arrive(entity2)
        
        entity3 = Entity(id=3, creation_time=0)
        entity3.attributes["seq_num"] = 3
        sequencer.arrive(entity3)
        
        # Nothing released yet (waiting for seq 1)
        assert len(released) == 0
        
        # Now arrive entity 1
        entity1 = Entity(id=1, creation_time=0)
        entity1.attributes["seq_num"] = 1
        sequencer.arrive(entity1)
        
        # First entity (seq 1) should be released
        assert len(released) == 1
        assert released[0].attributes["seq_num"] == 1
    
    def test_sequencer_batch_release(self):
        """Test releasing entities in batches."""
        sim = simulus.simulator()
        sequencer = Sequencer(
            sim, "test_sequencer",
            sequence_attribute="seq_num",
            batch_size=3
        )
        
        released = []
        sequencer.connect_output(lambda e: released.append(e))
        
        # Arrive 5 entities in order
        for i in range(1, 6):
            entity = Entity(id=i, creation_time=0)
            entity.attributes["seq_num"] = i
            sequencer.arrive(entity)
        
        # All 5 should be released (batch size doesn't limit total, just grouping)
        assert len(released) == 5
        
        # Arrive 6th entity
        entity6 = Entity(id=6, creation_time=0)
        entity6.attributes["seq_num"] = 6
        sequencer.arrive(entity6)
        
        # 6th should also be released
        assert len(released) == 6
    
    def test_sequencer_stats(self):
        """Test Sequencer statistics."""
        sim = simulus.simulator()
        sequencer = Sequencer(
            sim, "test_sequencer",
            sequence_attribute="seq_num",
            batch_size=1
        )
        
        # Arrive some entities
        for i in [2, 3, 1]:  # Out of order
            entity = Entity(id=i, creation_time=0)
            entity.attributes["seq_num"] = i
            sequencer.arrive(entity)
        
        stats = sequencer.get_stats()
        
        assert stats["entities_received"] == 3
        # At least seq 1 should be released
        assert stats["entities_released"] >= 1
        assert stats["out_of_order_arrivals"] == 2  # 2 and 3 arrived before 1
    
    def test_sequencer_default_sequence(self):
        """Test that entities without sequence attribute get default."""
        sim = simulus.simulator()
        sequencer = Sequencer(
            sim, "test_sequencer",
            sequence_attribute="seq_num",
            batch_size=1
        )
        
        released = []
        sequencer.connect_output(lambda e: released.append(e))
        
        # Arrive entities without sequence number
        for i in range(3):
            entity = Entity(id=i, creation_time=0)
            # No seq_num attribute
            sequencer.arrive(entity)
        
        # Should be released in arrival order
        assert len(released) == 3


class TestLoadBalancer:
    """Test the LoadBalancer composite."""
    
    def test_load_balancer_creation(self):
        """Test creating a LoadBalancer."""
        sim = simulus.simulator()
        lb = LoadBalancer(
            sim, "test_lb",
            targets=["server1", "server2", "server3"],
            strategy="round_robin"
        )
        
        assert lb.name == "test_lb"
        assert lb.targets == ["server1", "server2", "server3"]
        assert lb.strategy == "round_robin"
    
    def test_load_balancer_invalid_strategy(self):
        """Test that invalid strategy raises error."""
        sim = simulus.simulator()
        with pytest.raises(ValueError):
            LoadBalancer(
                sim, "test_lb",
                targets=["server1"],
                strategy="invalid_strategy"
            )
    
    def test_round_robin_distribution(self):
        """Test round-robin distribution."""
        sim = simulus.simulator()
        lb = LoadBalancer(
            sim, "test_lb",
            targets=["A", "B", "C"],
            strategy="round_robin"
        )
        
        distributed = {"A": [], "B": [], "C": []}
        
        for target in lb.targets:
            lb.connect_output(target, lambda e, t=target: distributed[t].append(e))
        
        # Distribute 6 entities
        for i in range(6):
            entity = Entity(id=i, creation_time=0)
            lb.distribute(entity)
        
        # Should be evenly distributed
        assert len(distributed["A"]) == 2
        assert len(distributed["B"]) == 2
        assert len(distributed["C"]) == 2
    
    def test_random_distribution(self):
        """Test random distribution."""
        sim = simulus.simulator()
        lb = LoadBalancer(
            sim, "test_lb",
            targets=["A", "B"],
            strategy="random"
        )
        
        distributed = {"A": [], "B": []}
        
        for target in lb.targets:
            lb.connect_output(target, lambda e, t=target: distributed[t].append(e))
        
        # Distribute many entities
        for i in range(100):
            entity = Entity(id=i, creation_time=0)
            lb.distribute(entity)
        
        # Both should have some entities (probabilistic)
        assert len(distributed["A"]) > 0
        assert len(distributed["B"]) > 0
        assert len(distributed["A"]) + len(distributed["B"]) == 100
    
    def test_least_loaded_distribution(self):
        """Test least-loaded distribution."""
        sim = simulus.simulator()
        lb = LoadBalancer(
            sim, "test_lb",
            targets=["A", "B"],
            strategy="least_loaded"
        )
        
        distributed = {"A": [], "B": []}
        
        for target in lb.targets:
            lb.connect_output(target, lambda e, t=target: distributed[t].append(e))
        
        # Distribute entities
        for i in range(4):
            entity = Entity(id=i, creation_time=0)
            lb.distribute(entity)
        
        # All entities should be distributed
        total = len(distributed["A"]) + len(distributed["B"])
        assert total == 4
    
    def test_load_balancer_stats(self):
        """Test LoadBalancer statistics."""
        sim = simulus.simulator()
        lb = LoadBalancer(
            sim, "test_lb",
            targets=["A", "B", "C"],
            strategy="round_robin"
        )
        
        # Distribute some entities
        for i in range(9):
            entity = Entity(id=i, creation_time=0)
            lb.distribute(entity)
        
        stats = lb.get_stats()
        
        assert stats["entities_received"] == 9
        assert stats["entities_distributed"]["A"] == 3
        assert stats["entities_distributed"]["B"] == 3
        assert stats["entities_distributed"]["C"] == 3
        assert stats["strategy"] == "round_robin"
    
    def test_load_balancer_connect_unknown_target(self):
        """Test connecting to unknown target raises error."""
        sim = simulus.simulator()
        lb = LoadBalancer(
            sim, "test_lb",
            targets=["A", "B"],
            strategy="round_robin"
        )
        
        with pytest.raises(ValueError):
            lb.connect_output("C", lambda e: None)


class TestCompositeIntegration:
    """Test integration of new composites with existing system."""
    
    def test_job_router_with_mmc_queue(self):
        """Test JobRouter connected to MMcQueues."""
        sim = simulus.simulator()
        
        # Create router
        router = JobRouter(
            sim, "router",
            routing_rules={"priority == 'high'": "fast_queue"},
            default_route="slow_queue"
        )
        
        # Create queues
        fast_queue = MMcQueue(sim, "fast_queue", arrival_rate=0, service_rate=2.0, c=2)
        slow_queue = MMcQueue(sim, "slow_queue", arrival_rate=0, service_rate=1.0, c=1)
        
        # Connect router to queues
        router.connect_output("fast_queue", fast_queue.server.arrive)
        router.connect_output("slow_queue", slow_queue.server.arrive)
        
        # Route entities
        for i in range(5):
            entity = Entity(id=i, creation_time=sim.now)
            entity.attributes["priority"] = "high" if i < 2 else "low"
            router.route_entity(entity)
        
        # Check distribution
        assert len(fast_queue.server.queue) + fast_queue.server.resource.num_in_service() == 2
        assert len(slow_queue.server.queue) + slow_queue.server.resource.num_in_service() == 3
    
    def test_load_balancer_with_multiple_queues(self):
        """Test LoadBalancer distributing to multiple queues."""
        sim = simulus.simulator()
        
        # Create load balancer
        lb = LoadBalancer(
            sim, "lb",
            targets=["q1", "q2", "q3"],
            strategy="round_robin"
        )
        
        # Create queues
        queues = {
            "q1": MMcQueue(sim, "queue1", arrival_rate=0, service_rate=1.0),
            "q2": MMcQueue(sim, "queue2", arrival_rate=0, service_rate=1.0),
            "q3": MMcQueue(sim, "queue3", arrival_rate=0, service_rate=1.0)
        }
        
        # Connect load balancer to queues
        for target, queue in queues.items():
            lb.connect_output(target, queue.server.arrive)
        
        # Distribute entities
        for i in range(6):
            entity = Entity(id=i, creation_time=sim.now)
            lb.distribute(entity)
        
        # Check even distribution
        for queue in queues.values():
            total = len(queue.server.queue) + queue.server.resource.num_in_service()
            assert total == 2
    
    def test_sequencer_with_downstream_processing(self):
        """Test Sequencer feeding into downstream processing."""
        sim = simulus.simulator()
        
        # Create sequencer
        sequencer = Sequencer(
            sim, "sequencer",
            sequence_attribute="order",
            batch_size=1
        )
        
        # Create downstream queue
        queue = MMcQueue(sim, "downstream", arrival_rate=0, service_rate=1.0)
        
        # Connect sequencer to queue
        sequencer.connect_output(queue.server.arrive)
        
        # Arrive entities out of order
        entities = [
            Entity(id=2, creation_time=0),
            Entity(id=3, creation_time=0),
            Entity(id=1, creation_time=0)
        ]
        entities[0].attributes["order"] = 2
        entities[1].attributes["order"] = 3
        entities[2].attributes["order"] = 1
        
        for e in entities:
            sequencer.arrive(e)
        
        # Entity 1 (in sequence) should have been released to queue
        total_in_queue = len(queue.server.queue) + queue.server.resource.num_in_service()
        assert total_in_queue >= 1


class TestCompositeTimeScaleSupport:
    """Test that new composites support time scale parameters."""
    
    def test_job_router_has_time_scale_params(self):
        """Test JobRouter initialization with time-related context."""
        sim = simulus.simulator()
        
        # JobRouter doesn't have explicit time params but should work in time-scaled sims
        router = JobRouter(
            sim, "router",
            routing_rules={"type == 'A'": "port_a"},
            default_route="port_b"
        )
        
        assert router is not None
        assert hasattr(router, 'name')
    
    def test_sequencer_with_timeout(self):
        """Test Sequencer with max_wait_time parameter."""
        sim = simulus.simulator()
        
        sequencer = Sequencer(
            sim, "sequencer",
            sequence_attribute="seq",
            batch_size=5,
            max_wait_time=100  # Time-related parameter
        )
        
        assert sequencer.max_wait_time == 100
    
    def test_load_balancer_in_time_scaled_sim(self):
        """Test LoadBalancer in a time-scaled simulation context."""
        sim = simulus.simulator()
        
        lb = LoadBalancer(
            sim, "lb",
            targets=["s1", "s2"],
            strategy="round_robin"
        )
        
        # Create entity at current sim time
        entity = Entity(id=1, creation_time=sim.now)
        lb.distribute(entity)
        
        assert lb.entities_received == 1
        assert entity.creation_time == 0  # Sim just started


class TestCompositeInputOutputPorts:
    """Test input/output port functionality."""
    
    def test_job_router_input_port(self):
        """Test JobRouter input port."""
        sim = simulus.simulator()
        
        router = JobRouter(
            sim, "router",
            routing_rules={},
            default_route="out",
            use_input_port=True
        )
        
        assert router.input_port is not None
        assert router.input_port.port_type == "input"
    
    def test_sequencer_input_output_ports(self):
        """Test Sequencer input and output ports."""
        sim = simulus.simulator()
        
        sequencer = Sequencer(
            sim, "sequencer",
            sequence_attribute="seq",
            use_input_port=True,
            use_output_port=True
        )
        
        assert sequencer.input_port is not None
        assert sequencer.output_port is not None
        assert sequencer.input_port.port_type == "input"
        assert sequencer.output_port.port_type == "output"
    
    def test_load_balancer_input_output_ports(self):
        """Test LoadBalancer input and output ports."""
        sim = simulus.simulator()
        
        lb = LoadBalancer(
            sim, "lb",
            targets=["A", "B"],
            use_input_port=True,
            use_output_ports=True
        )
        
        assert lb.input_port is not None
        assert len(lb.output_ports) == 2
        assert "A" in lb.output_ports
        assert "B" in lb.output_ports


class TestCompositeEdgeCases:
    """Test edge cases and error handling."""
    
    def test_job_router_empty_rules(self):
        """Test JobRouter with empty routing rules."""
        sim = simulus.simulator()
        
        router = JobRouter(
            sim, "router",
            routing_rules={},
            default_route="out"
        )
        
        entity = Entity(id=1, creation_time=0)
        routed = []
        router.connect_output("out", lambda e: routed.append(e))
        
        router.route_entity(entity)
        
        assert len(routed) == 1  # Should go to default
    
    def test_sequencer_empty_buffer(self):
        """Test Sequencer with empty buffer operations."""
        sim = simulus.simulator()
        
        sequencer = Sequencer(
            sim, "sequencer",
            sequence_attribute="seq",
            batch_size=1
        )
        
        # Try to release from empty buffer
        sequencer._try_release()
        
        assert len(sequencer.entity_buffer) == 0
    
    def test_load_balancer_single_target(self):
        """Test LoadBalancer with single target."""
        sim = simulus.simulator()
        
        lb = LoadBalancer(
            sim, "lb",
            targets=["only"],
            strategy="round_robin"
        )
        
        distributed = []
        lb.connect_output("only", lambda e: distributed.append(e))
        
        for i in range(5):
            entity = Entity(id=i, creation_time=0)
            lb.distribute(entity)
        
        assert len(distributed) == 5
    
    def test_sequencer_duplicate_sequence_numbers(self):
        """Test Sequencer with duplicate sequence numbers."""
        sim = simulus.simulator()
        
        sequencer = Sequencer(
            sim, "sequencer",
            sequence_attribute="seq",
            batch_size=1
        )
        
        released = []
        sequencer.connect_output(lambda e: released.append(e))
        
        # Two entities with same sequence number
        e1 = Entity(id=1, creation_time=0)
        e1.attributes["seq"] = 1
        e2 = Entity(id=2, creation_time=0)
        e2.attributes["seq"] = 1
        
        sequencer.arrive(e1)
        sequencer.arrive(e2)
        
        # First one should be released, second buffered (same seq num)
        assert len(released) == 1
        assert released[0].id == 1
        # The second entity with same seq num is still in buffer
        assert len(sequencer.entity_buffer) >= 1
