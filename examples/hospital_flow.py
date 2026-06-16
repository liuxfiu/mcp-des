"""
Hospital Flow Example: ED → OR → Pharmacy

This example demonstrates a complete hospital patient flow:
1. Emergency Department (ED): M/M/c queue treating incoming patients
2. Operating Room (OR): Assembly station performing surgery
3. Pharmacy: Inventory system dispensing medications

Entities (patients) flow through all three departments with state preservation.
"""

import simulus
from mcp_des.primitives import Entity, EntityGenerator, ResourcePool, QueueDiscipline, Bridge
from mcp_des.composites import MMcQueue, AssemblyStation, InventorySystem
import random


def create_patient_factory():
    """Create a factory for generating patient entities with attributes."""
    patient_id = 0
    
    def factory(entity_id, creation_time):
        nonlocal patient_id
        patient_id += 1
        
        entity = Entity(entity_id, creation_time)
        entity.attributes["patient_id"] = f"P{patient_id:04d}"
        entity.attributes["severity"] = random.choice(["low", "normal", "high", "critical"])
        entity.attributes["age"] = random.randint(18, 85)
        entity.attributes["insurance"] = random.choice(["private", "medicare", "medicaid", "none"])
        entity.attributes["arrival_time"] = creation_time
        
        # Track total system time
        entity.attributes["system_start"] = creation_time
        
        return entity
    
    return factory


