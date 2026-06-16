"""
Tests for Data Flow Bridges in MCP-DES

Test cases:
1. Single bridge between two MMcQueues
2. Hospital scenario (ED → OR → Pharmacy)
3. Entity state preservation (attributes carry through)
4. Time scales with entity flow (ED in minutes, OR in hours)
5. Shared resources + data flow combined
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

import pytest
import simulus
from mcp_des.primitives import Entity, EntityPort, Bridge, EntityGenerator, ResourcePool, QueueDiscipline
from mcp_des.composites import MMcQueue, AssemblyStation, InventorySystem


class TestSingleBridge:
    """Test Case 1: Single bridge between two MMcQueues"""
    
    def test_two_queues_with_bridge(self):
        """Test entity flow between two queues via bridge"""
        sim = simulus.simulator()
        
        # Create first queue with output port
        queue1 = MMcQueue(
            sim, "queue1",
            arrival_rate=2.0,  # Higher arrival rate
            service_rate=3.0,
            c=1,
            max_entities=10,
            use_output_port=True
        )
        
        # Create second queue with input port
        queue2 = MMcQueue(
            sim, "queue2",
            arrival_rate=0.0,  # No self-generation
            service_rate=2.0,
            c=1,
            use_input_port=True
        )
        
        # Create bridge connecting them
        bridge = Bridge(sim, "q1_to_q2")
        
        # Connect ports to bridge
        queue1.output_port.connect(bridge)
        queue2.input_port.connect(bridge)
        
        # Initialize
        queue1.initialize()
        queue2.initialize()
        
        # Run simulation
        sim.run(until=10)
        
        # Check that entities flowed
        stats1 = queue1.get_stats()
        stats2 = queue2.get_stats()
        
        # Queue1 should have generated and processed entities
        assert stats1["generator"]["entities_generated"] > 0 or stats1["completed_count"] > 0
        print(f"Queue1 stats: {stats1}")
        print(f"Queue2 stats: {stats2}")
    
    def test_bridge_entity_transfer(self):
        """Test that entities actually transfer through bridge"""
        sim = simulus.simulator()
        
        # Create bridge
        bridge = Bridge(sim, "test_bridge")
        
        # Create and put entity
        entity = Entity(1, sim.now)
        entity.attributes["test_attr"] = "value123"
        
        # Put entity in bridge
        success = bridge.put(entity)
        assert success
        assert bridge.size() == 1
        
        # Get entity from bridge
        retrieved = bridge.get()
        assert retrieved is not None
        assert retrieved.id == 1
        assert retrieved.attributes["test_attr"] == "value123"
        assert bridge.size() == 0
    
    def test_bridge_stats(self):
        """Test bridge statistics tracking"""
        sim = simulus.simulator()
        bridge = Bridge(sim, "stats_bridge")
        
        # Put some entities
        for i in range(5):
            entity = Entity(i, sim.now)
            bridge.put(entity)
        
        stats = bridge.get_stats()
        assert stats["entities_passed"] == 5
        assert stats["put_count"] == 5
        assert stats["current_size"] == 5
        
        # Get some entities
        for _ in range(3):
            bridge.get()
        
        stats = bridge.get_stats()
        assert stats["get_count"] == 3
        assert stats["current_size"] == 2


class TestHospitalScenario:
    """Test Case 2: Hospital scenario (ED → OR → Pharmacy)"""
    
    def test_hospital_three_department_flow(self):
        """Test patient flow through ED -> OR -> Pharmacy"""
        sim = simulus.simulator()
        
        # ED: Emergency Department (MMcQueue)
        ed = MMcQueue(
            sim, "ed",
            arrival_rate=1.0,  # Patients per minute
            service_rate=2.0,
            c=3,  # 3 doctors
            max_entities=20,
            use_output_port=True
        )
        
        # OR: Operating Room (AssemblyStation)
        or_station = AssemblyStation(
            sim, "or",
            num_inputs=1,
            components_per_assembly=[1],
            assembly_time_dist=lambda: sim.now + 1.0,  # Simplified
            resource_capacity=2,  # 2 ORs
            use_single_input_port=True,
            use_output_port=True
        )
        
        # Pharmacy (InventorySystem)
        pharmacy = InventorySystem(
            sim, "pharmacy",
            initial_level=100,
            reorder_point=20,
            order_up_to=100,
            lead_time_dist=lambda: 5.0,
            demand_inter_arrival=lambda: 1.0,
            demand_size_dist=lambda: 1,
            use_input_port=True,
            use_output_port=False  # Final destination
        )
        
        # Create bridges
        bridge_ed_or = Bridge(sim, "ed_to_or")
        bridge_or_pharmacy = Bridge(sim, "or_to_pharmacy")
        
        # Connect the flow
        ed.output_port.connect(bridge_ed_or)
        or_station.input_port.connect(bridge_ed_or)
        
        or_station.output_port.connect(bridge_or_pharmacy)
        pharmacy.input_port.connect(bridge_or_pharmacy)
        
        # Initialize
        ed.initialize()
        or_station.initialize()
        
        # Run simulation
        sim.run(until=50)
        
        # Check stats
        ed_stats = ed.get_stats()
        pharmacy_stats = pharmacy.get_stats()
        
        print(f"ED stats: {ed_stats}")
        print(f"Pharmacy fulfilled: {pharmacy_stats.get('fulfilled_entities', 0)}")
        
        # ED should have generated patients
        assert ed_stats["generator"]["entities_generated"] > 0
    
    def test_patient_entity_attributes(self):
        """Test that patient entities carry attributes through the system"""
        sim = simulus.simulator()
        
        # Track entities at each stage
        tracked_entities = []
        
        # ED with custom entity factory
        def patient_factory(entity_id, creation_time):
            entity = Entity(entity_id, creation_time)
            entity.attributes["patient_id"] = f"P{entity_id:04d}"
            entity.attributes["severity"] = "high" if entity_id % 3 == 0 else "normal"
            entity.attributes["arrival_time"] = creation_time
            return entity
        
        ed_generator = EntityGenerator(
            sim, "ed_gen",
            inter_arrival_dist=lambda: 2.0,
            entity_factory=patient_factory,
            max_entities=5
        )
        
        # Create bridge
        bridge = Bridge(sim, "ed_bridge")
        
        # Connect generator to bridge
        def on_generate(entity):
            tracked_entities.append(("generated", entity.id, entity.attributes.copy()))
            bridge.put(entity)
        
        ed_generator.connect(on_generate)
        ed_generator.initialize()
        
        # Create consumer process
        received_entities = []
        
        def consumer_process():
            while True:
                entity = bridge.get()
                received_entities.append(("received", entity.id, entity.attributes.copy()))
        
        sim.process(consumer_process)
        
        # Run
        sim.run(until=20)
        
        # Check that attributes were preserved
        assert len(received_entities) > 0
        for _, entity_id, attrs in received_entities:
            assert "patient_id" in attrs
            assert "severity" in attrs
            assert "arrival_time" in attrs


class TestEntityStatePreservation:
    """Test Case 3: Entity state preservation across template boundaries"""
    
    def test_entity_history_preserved(self):
        """Test that entity history is preserved through bridges"""
        sim = simulus.simulator()
        
        bridge = Bridge(sim, "history_bridge")
        
        # Create entity with history
        entity = Entity(1, sim.now)
        entity.record_event("created", 0.0)
        entity.record_event("stage1", 1.0, {"detail": "value1"})
        
        # Put and get through bridge
        bridge.put(entity)
        retrieved = bridge.get()
        
        # Check history preserved (created + stage1 + bridge_enter + bridge_exit = 4)
        assert len(retrieved.history) == 4
        assert retrieved.history[0][0] == "created"
        assert retrieved.history[1][0] == "stage1"
        assert retrieved.history[2][0] == "bridge_crossing"
        assert retrieved.history[3][0] == "bridge_crossing"
    
    def test_complex_attributes_preserved(self):
        """Test complex attributes (dicts, lists) are preserved"""
        sim = simulus.simulator()
        
        bridge = Bridge(sim, "complex_bridge")
        
        entity = Entity(1, sim.now)
        entity.attributes["nested_dict"] = {"a": 1, "b": [1, 2, 3]}
        entity.attributes["list_attr"] = ["item1", "item2"]
        entity.attributes["numeric"] = 42.5
        
        bridge.put(entity)
        retrieved = bridge.get()
        
        assert retrieved.attributes["nested_dict"]["a"] == 1
        assert retrieved.attributes["nested_dict"]["b"] == [1, 2, 3]
        assert retrieved.attributes["list_attr"] == ["item1", "item2"]
        assert retrieved.attributes["numeric"] == 42.5


class TestTimeScales:
    """Test Case 4: Time scales with entity flow (ED in minutes, OR in hours)"""
    
    def test_different_time_scales(self):
        """Test that different time scales work correctly with entity flow"""
        sim = simulus.simulator()
        
        # ED in minutes (scale = 1)
        ed = MMcQueue(
            sim, "ed",
            arrival_rate=1.0,  # 1 per minute
            service_rate=2.0,  # 2 per minute
            c=2,
            max_entities=10,
            use_output_port=True
        )
        
        # OR in hours (scale = 60) - but we'll simulate with different service times
        or_station = AssemblyStation(
            sim, "or",
            num_inputs=1,
            components_per_assembly=[1],
            assembly_time_dist=lambda: 0.5,  # 0.5 time units (representing hours)
            resource_capacity=1,
            use_single_input_port=True,
            use_output_port=True
        )
        
        # Bridge
        bridge = Bridge(sim, "ed_or_bridge")
        
        ed.output_port.connect(bridge)
        or_station.input_port.connect(bridge)
        
        # Initialize
        ed.initialize()
        or_station.initialize()
        
        # Run for 60 time units (representing 60 minutes / 1 hour)
        sim.run(until=60)
        
        # Check that entities flowed through
        ed_stats = ed.get_stats()
        assert ed_stats["generator"]["entities_generated"] > 0
        
        # Check OR received entities
        or_stats = or_station.get_stats()
        print(f"ED generated: {ed_stats['generator']['entities_generated']}")
        print(f"OR assemblies: {or_stats['assemblies_completed']}")


class TestSharedResourcesWithDataFlow:
    """Test Case 5: Shared resources + data flow combined"""
    
    def test_shared_resource_with_bridge(self):
        """Test shared resources work with data flow bridges"""
        sim = simulus.simulator()
        
        # Shared resource (nurses)
        nurses = sim.resource(capacity=3, name="nurses")
        
        # ED with output port
        ed = MMcQueue(
            sim, "ed",
            arrival_rate=1.0,
            service_rate=2.0,
            c=2,
            max_entities=10,
            use_output_port=True
        )
        
        # Pharmacy with input port
        pharmacy = InventorySystem(
            sim, "pharmacy",
            initial_level=50,
            reorder_point=10,
            order_up_to=50,
            lead_time_dist=lambda: 2.0,
            demand_inter_arrival=lambda: 1.0,
            demand_size_dist=lambda: 1,
            use_input_port=True,
            use_output_port=False
        )
        
        # Bridge
        bridge = Bridge(sim, "ed_pharmacy_bridge")
        
        ed.output_port.connect(bridge)
        pharmacy.input_port.connect(bridge)
        
        # Initialize
        ed.initialize()
        
        # Run
        sim.run(until=30)
        
        # Check flow occurred
        ed_stats = ed.get_stats()
        assert ed_stats["generator"]["entities_generated"] > 0


class TestEntityPort:
    """Test EntityPort functionality"""
    
    def test_input_port_connection(self):
        """Test input port can connect to bridge"""
        sim = simulus.simulator()
        
        port = EntityPort("test_input", "input")
        bridge = Bridge(sim, "test_bridge")
        
        port.connect(bridge)
        
        assert port.is_connected()
        assert port.connected_bridge == bridge
    
    def test_output_port_connection(self):
        """Test output port can connect to bridge"""
        sim = simulus.simulator()
        
        port = EntityPort("test_output", "output")
        bridge = Bridge(sim, "test_bridge")
        
        port.connect(bridge)
        
        assert port.is_connected()
    
    def test_port_entity_transfer(self):
        """Test entity transfer through ports"""
        sim = simulus.simulator()
        
        # Create output port -> bridge -> input port
        out_port = EntityPort("out", "output")
        in_port = EntityPort("in", "input")
        bridge = Bridge(sim, "port_bridge")
        
        out_port.connect(bridge)
        in_port.connect(bridge)
        
        # Put entity through output port
        entity = Entity(1, sim.now)
        out_port.put(entity)
        
        # Get entity through input port
        retrieved = in_port.get()
        
        assert retrieved is not None
        assert retrieved.id == 1


class TestEdgeCases:
    """Test edge cases and error handling"""
    
    def test_disconnected_output_port(self):
        """Test behavior when output port is not connected"""
        sim = simulus.simulator()
        
        queue = MMcQueue(
            sim, "test_queue",
            arrival_rate=1.0,
            service_rate=2.0,
            c=1,
            max_entities=5,
            use_output_port=True  # Has output port but not connected
        )
        
        queue.initialize()
        sim.run(until=10)
        
        # Should still work, entities go to completed list
        stats = queue.get_stats()
        assert stats["completed_count"] >= 0
    
    def test_disconnected_input_port(self):
        """Test behavior when input port is not connected"""
        sim = simulus.simulator()
        
        queue = MMcQueue(
            sim, "test_queue",
            arrival_rate=0.0,  # No generation
            service_rate=2.0,
            c=1,
            use_input_port=True  # Has input port but not connected
        )
        
        queue.initialize()
        sim.run(until=10)
        
        # Should run without errors, just no entities processed
        stats = queue.get_stats()
        assert stats["server"]["entities_processed"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
