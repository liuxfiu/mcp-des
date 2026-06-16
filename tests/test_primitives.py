"""
Tests for MCP-DES Primitives

Tests each primitive in isolation to verify correct behavior.
"""

import pytest
import simulus
import random
import math

from mcp_des.primitives import (
    Entity, EntityGenerator, ResourcePool, Store, 
    EventScheduler, QueueDiscipline
)


class TestEntity:
    """Test the Entity class."""
    
    def test_entity_creation(self):
        """Test basic entity creation."""
        entity = Entity(id=1, creation_time=0.0)
        assert entity.id == 1
        assert entity.creation_time == 0.0
        assert entity.attributes == {}
        assert entity.history == []
    
    def test_entity_with_attributes(self):
        """Test entity with custom attributes."""
        entity = Entity(
            id=2, 
            creation_time=5.0,
            attributes={"priority": 1, "type": "customer"}
        )
        assert entity.attributes["priority"] == 1
        assert entity.attributes["type"] == "customer"
    
    def test_entity_record_event(self):
        """Test recording events in entity history."""
        entity = Entity(id=3, creation_time=0.0)
        entity.record_event("arrival", 10.0, {"location": "A"})
        
        assert len(entity.history) == 1
        assert entity.history[0] == ("arrival", 10.0, {"location": "A"})


class TestEntityGenerator:
    """Test the EntityGenerator primitive."""
    
    def setup_method(self):
        """Reset entity counter before each test."""
        EntityGenerator.reset_counter()
    
    def test_generator_creates_entities(self):
        """Test that generator creates entities with correct timing."""
        sim = simulus.simulator()
        
        # Deterministic inter-arrival: always 5.0
        arrivals = []
        def record_arrival(entity):
            arrivals.append((entity.id, sim.now))
        
        gen = EntityGenerator(
            sim, "gen", 
            inter_arrival_dist=lambda: 5.0,
            max_entities=3
        )
        gen.connect(record_arrival)
        gen.initialize()
        
        sim.run()
        
        assert len(arrivals) == 3
        assert arrivals[0] == (1, 5.0)
        assert arrivals[1] == (2, 10.0)
        assert arrivals[2] == (3, 15.0)
    
    def test_generator_custom_factory(self):
        """Test generator with custom entity factory."""
        sim = simulus.simulator()
        
        def custom_factory(entity_id, creation_time):
            return Entity(
                id=entity_id,
                creation_time=creation_time,
                attributes={"custom": True}
            )
        
        entities = []
        def collect(entity):
            entities.append(entity)
        
        gen = EntityGenerator(
            sim, "gen",
            inter_arrival_dist=lambda: 1.0,
            entity_factory=custom_factory,
            max_entities=2
        )
        gen.connect(collect)
        gen.initialize()
        
        sim.run()
        
        assert len(entities) == 2
        assert all(e.attributes.get("custom") for e in entities)
    
    def test_generator_stats(self):
        """Test generator statistics collection."""
        sim = simulus.simulator()
        
        gen = EntityGenerator(
            sim, "gen",
            inter_arrival_dist=lambda: 2.0,
            max_entities=5
        )
        gen.initialize()
        
        sim.run()
        
        stats = gen.get_stats()
        assert stats["entities_generated"] == 5
        assert stats["name"] == "gen"