def run_hospital_simulation(simulation_time=480, seed_value=42):
    """
    Run the hospital simulation.
    
    Args:
        simulation_time: Total simulation time (default 480 = 8 hours)
        seed_value: Random seed for reproducibility
    
    Returns:
        Dictionary with simulation results and metrics
    """
    random.seed(seed_value)
    sim = simulus.simulator()
    
    print(f"Starting Hospital Simulation (Time: {simulation_time} minutes)")
    print("=" * 60)
    
    # =========================================================================
    # Department 1: Emergency Department (ED)
    # =========================================================================
    # ED operates in minutes
    # - Patient arrival: every 10 minutes on average
    # - Treatment time: 15-30 minutes depending on severity
    
    print("Setting up Emergency Department...")
    
    ed_arrival_rate = 1.0 / 10.0  # 1 patient per 10 minutes
    ed_service_rate = 1.0 / 20.0  # 20 minutes average treatment
    
    ed = MMcQueue(
        sim, "ed",
        arrival_rate=ed_arrival_rate,
        service_rate=ed_service_rate,
        c=5,  # 5 doctors
        max_entities=100,
        use_output_port=True  # Output to OR
    )
    
    # Override entity factory to create patients with attributes
    ed.generator.entity_factory = create_patient_factory()
    
    # =========================================================================
    # Department 2: Operating Room (OR)
    # =========================================================================
    # OR operates in hours (but we use minutes for consistency)
    # - Surgery time: 1-3 hours
    # - 2 operating rooms
    
    print("Setting up Operating Room...")
    
    def surgery_time():
        # Surgery takes 60-180 minutes (1-3 hours)
        return random.uniform(60, 180)
    
    or_station = AssemblyStation(
        sim, "or",
        num_inputs=1,
        components_per_assembly=[1],
        assembly_time_dist=surgery_time,
        resource_capacity=2,  # 2 ORs
        use_single_input_port=True,  # Read from ED
        use_output_port=True  # Output to Pharmacy
    )
    
    # =========================================================================
    # Department 3: Pharmacy
    # =========================================================================
    # Pharmacy dispenses medications
    # - Inventory managed with (s, S) policy
    # - Each patient needs 1-3 medication units
    
    print("Setting up Pharmacy...")
    
    def demand_size():
        return random.randint(1, 3)
    
    pharmacy = InventorySystem(
        sim, "pharmacy",
        initial_level=200,
        reorder_point=50,
        order_up_to=200,
        lead_time_dist=lambda: random.uniform(30, 60),  # 30-60 min restock
        demand_inter_arrival=lambda: 1.0,  # Not used with input port
        demand_size_dist=demand_size,
        use_input_port=True,  # Read from OR
        use_output_port=False  # Final destination
    )
    
    # =========================================================================
    # Data Flow Bridges
    # =========================================================================
    print("Setting up data flow bridges...")
    
    # Bridge 1: ED -> OR
    bridge_ed_or = Bridge(sim, "ed_to_or")
    ed.output_port.connect(bridge_ed_or)
    or_station.input_port.connect(bridge_ed_or)
    
    # Bridge 2: OR -> Pharmacy
    bridge_or_pharmacy = Bridge(sim, "or_to_pharmacy")
    or_station.output_port.connect(bridge_or_pharmacy)
    pharmacy.input_port.connect(bridge_or_pharmacy)
    
    # Track discharged patients
    discharged_patients = []
    
    def on_patient_discharged(entity):
        """Callback when patient completes pharmacy."""
        total_time = sim.now - entity.attributes["system_start"]
        entity.attributes["total_length_of_stay"] = total_time
        entity.attributes["discharge_time"] = sim.now
        discharged_patients.append(entity)
    
    pharmacy.set_dispose_callback(on_patient_discharged)
    
    # =========================================================================
    # Initialize and Run
    # =========================================================================
    print("Initializing simulation...")
    ed.initialize()
    or_station.initialize()
    
    print(f"Running simulation for {simulation_time} minutes...")
    print("-" * 60)
    
    sim.run(until=simulation_time)
    
    # =========================================================================
    # Collect Results
    # =========================================================================
    print("\n" + "=" * 60)
    print("SIMULATION RESULTS")
    print("=" * 60)
    
    # ED Stats
    ed_stats = ed.get_stats()
    print("\n--- Emergency Department ---")
    print(f"Patients generated: {ed_stats['generator']['entities_generated']}")
    print(f"Patients completed: {ed_stats['completed_count']}")
    print(f"Average wait time: {ed_stats['server']['avg_wait_time']:.2f} minutes")
    print(f"Average queue length: {ed_stats['server']['avg_queue_length']:.2f}")
    
    # Theoretical metrics
    if "theoretical" in ed_stats:
        theory = ed_stats["theoretical"]
        if theory.get("stability"):
            print(f"Theoretical avg wait: {theory['Wq']:.2f} minutes")
            print(f"Server utilization (rho): {theory['rho']:.2f}")
    
    # OR Stats
    or_stats = or_station.get_stats()
    print("\n--- Operating Room ---")
    print(f"Surgeries completed: {or_stats['assemblies_completed']}")
    print(f"Components arrived: {or_stats['components_arrived']}")
    
    # Bridge Stats
    print("\n--- Data Flow Bridges ---")
    print(f"ED->OR bridge entities: {bridge_ed_or.entities_passed}")
    print(f"OR->Pharmacy bridge entities: {bridge_or_pharmacy.entities_passed}")
    
    # Pharmacy Stats
    pharmacy_stats = pharmacy.get_stats()
    print("\n--- Pharmacy ---")
    print(f"Prescriptions fulfilled: {pharmacy_stats['fulfilled_entities']}")
    print(f"Stockouts: {pharmacy_stats['stockouts']}")
    print(f"Unmet demand: {pharmacy_stats['unmet_demand']}")
    print(f"Current inventory: {pharmacy.store.level}")
    print(f"Orders placed: {pharmacy_stats['orders_placed']}")
    
    # System-level metrics
    print("\n--- System-Level Metrics ---")
    print(f"Total patients discharged: {len(discharged_patients)}")
    
    if discharged_patients:
        total_times = [
            e.attributes["total_length_of_stay"]
            for e in discharged_patients
        ]
        avg_length_of_stay = sum(total_times) / len(total_times)
        min_los = min(total_times)
        max_los = max(total_times)
        
        print(f"Average length of stay: {avg_length_of_stay:.2f} minutes ({avg_length_of_stay/60:.2f} hours)")
        print(f"Min length of stay: {min_los:.2f} minutes ({min_los/60:.2f} hours)")
        print(f"Max length of stay: {max_los:.2f} minutes ({max_los/60:.2f} hours)")
        
        # Severity breakdown
        severity_counts = {}
        for e in discharged_patients:
            sev = e.attributes.get("severity", "unknown")
            severity_counts[sev] = severity_counts.get(sev, 0) + 1
        
        print("\nDischarged by severity:")
        for sev, count in sorted(severity_counts.items()):
            print(f"  {sev}: {count}")
    
    # Sample patient journeys
    print("\n--- Sample Patient Journeys ---")
    for i, patient in enumerate(discharged_patients[:3]):
        print(f"\nPatient {patient.attributes['patient_id']}:")
        print(f"  Severity: {patient.attributes['severity']}")
        print(f"  Age: {patient.attributes['age']}")
        print(f"  Total time: {patient.attributes['total_length_of_stay']:.2f} minutes")
        print("  Journey:")
        for event in patient.history:
            print(f"    {event[1]:.2f}: {event[0]}")
    
    # Return comprehensive results
    return {
        "simulation_time": simulation_time,
        "ed": {
            "patients_generated": ed_stats['generator']['entities_generated'],
            "patients_completed": ed_stats['completed_count'],
            "avg_wait_time": ed_stats['server']['avg_wait_time'],
            "avg_queue_length": ed_stats['server']['avg_queue_length'],
        },
        "or": {
            "surgeries_completed": or_stats['assemblies_completed'],
        },
        "pharmacy": {
            "prescriptions_fulfilled": pharmacy_stats['fulfilled_entities'],
            "stockouts": pharmacy_stats['stockouts'],
            "final_inventory": pharmacy.store.level,
        },
        "system": {
            "total_discharged": len(discharged_patients),
            "avg_length_of_stay": sum(e.attributes["total_length_of_stay"] for e in discharged_patients) / len(discharged_patients) if discharged_patients else 0,
            "bridge_ed_or_entities": bridge_ed_or.entities_passed,
            "bridge_or_pharmacy_entities": bridge_or_pharmacy.entities_passed,
        },
        "discharged_patients": [
            {
                "id": e.attributes["patient_id"],
                "severity": e.attributes["severity"],
                "total_time": e.attributes["total_length_of_stay"],
                "history": [(h[0], h[1]) for h in e.history]
            }
            for e in discharged_patients[:10]  # First 10 for brevity
        ]
    }


