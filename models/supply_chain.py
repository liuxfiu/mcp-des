"""
Supply Chain Resilience Model

Simulates supply chain networks with:
- Multiple suppliers with varying reliability
- Inventory management at each node
- Demand fluctuations and disruption events
- Alternative routing when failures occur
"""

import simulus
from random import expovariate, gauss, seed, random, choice
from typing import Dict, Any, List
from dataclasses import dataclass
from enum import Enum


class NodeType(Enum):
    SUPPLIER = "supplier"
    MANUFACTURER = "manufacturer"
    DISTRIBUTOR = "distributor"
    RETAILER = "retailer"


class NodeStatus(Enum):
    OPERATIONAL = "operational"
    DISRUPTED = "disrupted"
    RECOVERING = "recovering"


@dataclass
class SupplyNode:
    """Represents a node in the supply chain"""
    id: str
    node_type: NodeType
    capacity: int
    inventory: float
    reorder_point: float
    reorder_quantity: float
    processing_time_mean: float
    disruption_prob: float
    recovery_time_mean: float


@dataclass
class SupplyOrder:
    """Represents an order moving through the supply chain"""
    id: int
    quantity: float
    creation_time: float
    current_node: str
    destination: str
    status: str = "pending"


class SupplyChainResilience:
    """
    Simulates a supply chain network with resilience features.
    
    Models multiple tiers (suppliers, manufacturers, distributors, retailers),
    inventory management, demand fluctuations, disruption events, and
    alternative routing strategies.
    """
    
    DESCRIPTION = """
    Simulates a multi-tier supply chain network with inventory management,
    supplier disruptions, and alternative routing. Models demand fluctuations,
    stockouts, and resilience metrics.
    """
    
    PARAMETERS = {
        "simulation_time": {"type": "float", "default": 1000, "description": "Simulation duration"},
        "demand_rate": {"type": "float", "default": 5, "description": "Customer demand rate"},
        "demand_mean": {"type": "float", "default": 10, "description": "Mean demand quantity"},
        "nodes": {"type": "list", "description": "Supply chain node configurations"},
        "links": {"type": "list", "description": "Node connections"},
        "seed": {"type": "int", "default": 42, "description": "Random seed"}
    }
    
    EXAMPLE = {
        "simulation_time": 1000,
        "demand_rate": 5,
        "demand_mean": 10,
        "nodes": [
            {"id": "supplier_1", "type": "supplier", "capacity": 100, "inventory": 500, "reorder_point": 100, "reorder_quantity": 300, "processing_time_mean": 2, "disruption_prob": 0.001, "recovery_time_mean": 50},
            {"id": "supplier_2", "type": "supplier", "capacity": 80, "inventory": 400, "reorder_point": 80, "reorder_quantity": 250, "processing_time_mean": 3, "disruption_prob": 0.002, "recovery_time_mean": 40},
            {"id": "factory", "type": "manufacturer", "capacity": 50, "inventory": 200, "reorder_point": 50, "reorder_quantity": 150, "processing_time_mean": 5, "disruption_prob": 0.0005, "recovery_time_mean": 30},
            {"id": "warehouse", "type": "distributor", "capacity": 200, "inventory": 300, "reorder_point": 60, "reorder_quantity": 200, "processing_time_mean": 1, "disruption_prob": 0.0003, "recovery_time_mean": 20},
            {"id": "store", "type": "retailer", "capacity": 50, "inventory": 100, "reorder_point": 20, "reorder_quantity": 80, "processing_time_mean": 0.5, "disruption_prob": 0.0001, "recovery_time_mean": 10}
        ],
        "links": [
            {"from": "supplier_1", "to": "factory"},
            {"from": "supplier_2", "to": "factory"},
            {"from": "factory", "to": "warehouse"},
            {"from": "warehouse", "to": "store"}
        ],
        "seed": 42
    }
    
    def __init__(self, parameters: Dict[str, Any], trace_collector, simulation_id: str):
        self.params = parameters
        self.trace = trace_collector
        self.sim_id = simulation_id
        
        # Set random seed
        seed(self.params.get("seed", 42))
        
        # Initialize simulator
        self.sim = simulus.simulator()
        
        # Parse node configs
        default_nodes = [
            {"id": "supplier", "type": "supplier", "capacity": 100, "inventory": 500, "reorder_point": 100, "reorder_quantity": 300, "processing_time_mean": 2, "disruption_prob": 0.001, "recovery_time_mean": 50},
            {"id": "factory", "type": "manufacturer", "capacity": 50, "inventory": 200, "reorder_point": 50, "reorder_quantity": 150, "processing_time_mean": 5, "disruption_prob": 0.0005, "recovery_time_mean": 30},
            {"id": "warehouse", "type": "distributor", "capacity": 200, "inventory": 300, "reorder_point": 60, "reorder_quantity": 200, "processing_time_mean": 1, "disruption_prob": 0.0003, "recovery_time_mean": 20},
            {"id": "retailer", "type": "retailer", "capacity": 50, "inventory": 100, "reorder_point": 20, "reorder_quantity": 80, "processing_time_mean": 0.5, "disruption_prob": 0.0001, "recovery_time_mean": 10}
        ]
        
        node_configs = self.params.get("nodes", default_nodes)
        
        # Create nodes
        self.nodes = {}
        for cfg in node_configs:
            node = SupplyNode(
                id=cfg["id"],
                node_type=NodeType(cfg.get("type", "supplier")),
                capacity=cfg.get("capacity", 100),
                inventory=cfg.get("inventory", 200),
                reorder_point=cfg.get("reorder_point", 50),
                reorder_quantity=cfg.get("reorder_quantity", 150),
                processing_time_mean=cfg.get("processing_time_mean", 2),
                disruption_prob=cfg.get("disruption_prob", 0.001),
                recovery_time_mean=cfg.get("recovery_time_mean", 50)
            )
            
            self.nodes[node.id] = {
                "config": node,
                "status": NodeStatus.OPERATIONAL,
                "resource": self.sim.resource(capacity=node.capacity),
                "inventory_store": self.sim.store(capacity=10000),
                "orders_queue": self.sim.store(capacity=10000),
                "total_processed": 0,
                "total_demand": 0,
                "stockouts": 0,
                "disruptions": 0,
                "downtime": 0,
                "last_disruption": 0
            }
            
            # Initialize inventory - will be done in init process
            self.nodes[node.id]["initial_inventory"] = int(node.inventory)
        
        # Parse links - auto-generate if not provided
        default_links = []
        node_ids = list(self.nodes.keys())
        if len(node_ids) >= 2:
            # Create simple linear chain through all nodes
            for i in range(len(node_ids) - 1):
                default_links.append({"from": node_ids[i], "to": node_ids[i+1]})
        
        self.links = self.params.get("links", default_links)
        
        # Build adjacency list
        self.adjacency = {}
        for link in self.links:
            from_node = link["from"]
            to_node = link["to"]
            if from_node not in self.adjacency:
                self.adjacency[from_node] = []
            self.adjacency[from_node].append(to_node)
        
        # Metrics
        self.metrics = {
            "total_demand": 0,
            "fulfilled_demand": 0,
            "unfulfilled_demand": 0,
            "total_orders": 0,
            "completed_orders": 0,
            "lead_times": [],
            "inventory_levels": {node_id: [] for node_id in self.nodes},
            "stockout_events": []
        }
        
        self.order_counter = 0
        
    def init_inventory(self):
        """Initialize inventory levels"""
        for node_id, node_data in self.nodes.items():
            for _ in range(node_data["initial_inventory"]):
                node_data["inventory_store"].put(obj={"type": "inventory"})
    
    def run(self) -> Dict[str, Any]:
        """Run the simulation"""
        
        # Initialize inventory
        self.sim.process(self.init_inventory)
        
        # Start demand generator at retailers
        for node_id, node_data in self.nodes.items():
            if node_data["config"].node_type == NodeType.RETAILER:
                self.sim.process(self.demand_generator, node_id)
        
        # Start order processors at each node
        for node_id in self.nodes:
            self.sim.process(self.order_processor, node_id)
            self.sim.process(self.inventory_monitor, node_id)
            self.sim.process(self.disruption_monitor, node_id)
        
        # Run simulation
        sim_time = self.params.get("simulation_time", 1000)
        self.sim.run(sim_time)
        
        return self._compute_metrics(sim_time)
    
    def demand_generator(self, retailer_id):
        """Generate customer demand at retailers"""
        demand_rate = self.params.get("demand_rate", 5)
        demand_mean = self.params.get("demand_mean", 10)
        
        while True:
            inter_arrival = expovariate(demand_rate)
            self.sim.sleep(inter_arrival)
            
            quantity = max(1, int(gauss(demand_mean, demand_mean * 0.2)))
            
            self.order_counter += 1
            order = SupplyOrder(
                id=self.order_counter,
                quantity=quantity,
                creation_time=self.sim.now,
                current_node=retailer_id,
                destination="customer"
            )
            
            self.metrics["total_demand"] += quantity
            self.nodes[retailer_id]["total_demand"] += quantity
            
            # Check inventory
            inventory_level = self.nodes[retailer_id]["inventory_store"].level
            
            if inventory_level >= quantity:
                # Fulfill from inventory
                for _ in range(quantity):
                    self.nodes[retailer_id]["inventory_store"].get()
                
                self.metrics["fulfilled_demand"] += quantity
                
                self.trace.log_event(self.sim_id, "demand_fulfilled", self.sim.now, {
                    "retailer": retailer_id,
                    "quantity": quantity,
                    "inventory_remaining": inventory_level - quantity
                })
            else:
                # Stockout - partial or full
                available = inventory_level
                for _ in range(available):
                    self.nodes[retailer_id]["inventory_store"].get()
                
                unfulfilled = quantity - available
                self.metrics["unfulfilled_demand"] += unfulfilled
                self.nodes[retailer_id]["stockouts"] += 1
                self.metrics["stockout_events"].append({
                    "time": self.sim.now,
                    "node": retailer_id,
                    "demand": quantity,
                    "unfulfilled": unfulfilled
                })
                
                self.trace.log_event(self.sim_id, "stockout", self.sim.now, {
                    "retailer": retailer_id,
                    "demand": quantity,
                    "fulfilled": available,
                    "unfulfilled": unfulfilled
                })
                
                # Create replenishment order
                self.nodes[retailer_id]["orders_queue"].put(obj=order)
    
    def order_processor(self, node_id):
        """Process orders at a node"""
        node_data = self.nodes[node_id]
        config = node_data["config"]
        
        while True:
            # Wait for order
            order = node_data["orders_queue"].get()
            
            # Check if node is operational
            if node_data["status"] != NodeStatus.OPERATIONAL:
                # Re-queue for later
                self.sim.sleep(1)
                node_data["orders_queue"].put(obj=order)
                continue
            
            # Acquire processing resource
            node_data["resource"].acquire()
            
            start_time = self.sim.now
            
            # Processing time
            proc_time = max(0.1, gauss(config.processing_time_mean, config.processing_time_mean * 0.2))
            self.sim.sleep(proc_time)
            
            # Check inventory for order fulfillment
            required = order.quantity
            inventory_level = node_data["inventory_store"].level
            
            if inventory_level >= required:
                # Fulfill order
                for _ in range(int(required)):
                    node_data["inventory_store"].get()
                
                node_data["total_processed"] += required
                
                # Route to next node or complete
                if order.destination == "customer":
                    # Order complete
                    lead_time = self.sim.now - order.creation_time
                    self.metrics["lead_times"].append(lead_time)
                    self.metrics["completed_orders"] += 1
                    
                    self.trace.log_event(self.sim_id, "order_completed", self.sim.now, {
                        "order_id": order.id,
                        "lead_time": lead_time
                    })
                else:
                    # Forward to next node
                    next_nodes = self.adjacency.get(node_id, [])
                    if next_nodes:
                        next_node = choice(next_nodes)
                        order.current_node = next_node
                        self.nodes[next_node]["orders_queue"].put(obj=order)
            else:
                # Can't fulfill - backorder
                node_data["stockouts"] += 1
                self.sim.sleep(5)  # Retry delay
                node_data["orders_queue"].put(obj=order)
            
            node_data["resource"].release()
    
    def inventory_monitor(self, node_id):
        """Monitor inventory levels and trigger reorders"""
        node_data = self.nodes[node_id]
        config = node_data["config"]
        
        while True:
            self.sim.sleep(5)  # Check every 5 time units
            
            inventory_level = node_data["inventory_store"].level
            self.metrics["inventory_levels"][node_id].append({
                "time": self.sim.now,
                "level": inventory_level
            })
            
            # Check if reorder needed
            if inventory_level < config.reorder_point:
                # Find suppliers
                suppliers = [n for n, d in self.nodes.items() if d["config"].node_type == NodeType.SUPPLIER]
                
                if suppliers and node_id not in suppliers:
                    # Create replenishment order from supplier
                    supplier = choice(suppliers)
                    
                    self.order_counter += 1
                    order = SupplyOrder(
                        id=self.order_counter,
                        quantity=config.reorder_quantity,
                        creation_time=self.sim.now,
                        current_node=supplier,
                        destination=node_id
                    )
                    
                    self.nodes[supplier]["orders_queue"].put(obj=order)
                    self.metrics["total_orders"] += 1
                    
                    self.trace.log_event(self.sim_id, "reorder_triggered", self.sim.now, {
                        "node": node_id,
                        "supplier": supplier,
                        "quantity": config.reorder_quantity,
                        "inventory_level": inventory_level
                    })
    
    def disruption_monitor(self, node_id):
        """Monitor and handle node disruptions"""
        node_data = self.nodes[node_id]
        config = node_data["config"]
        
        while True:
            self.sim.sleep(10)  # Check every 10 time units
            
            # Check for disruption
            if node_data["status"] == NodeStatus.OPERATIONAL:
                if random() < config.disruption_prob * 10:  # Scale for time interval
                    # Disruption occurs
                    node_data["status"] = NodeStatus.DISRUPTED
                    node_data["disruptions"] += 1
                    node_data["last_disruption"] = self.sim.now
                    
                    self.trace.log_event(self.sim_id, "node_disrupted", self.sim.now, {
                        "node": node_id,
                        "disruption_count": node_data["disruptions"]
                    })
                    
                    # Schedule recovery
                    recovery_time = max(1, gauss(config.recovery_time_mean, config.recovery_time_mean * 0.3))
                    self.sim.process(self.node_recovery, node_id, recovery_time)
    
    def node_recovery(self, node_id, recovery_time):
        """Recover a disrupted node"""
        self.sim.sleep(recovery_time)
        
        node_data = self.nodes[node_id]
        node_data["status"] = NodeStatus.OPERATIONAL
        node_data["downtime"] += recovery_time
        
        self.trace.log_event(self.sim_id, "node_recovered", self.sim.now, {
            "node": node_id,
            "recovery_time": recovery_time
        })
    
    def _compute_metrics(self, sim_time: float) -> Dict[str, Any]:
        """Compute final simulation metrics"""
        
        lead_times = self.metrics["lead_times"]
        
        # Node metrics
        node_metrics = []
        for node_id, node_data in self.nodes.items():
            config = node_data["config"]
            
            # Calculate average inventory
            inv_data = self.metrics["inventory_levels"][node_id]
            avg_inventory = sum(d["level"] for d in inv_data) / max(1, len(inv_data))
            
            node_metrics.append({
                "id": node_id,
                "type": config.node_type.value,
                "total_processed": node_data["total_processed"],
                "total_demand": node_data["total_demand"],
                "stockouts": node_data["stockouts"],
                "disruptions": node_data["disruptions"],
                "downtime": round(node_data["downtime"], 2),
                "avg_inventory": round(avg_inventory, 2),
                "availability": round((sim_time - node_data["downtime"]) / sim_time, 4)
            })
        
        return {
            "metrics": {
                "total_demand": self.metrics["total_demand"],
                "fulfilled_demand": self.metrics["fulfilled_demand"],
                "unfulfilled_demand": self.metrics["unfulfilled_demand"],
                "fill_rate": round(self.metrics["fulfilled_demand"] / max(1, self.metrics["total_demand"]), 4),
                "stockout_rate": round(len(self.metrics["stockout_events"]) / max(1, self.metrics["total_demand"]), 4),
                "total_orders": self.metrics["total_orders"],
                "completed_orders": self.metrics["completed_orders"],
                "order_completion_rate": round(self.metrics["completed_orders"] / max(1, self.metrics["total_orders"]), 4),
                "avg_lead_time": round(sum(lead_times) / len(lead_times), 4) if lead_times else 0,
                "total_disruptions": sum(n["disruptions"] for n in self.nodes.values()),
                "total_downtime": round(sum(n["downtime"] for n in self.nodes.values()), 2),
                "node_metrics": node_metrics
            },
            "raw_data": {
                "stockout_events": self.metrics["stockout_events"][:50],
                "lead_times": lead_times[:100]
            }
        }