class TestResourcePool:
    """Test the ResourcePool primitive."""
    
    def test_single_server_fifo(self):
        """Test single server with FIFO discipline."""
        sim = simulus.simulator()
        
        completed = []
        def on_complete(entity):
            completed.append((entity.id, sim.now))
        
        server = ResourcePool(
            sim, "server",
            capacity=1,
            service_time_dist=lambda: 10.0
        )
        server.connect(on_complete)
        server.initialize()
        
        # Arrive 3 entities at time 0
        for i in range(1, 4):
            entity = Entity(id=i, creation_time=0.0)
            server.arrive(entity)
        
        sim.run()
        
        # Entity 1: starts at 0, completes at 10
        # Entity 2: starts at 10, completes at 20
        # Entity 3: starts at 20, completes at 30
        assert len(completed) == 3
        assert completed[0] == (1, 10.0)
        assert completed[1] == (2, 20.0)
        assert completed[2] == (3, 30.0)
    
    def test_multiple_servers(self):
        """Test multiple servers processing in parallel."""
        sim = simulus.simulator()
        
        completed = []
        def on_complete(entity):
            completed.append((entity.id, sim.now))
        
        server = ResourcePool(
            sim, "server",
            capacity=2,
            service_time_dist=lambda: 10.0
        )
        server.connect(on_complete)
        server.initialize()
        
        # Arrive 2 entities at time 0
        for i in range(1, 3):
            entity = Entity(id=i, creation_time=0.0)
            server.arrive(entity)
        
        sim.run()
        
        # Both should complete at time 10 (parallel processing)
        assert len(completed) == 2
        assert completed[0] == (1, 10.0)
        assert completed[1] == (2, 10.0)
    
    def test_lifo_discipline(self):
        """Test LIFO queue discipline."""
        sim = simulus.simulator()
        
        completed = []
        def on_complete(entity):
            completed.append(entity.id)
        
        server = ResourcePool(
            sim, "server",
            capacity=1,
            service_time_dist=lambda: 5.0,
            queue_discipline=QueueDiscipline.LIFO
        )
        server.connect(on_complete)
        server.initialize()
        
        # Arrive 3 entities
        for i in range(1, 4):
            entity = Entity(id=i, creation_time=0.0)
            server.arrive(entity)
        
        sim.run()
        
        # LIFO: 1, 3, 2 (entity 3 arrives last, served second)
        assert completed == [1, 3, 2]
    
    def test_priority_discipline(self):
        """Test priority queue discipline."""
        sim = simulus.simulator()
        
        completed = []
        def on_complete(entity):
            completed.append((entity.id, entity.attributes.get("priority", 0)))
        
        server = ResourcePool(
            sim, "server",
            capacity=1,
            service_time_dist=lambda: 5.0,
            queue_discipline=QueueDiscipline.PRIORITY
        )
        server.connect(on_complete)
        server.initialize()
        
        # Arrive entities with different priorities
        # Entity 1: priority 1 (served first since arrives when idle)
        e1 = Entity(id=1, creation_time=0.0, attributes={"priority": 1})
        server.arrive(e1, priority=1)
        
        # Entity 2: priority 3 (high priority)
        e2 = Entity(id=2, creation_time=0.0, attributes={"priority": 3})
        server.arrive(e2, priority=3)
        
        # Entity 3: priority 2 (medium priority)
        e3 = Entity(id=3, creation_time=0.0, attributes={"priority": 2})
        server.arrive(e3, priority=2)
        
        sim.run()
        
        # Order: 1 (served immediately), 2 (highest priority), 3, then... wait
        # Actually entity 1 gets server, 2 and 3 queue
        # After 1: highest priority is 2, then 3
        assert completed[0][0] == 1
        assert completed[1][0] == 2  # Higher priority served first
        assert completed[2][0] == 3
    
    def test_resource_pool_stats(self):
        """Test resource pool statistics."""
        sim = simulus.simulator()
        
        server = ResourcePool(
            sim, "server",
            capacity=1,
            service_time_dist=lambda: 10.0
        )
        server.initialize()
        
        # Arrive 2 entities at time 0
        e1 = Entity(id=1, creation_time=0.0)
        e2 = Entity(id=2, creation_time=0.0)
        server.arrive(e1)
        server.arrive(e2)
        
        sim.run()
        
        stats = server.get_stats()
        assert stats["entities_processed"] == 2
        assert stats["capacity"] == 1
        # Entity 1: wait 0, Entity 2: wait 10, avg = 5
        assert stats["avg_wait_time"] == 5.0