def run_sensitivity_analysis():
    """Run sensitivity analysis on ED capacity."""
    print("\n" + "=" * 60)
    print("SENSITIVITY ANALYSIS: ED Capacity")
    print("=" * 60)
    
    results = []
    
    for num_doctors in [3, 5, 7, 10]:
        print(f"\nTesting with {num_doctors} doctors...")
        
        # Quick simulation
        result = run_hospital_simulation(simulation_time=240, seed_value=42)
        
        # Note: In a real sensitivity analysis, we'd modify the actual
        # ED capacity. For this example, we just show the structure.
        
        results.append({
            "doctors": num_doctors,
            "discharged": result["system"]["total_discharged"],
            "avg_los": result["system"]["avg_length_of_stay"]
        })
    
    print("\n--- Sensitivity Results ---")
    print("Doctors | Discharged | Avg Length of Stay")
    print("-" * 45)
    for r in results:
        print(f"{r['doctors']:7d} | {r['discharged']:10d} | {r['avg_los']:17.2f}")


if __name__ == "__main__":
    # Run main simulation
    results = run_hospital_simulation(simulation_time=480, seed_value=42)
    
    # Optionally run sensitivity analysis
    # run_sensitivity_analysis()
    
    print("\n" + "=" * 60)
    print("Simulation complete!")
    print("=" * 60)