class TestStore:
    """Test the Store primitive."""
    
    def test_store_put_get(self):
        """Test basic put and get operations."""
        sim = simulus.simulator()
        
        store = Store(sim, "store", initial_level=10)
        store.initialize()
        
        assert store.level == 10
        
        # Put 5 more
        assert store.put(5) is True
        assert store.level == 15
        
        # Get 3
        assert store.get(3) is True
        assert store.level == 12
    
    def test_store_capacity_limit(self):
        """Test store capacity enforcement."""
        sim = simulus.simulator()
        
        store = Store(sim, "store", initial_level=5, capacity=10)
        store.initialize()
        
        # Can put 5 more
        assert store.put(5) is True
        assert store.level == 10
        
        # Cannot put more (would exceed capacity)
        assert store.put(1) is False
        assert store.level == 10
    
    def test_store_insufficient_inventory(self):
        """Test get with insufficient inventory."""
        sim = simulus.simulator()
        
        store = Store(sim, "store", initial_level=5)
        store.initialize()
        
        # Cannot get more than available
        assert store.get(10) is False
        assert store.level == 5
    
    def test_store_stats(self):
        """Test store statistics."""
        sim = simulus.simulator()
        
        store = Store(sim, "store", initial_level=100)
        store.initialize()
        
        # Do some operations
        store.put(10)
        store.get(20)
        store.put(5)
        
        stats = store.get_stats()
        assert stats["total_puts"] == 2
        assert stats["total_gets"] == 1
        assert stats["current_level"] == 95


class TestEventScheduler:
    """Test the EventScheduler primitive."""
    
    def test_schedule_event(self):
        """Test scheduling events."""
        sim = simulus.simulator()
        
        events_executed = []
        
        def my_callback(arg1, arg2):
            events_executed.append((sim.now, arg1, arg2))
        
        scheduler = EventScheduler(sim, "scheduler")
        scheduler.initialize()
        
        # Schedule events
        scheduler.schedule(10, my_callback, "a", 1)
        scheduler.schedule(5, my_callback, "b", 2)
        scheduler.schedule(15, my_callback, "c", 3)
        
        sim.run()
        
        # Should execute in time order
        assert len(events_executed) == 3
        assert events_executed[0] == (5.0, "b", 2)
        assert events_executed[1] == (10.0, "a", 1)
        assert events_executed[2] == (15.0, "c", 3)
    
    def test_schedule_absolute(self):
        """Test absolute time scheduling."""
        sim = simulus.simulator()
        
        events = []
        def record(time):
            events.append(time)
        
        scheduler = EventScheduler(sim, "scheduler")
        scheduler.initialize()
        
        # Schedule at absolute times
        scheduler.schedule_absolute(50, record, 50)
        scheduler.schedule_absolute(25, record, 25)
        
        sim.run()
        
        assert events == [25, 50]
    
    def test_scheduler_stats(self):
        """Test scheduler statistics."""
        sim = simulus.simulator()
        
        def noop():
            pass
        
        scheduler = EventScheduler(sim, "scheduler")
        scheduler.initialize()
        
        scheduler.schedule(5, noop)
        scheduler.schedule(10, noop)
        
        stats_before = scheduler.get_stats()
        assert stats_before["events_scheduled"] == 2
        assert stats_before["events_executed"] == 0
        
        sim.run()
        
        stats_after = scheduler.get_stats()
        assert stats_after["events_executed"] == 2


class TestPrimitiveIntegration:
    """Test primitives working together."""
    
    def test_generator_to_server(self):
        """Test generator feeding into server."""
        sim = simulus.simulator()
        
        completed = []
        def on_complete(entity):
            completed.append((entity.id, sim.now))
        
        # Generator creates entities every 2 time units
        gen = EntityGenerator(
            sim, "gen",
            inter_arrival_dist=lambda: 2.0,
            max_entities=3
        )
        
        # Server takes 5 time units per entity
        server = ResourcePool(
            sim, "server",
            capacity=1,
            service_time_dist=lambda: 5.0
        )
        server.connect(on_complete)
        
        # Connect generator to server
        gen.connect(server.arrive)
        
        # Initialize
        gen.initialize()
        server.initialize()
        
        sim.run()
        
        # Entity 1: arrives at 2, completes at 7
        # Entity 2: arrives at 4, starts at 7, completes at 12
        # Entity 3: arrives at 6, starts at 12, completes at 17
        assert len(completed) == 3
        # Check completion times (entity IDs may vary due to shared counter)
        assert completed[0][1] == 7.0
        assert completed[1][1] == 12.0
        assert completed[2][1] == 17.0
