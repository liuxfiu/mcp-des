"""
MCP-DES Composites Library

Composite templates built from primitives for common simulation patterns.
Each composite is a validated configuration of primitives.
"""

from __future__ import annotations

import simulus
from typing import Callable, Dict, List, Optional, Any, Tuple
from dataclasses import dataclass
import math
import random

from .primitives import (
    Entity, EntityGenerator, ResourcePool, Store, 
    EventScheduler, QueueDiscipline
)


class Composite:
    """Base class for composite simulation components."""
    
    def __init__(self, sim, name: str):
        self.sim = sim
        self.name = name
        self.primitives: Dict[str, Any] = {}
        self._initialized = False
    
    def initialize(self):
        """Initialize all contained primitives."""
        for primitive in self.primitives.values():
            if hasattr(primitive, 'ensure_initialized'):
                primitive.ensure_initialized()
        self._initialized = True
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics from all primitives."""
        return {
            name: primitive.get_stats() 
            for name, primitive in self.primitives.items()
            if hasattr(primitive, 'get_stats')
        }


class GGcQueue(Composite):
    """
    G/G/c queueing system with support for arbitrary distributions.
    
    A generalized queue with c servers, configurable arrival and service distributions.
    Defaults to exponential (Markovian) distributions when not specified,
    maintaining backward compatibility with M/M/c behavior.
    
    Parameters:
        arrival_rate: Lambda (entities per unit time) - used when arrival_dist is None
        service_rate: Mu (services per unit time per server) - used when service_dist is None
        c: Number of servers
        max_entities: Optional limit on entities to process
        use_input_port: If True, read entities from input port instead of generating
        use_output_port: If True, write entities to output port instead of tracking locally
        arrival_dist: Arrival distribution spec (dict with 'type' and params) or None for exponential
        service_dist: Service distribution spec (dict with 'type' and params) or None for exponential
        
    Distribution types supported:
        - exponential: {'type': 'exponential', 'rate': <rate>} or {'type': 'exponential', 'mean': <mean>}
        - deterministic: {'type': 'deterministic', 'value': <value>}
        - uniform: {'type': 'uniform', 'low': <low>, 'high': <high>}
        - lognormal: {'type': 'lognormal', 'mu': <mu>, 'sigma': <sigma>} or {'type': 'lognormal', 'mean': <mean>, 'std': <std>}
        - triangular: {'type': 'triangular', 'low': <low>, 'mode': <mode>, 'high': <high>}
    """
    
    SUPPORTED_DISTRIBUTIONS = ['exponential', 'deterministic', 'uniform', 'lognormal', 'triangular']
    
    def __init__(
        self,
        sim,
        name: str,
        arrival_rate: Optional[float] = None,
        service_rate: Optional[float] = None,
        c: int = 1,
        max_entities: Optional[int] = None,
        use_input_port: bool = False,
        use_output_port: bool = False,
        arrival_dist: Optional[Dict[str, Any]] = None,
        service_dist: Optional[Dict[str, Any]] = None
    ):
        super().__init__(sim, name)
        
        # Store distribution specs
        self.arrival_dist_spec = arrival_dist
        self.service_dist_spec = service_dist
        self.c = c
        self.max_entities = max_entities
        self.use_input_port = use_input_port
        self.use_output_port = use_output_port
        
        # For backward compatibility: store rates if provided directly
        self.arrival_rate = arrival_rate
        self.service_rate = service_rate
        
        # Create service time distribution function
        service_time_func = self._create_distribution_function(
            service_dist, service_rate, 'service'
        )
        
        # Create server
        self.server = ResourcePool(
            sim, f"{name}_server", capacity=c, 
            service_time_dist=service_time_func,
            queue_discipline=QueueDiscipline.FIFO
        )
        
        self.primitives = {
            "server": self.server
        }
        
        # Set up input/output ports if needed
        self.input_port: Optional['EntityPort'] = None
        self.output_port: Optional['EntityPort'] = None
        
        if use_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
        
        if use_output_port:
            from .primitives import EntityPort
            self.output_port = EntityPort(f"{name}_output", "output")
        
        # Determine whether this queue has its own arrival source. A queue with
        # arrival_rate == 0 (and no arrival_dist) is fed externally — e.g. by an
        # upstream router/load balancer via server.arrive — so it has no internal
        # generator. Note: 0 is a valid "no internal arrivals" value, distinct
        # from None (unspecified).
        has_arrival_source = arrival_dist is not None or (
            arrival_rate is not None and arrival_rate > 0
        )

        # Create generator only if not using input port and there is an arrival source
        if not use_input_port and has_arrival_source:
            # Create inter-arrival distribution function
            inter_arrival_func = self._create_distribution_function(
                arrival_dist, arrival_rate, 'arrival'
            )

            self.generator = EntityGenerator(
                sim, f"{name}_generator", inter_arrival_func, max_entities=max_entities
            )
            self.generator.connect(self.server.arrive)
            self.primitives["generator"] = self.generator
        elif use_input_port:
            self.generator = None
            # Start input reader process
            sim.process(self._input_reader_process)
        else:
            # Externally fed via server.arrive (e.g. arrival_rate == 0)
            self.generator = None
        
        # Track completed entities
        self.completed_entities: List[Entity] = []
        self.server.connect(self._on_complete)
    
    def _create_distribution_function(self, dist_spec: Optional[Dict[str, Any]], 
                                      default_rate: Optional[float], 
                                      dist_type: str) -> Callable[[], float]:
        """
        Create a distribution function from specification.
        
        Args:
            dist_spec: Distribution specification dict with 'type' and parameters
            default_rate: Default rate to use if dist_spec is None (backward compatibility)
            dist_type: 'arrival' or 'service' for error messages
            
        Returns:
            Function that returns random samples from the distribution
        """
        # If no distribution spec, use exponential with default rate (backward compatibility)
        if dist_spec is None:
            if default_rate is None or default_rate <= 0:
                raise ValueError(f"Either {dist_type}_dist or {dist_type}_rate must be provided")
            return lambda: random.expovariate(default_rate)
        
        dist_type_name = dist_spec.get('type', 'exponential').lower()
        
        if dist_type_name == 'exponential':
            # Exponential: can use 'rate' or 'mean'
            if 'rate' in dist_spec:
                rate = dist_spec['rate']
                return lambda: random.expovariate(rate)
            elif 'mean' in dist_spec:
                mean = dist_spec['mean']
                if mean <= 0:
                    raise ValueError(f"Exponential mean must be positive, got {mean}")
                return lambda: random.expovariate(1.0 / mean)
            else:
                raise ValueError("Exponential distribution requires 'rate' or 'mean' parameter")
        
        elif dist_type_name == 'deterministic':
            # Deterministic: constant value
            if 'value' not in dist_spec:
                raise ValueError("Deterministic distribution requires 'value' parameter")
            value = dist_spec['value']
            return lambda: value
        
        elif dist_type_name == 'uniform':
            # Uniform: low and high bounds
            if 'low' not in dist_spec or 'high' not in dist_spec:
                raise ValueError("Uniform distribution requires 'low' and 'high' parameters")
            low = dist_spec['low']
            high = dist_spec['high']
            return lambda: random.uniform(low, high)
        
        elif dist_type_name == 'lognormal':
            # Lognormal: can use mu/sigma or mean/std
            if 'mu' in dist_spec and 'sigma' in dist_spec:
                mu = dist_spec['mu']
                sigma = dist_spec['sigma']
                return lambda: random.lognormvariate(mu, sigma)
            elif 'mean' in dist_spec and 'std' in dist_spec:
                mean = dist_spec['mean']
                std = dist_spec['std']
                # Convert mean/std to mu/sigma
                if mean <= 0:
                    raise ValueError(f"Lognormal mean must be positive, got {mean}")
                var = std ** 2
                mu = math.log(mean ** 2 / math.sqrt(var + mean ** 2))
                sigma = math.sqrt(math.log(1 + var / mean ** 2))
                return lambda: random.lognormvariate(mu, sigma)
            else:
                raise ValueError("Lognormal distribution requires ('mu', 'sigma') or ('mean', 'std') parameters")
        
        elif dist_type_name == 'triangular':
            # Triangular: low, mode, high
            if 'low' not in dist_spec or 'mode' not in dist_spec or 'high' not in dist_spec:
                raise ValueError("Triangular distribution requires 'low', 'mode', and 'high' parameters")
            low = dist_spec['low']
            mode = dist_spec['mode']
            high = dist_spec['high']
            return lambda: random.triangular(low, high, mode)
        
        else:
            raise ValueError(f"Unsupported distribution type: {dist_type_name}. "
                           f"Supported: {self.SUPPORTED_DISTRIBUTIONS}")
    
    def _on_complete(self, entity: Entity):
        """Handle entity completion."""
        entity.record_event("system_departure", self.sim.now)
        
        if self.use_output_port and self.output_port:
            self.output_port.put(entity)
        else:
            self.completed_entities.append(entity)
    
    def _input_reader_process(self):
        """Process that reads entities from input port and sends to server."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    self.server.arrive(entity)
            else:
                # No connection - sleep and retry
                self.sim.sleep(0.1)
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def connect_output(self, callback_or_bridge):
        """Connect output port to a bridge or callback."""
        if self.output_port:
            if hasattr(callback_or_bridge, 'put'):
                self.output_port.connect(callback_or_bridge)
            else:
                # It's a callback - wrap it
                from .primitives import Bridge
                # Create a wrapper bridge that calls the callback
                class CallbackBridge:
                    def __init__(self, cb):
                        self.callback = cb
                    def put(self, entity):
                        self.callback(entity)
                        return True
                self.output_port.connect(CallbackBridge(callback_or_bridge))
        else:
            # No output port - connect server directly
            self.server.connect(callback_or_bridge)
    
    def theoretical_metrics(self) -> Dict[str, float]:
        """
        Calculate theoretical performance metrics.
        
        For M/M/c (exponential distributions), returns exact theoretical values.
        For other distributions (G/G/c), returns approximate metrics based on
        mean rates with a note that these are approximations.
        
        Returns:
            Dictionary with theoretical L, Lq, W, Wq, rho
        """
        lambda_rate = self.arrival_rate
        mu_rate = self.service_rate
        c = self.c
        
        # Check if using non-exponential distributions
        is_mmc = (self.arrival_dist_spec is None or 
                  self.arrival_dist_spec.get('type', 'exponential') == 'exponential') and \
                 (self.service_dist_spec is None or 
                  self.service_dist_spec.get('type', 'exponential') == 'exponential')
        
        # Handle edge case of zero arrival rate
        if lambda_rate == 0:
            return {"stability": True, "rho": 0, "L": 0, "Lq": 0, "W": 0, "Wq": 0, "P0": 1, 
                    "approximation": not is_mmc}
        
        rho = lambda_rate / (c * mu_rate)
        
        if rho >= 1:
            return {"stability": False, "rho": rho, "approximation": not is_mmc}
        
        if is_mmc:
            # M/M/c exact formulas
            # Calculate P0 (probability of empty system)
            sum_terms = sum([(c * rho) ** n / math.factorial(n) for n in range(c)])
            last_term = (c * rho) ** c / (math.factorial(c) * (1 - rho))
            p0 = 1 / (sum_terms + last_term)
            
            # Calculate Lq (average queue length)
            lq = p0 * ((lambda_rate / mu_rate) ** c) * rho / (
                math.factorial(c) * (1 - rho) ** 2
            )
            
            # Little's Law
            wq = lq / lambda_rate  # Average wait time in queue
            w = wq + 1 / mu_rate   # Average time in system
            l = lambda_rate * w    # Average entities in system
            
            return {
                "stability": True,
                "rho": rho,
                "L": l,
                "Lq": lq,
                "W": w,
                "Wq": wq,
                "P0": p0,
                "approximation": False
            }
        else:
            # G/G/c approximation using Allen-Cunneen formula or simple bounds
            # For now, provide basic utilization and note that other metrics
            # require simulation or more complex approximations
            return {
                "stability": True,
                "rho": rho,
                "L": None,  # Requires simulation for G/G/c
                "Lq": None,
                "W": None,
                "Wq": None,
                "P0": None,
                "approximation": True,
                "note": "G/G/c metrics require simulation. Use get_stats() for simulated values."
            }
    
    def get_stats(self) -> Dict[str, Any]:
        """Get G/G/c statistics including theoretical comparison."""
        stats = super().get_stats()
        stats["theoretical"] = self.theoretical_metrics()
        stats["completed_count"] = len(self.completed_entities)
        
        # Add distribution info
        stats["distributions"] = {
            "arrival": self.arrival_dist_spec or {"type": "exponential", "rate": self.arrival_rate},
            "service": self.service_dist_spec or {"type": "exponential", "rate": self.service_rate}
        }
        
        # Calculate actual average time in system
        if self.completed_entities:
            total_time = sum(
                e.history[-1][1] - e.creation_time 
                for e in self.completed_entities
            )
            stats["actual_W"] = total_time / len(self.completed_entities)
        
        return stats


# Backward compatibility alias: MMcQueue is now GGcQueue with exponential defaults
class MMcQueue(GGcQueue):
    """
    M/M/c queueing system (backward compatibility alias for GGcQueue).
    
    This class is deprecated. Use GGcQueue instead.
    
    Maintains the original M/M/c interface for backward compatibility:
    - arrival_rate and service_rate are required parameters
    - Exponential distributions are always used
    """
    
    def __init__(
        self,
        sim,
        name: str,
        arrival_rate: float,
        service_rate: float,
        c: int = 1,
        max_entities: Optional[int] = None,
        use_input_port: bool = False,
        use_output_port: bool = False
    ):
        """Initialize M/M/c queue (calls GGcQueue with exponential distributions)."""
        super().__init__(
            sim=sim,
            name=name,
            arrival_rate=arrival_rate,
            service_rate=service_rate,
            c=c,
            max_entities=max_entities,
            use_input_port=use_input_port,
            use_output_port=use_output_port,
            arrival_dist=None,  # Use default exponential
            service_dist=None   # Use default exponential
        )


class InventorySystem(Composite):
    """
    (s, S) inventory system with reorder point.
    
    When inventory drops to or below reorder point s, order up to S.
    
    Parameters:
        initial_level: Starting inventory
        reorder_point: s - trigger reorder when inventory <= s
        order_up_to: S - order quantity to reach S
        lead_time_dist: Distribution for order lead time
        demand_inter_arrival: Distribution for demand arrivals (used if no input port)
        demand_size_dist: Distribution for demand quantity
        use_input_port: If True, read demand entities from input port
        use_output_port: If True, write fulfilled entities to output port
    """
    
    def __init__(
        self,
        sim,
        name: str,
        initial_level: int,
        reorder_point: int,
        order_up_to: int,
        lead_time_dist: Callable[[], float],
        demand_inter_arrival: Callable[[], float],
        demand_size_dist: Callable[[], int],
        use_input_port: bool = False,
        use_output_port: bool = False
    ):
        super().__init__(sim, name)
        
        self.reorder_point = reorder_point
        self.order_up_to = order_up_to
        self.lead_time_dist = lead_time_dist
        self.use_input_port = use_input_port
        self.use_output_port = use_output_port
        
        # Create store
        self.store = Store(sim, f"{name}_store", initial_level=initial_level)
        
        # Set up input/output ports
        self.input_port: Optional['EntityPort'] = None
        self.output_port: Optional['EntityPort'] = None
        
        if use_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
        
        if use_output_port:
            from .primitives import EntityPort
            self.output_port = EntityPort(f"{name}_output", "output")
        
        # Create demand generator only if not using input port
        if not use_input_port:
            self.demand_generator = EntityGenerator(
                sim, f"{name}_demand", demand_inter_arrival
            )
            self.demand_generator.connect(self._handle_demand)
            self.primitives = {
                "store": self.store,
                "demand_generator": self.demand_generator
            }
        else:
            self.demand_generator = None
            self.primitives = {"store": self.store}
            # Start input reader process
            sim.process(self._input_reader_process)
        
        # Track orders
        self.orders_placed: List[Dict] = []
        self.orders_received: List[Dict] = []
        self.stockouts: int = 0
        self.unmet_demand: int = 0
        
        # Track fulfilled entities
        self.fulfilled_entities: List[Entity] = []
    
    def _handle_demand(self, entity: Entity):
        """Process a demand arrival."""
        demand_size = entity.attributes.get("demand_size", 1)
        self._process_demand(entity, demand_size)
    
    def _process_demand(self, entity: Entity, demand_size: int):
        """Process demand for an entity."""
        current_level = self.store.level
        
        if current_level >= demand_size:
            self.store.get(demand_size, entity)
            # Fulfill the entity
            entity.record_event("demand_fulfilled", self.sim.now, {"amount": demand_size})
            
            if self.use_output_port and self.output_port:
                self.output_port.put(entity)
            else:
                self.fulfilled_entities.append(entity)
                if hasattr(self, '_fulfillment_callback'):
                    self._fulfillment_callback(entity)
        else:
            # Stockout - fulfill partial or track unmet
            if current_level > 0:
                self.store.get(current_level, entity)
                self.unmet_demand += demand_size - current_level
            else:
                self.unmet_demand += demand_size
            self.stockouts += 1
            entity.record_event("stockout", self.sim.now, {"demand": demand_size, "available": current_level})
        
        # Check if we need to reorder
        self._check_reorder()
    
    def _input_reader_process(self):
        """Process that reads demand entities from input port."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    demand_size = entity.attributes.get("demand_size", 1)
                    self._process_demand(entity, demand_size)
            else:
                # No connection - sleep and retry
                self.sim.sleep(0.1)
    
    def _check_reorder(self):
        """Check if inventory has hit reorder point."""
        current_level = self.store.level
        
        if current_level <= self.reorder_point:
            # Calculate order quantity
            order_qty = self.order_up_to - current_level
            
            if order_qty > 0:
                order = {
                    "time": self.sim.now,
                    "quantity": order_qty,
                    "level_before": current_level
                }
                self.orders_placed.append(order)
                
                # Schedule order arrival
                lead_time = self.lead_time_dist()
                self.sim.sched(self._receive_order, order_qty, offset=lead_time)
    
    def _receive_order(self, quantity: int):
        """Receive an order."""
        self.store.put(quantity)
        self.orders_received.append({
            "time": self.sim.now,
            "quantity": quantity
        })
    
    def get_stats(self) -> Dict[str, Any]:
        """Get inventory system statistics."""
        stats = super().get_stats()
        stats.update({
            "orders_placed": len(self.orders_placed),
            "orders_received": len(self.orders_received),
            "stockouts": self.stockouts,
            "unmet_demand": self.unmet_demand,
            "fulfilled_entities": len(self.fulfilled_entities),
            "fill_rate": (
                1 - self.unmet_demand / sum(o["quantity"] for o in self.orders_received)
                if self.orders_received else 1.0
            )
        })
        return stats
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def connect_output(self, callback: Callable[[Entity], None]):
        """Connect output port to a callback."""
        if self.output_port:
            class CallbackBridge:
                def __init__(self, cb):
                    self.callback = cb
                def put(self, entity):
                    self.callback(entity)
                    return True
            self.output_port.connect(CallbackBridge(callback))
        else:
            self._fulfillment_callback = callback
    
    def set_dispose_callback(self, callback: Callable[[Entity], None]):
        """Set callback for entity disposal (when entity leaves the system)."""
        self._fulfillment_callback = callback


class AssemblyStation(Composite):
    """
    Assembly station with multiple inputs and resource constraints.
    
    Waits for components from multiple inputs, assembles them using a resource,
    and produces output.
    
    Parameters:
        num_inputs: Number of component types needed
        components_per_assembly: How many of each component needed
        assembly_time_dist: Distribution for assembly time
        resource_capacity: Number of simultaneous assemblies
        use_single_input_port: If True, use a single input port instead of component buffers
        use_output_port: If True, write assembled entities to output port
    """
    
    def __init__(
        self,
        sim,
        name: str,
        num_inputs: int,
        components_per_assembly: List[int],
        assembly_time_dist: Callable[[], float],
        resource_capacity: int = 1,
        use_single_input_port: bool = False,
        use_output_port: bool = False
    ):
        super().__init__(sim, name)
        
        self.num_inputs = num_inputs
        self.components_per_assembly = components_per_assembly
        self.use_single_input_port = use_single_input_port
        self.use_output_port = use_output_port
        
        # Create input buffers (stores) - only if not using single input port
        self.input_buffers: List[Store] = []
        if not use_single_input_port:
            for i in range(num_inputs):
                self.input_buffers.append(
                    Store(sim, f"{name}_input_{i}", initial_level=0)
                )
        
        # Create assembly resource
        self.assembly_resource = ResourcePool(
            sim, f"{name}_assembly", 
            capacity=resource_capacity,
            service_time_dist=assembly_time_dist
        )
        
        # Set up input/output ports
        self.input_port: Optional['EntityPort'] = None
        self.output_port: Optional['EntityPort'] = None
        
        if use_single_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
            # Set up the completion handler for assembly resource
            self.assembly_resource.connect(self._on_assembly_complete)
            # Start input reader process
            sim.process(self._input_reader_process)
        
        if use_output_port:
            from .primitives import EntityPort
            self.output_port = EntityPort(f"{name}_output", "output")
        
        # Track assemblies
        self.assemblies_completed = 0
        self.assembly_start_times: List[float] = []
        
        # Component arrival tracking
        self.components_arrived = [0] * num_inputs
        
        # Track assembled entities
        self.assembled_entities: List[Entity] = []
        
        self.primitives = {
            "assembly_resource": self.assembly_resource
        }
        if not use_single_input_port:
            for i, buf in enumerate(self.input_buffers):
                self.primitives[f"input_{i}"] = buf
    
    def arrive_component(self, input_idx: int, entity: Entity, amount: int = 1):
        """
        Arrive a component at specified input.
        
        Args:
            input_idx: Which input (0 to num_inputs-1)
            entity: The component entity
            amount: Quantity of components
        """
        if self.use_single_input_port:
            raise ValueError("Cannot use arrive_component when using single input port")
        
        if input_idx >= self.num_inputs:
            raise ValueError(f"Invalid input index {input_idx}")
        
        self.components_arrived[input_idx] += amount
        self.input_buffers[input_idx].put(amount, entity)
        
        # Try to start assembly
        self._try_assembly()
    
    def _input_reader_process(self):
        """Process that reads entities from input port for assembly."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    # Treat entity as a component for assembly
                    self._handle_input_entity(entity)
            else:
                # No connection - sleep and retry
                self.sim.sleep(0.1)
    
    def _handle_input_entity(self, entity: Entity):
        """Handle an entity arriving from input port."""
        # For single-input mode, entity goes directly to assembly
        # Record assembly start
        self.assembly_start_times.append(self.sim.now)
        entity.attributes["assembly_start"] = self.sim.now
        
        # Store entity reference to track completion
        entity_id = entity.id
        
        # Process through assembly resource
        # Note: We use a single completion handler set up in connect_output
        self.assembly_resource.arrive(entity)
    
    def _on_assembly_complete(self, entity: Entity):
        """Handle assembly completion for single-input mode."""
        self.assemblies_completed += 1
        entity.record_event("assembly_complete", self.sim.now)
        
        if self.use_output_port and self.output_port:
            self.output_port.put(entity)
        else:
            self.assembled_entities.append(entity)
            # Notify any connected callback
            if hasattr(self, '_output_callback'):
                self._output_callback(entity)
    
    def _try_assembly(self):
        """Try to start an assembly if all components available."""
        # Check if we have enough of each component
        for i, needed in enumerate(self.components_per_assembly):
            if self.input_buffers[i].level < needed:
                return  # Not enough components
        
        # Check if assembly resource is available
        # Check if we can acquire without blocking by looking at current usage
        in_service = self.assembly_resource.resource.num_in_service()
        capacity = self.assembly_resource.resource.capacity
        if in_service >= capacity:
            return  # Resource busy
        
        # Consume components
        for i, needed in enumerate(self.components_per_assembly):
            self.input_buffers[i].get(needed)
        
        # Create assembly entity
        assembly_entity = Entity(
            id=random.randint(10000, 99999),
            creation_time=self.sim.now
        )
        assembly_entity.attributes["components"] = self.components_per_assembly.copy()
        
        # Start assembly
        self.assembly_start_times.append(self.sim.now)
        self.assembly_resource.arrive(assembly_entity)
    
    def connect_output(self, callback: Callable[[Entity], None]):
        """Connect assembly output to downstream."""
        self._output_callback = callback
        
        if not self.use_single_input_port:
            # For multi-input mode, set up the callback for assembly resource
            def on_complete(entity: Entity):
                self.assemblies_completed += 1
                entity.record_event("assembly_complete", self.sim.now)
                self.assembled_entities.append(entity)
                callback(entity)
            
            self.assembly_resource.connect(on_complete)
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get assembly station statistics."""
        stats = super().get_stats()
        stats.update({
            "assemblies_completed": self.assemblies_completed,
            "components_arrived": self.components_arrived,
            "input_levels": [buf.level for buf in self.input_buffers]
        })
        return stats


class ForkJoin(Composite):
    """
    Fork-Join parallel processing system.
    
    Entities are forked into multiple parallel tasks, processed concurrently,
    and joined back together.
    
    Parameters:
        num_branches: Number of parallel branches
        service_time_dists: Service time distribution for each branch
        branch_capacities: Capacity of each branch server
    """
    
    def __init__(
        self,
        sim,
        name: str,
        num_branches: int,
        service_time_dists: List[Callable[[], float]],
        branch_capacities: Optional[List[int]] = None
    ):
        super().__init__(sim, name)
        
        self.num_branches = num_branches
        
        if branch_capacities is None:
            branch_capacities = [1] * num_branches
        
        # Create branch servers
        self.branches: List[ResourcePool] = []
        for i in range(num_branches):
            self.branches.append(
                ResourcePool(
                    sim, f"{name}_branch_{i}",
                    capacity=branch_capacities[i],
                    service_time_dist=service_time_dists[i]
                )
            )
        
        # Track forked entities
        self.pending_joins: Dict[int, Dict] = {}  # parent_id -> {branches_completed, start_time}
        self.completed_entities: List[Entity] = []
        
        self.primitives = {f"branch_{i}": b for i, b in enumerate(self.branches)}
    
    def arrive(self, entity: Entity):
        """
        Arrive an entity at the fork-join system.
        
        The entity is forked into num_branches parallel tasks.
        """
        entity.record_event("fork", self.sim.now)
        parent_id = entity.id
        
        # Track this fork-join operation
        self.pending_joins[parent_id] = {
            "branches_completed": 0,
            "start_time": self.sim.now,
            "child_entities": []
        }
        
        # Create child entities for each branch
        for i, branch in enumerate(self.branches):
            child = Entity(
                id=random.randint(100000, 999999),
                creation_time=self.sim.now
            )
            child.attributes["parent_id"] = parent_id
            child.attributes["branch"] = i
            
            self.pending_joins[parent_id]["child_entities"].append(child)
            
            # Connect branch output to join handler
            def make_join_handler(pid):
                def handler(e):
                    self._handle_branch_complete(pid, e)
                return handler
            
            # Temporarily connect to handle this entity
            branch.connect(make_join_handler(parent_id))
            branch.arrive(child)
    
    def _handle_branch_complete(self, parent_id: int, entity: Entity):
        """Handle completion of a branch task."""
        if parent_id not in self.pending_joins:
            return
        
        self.pending_joins[parent_id]["branches_completed"] += 1
        
        # Check if all branches complete
        if self.pending_joins[parent_id]["branches_completed"] >= self.num_branches:
            # Join complete
            start_time = self.pending_joins[parent_id]["start_time"]
            
            # Create joined entity
            joined = Entity(
                id=parent_id,
                creation_time=start_time
            )
            joined.record_event("join", self.sim.now)
            
            del self.pending_joins[parent_id]
            self.completed_entities.append(joined)
            
            # Notify output
            if hasattr(self, '_output_callback'):
                self._output_callback(joined)
    
    def connect_output(self, callback: Callable[[Entity], None]):
        """Connect fork-join output to downstream."""
        self._output_callback = callback
    
    def get_stats(self) -> Dict[str, Any]:
        """Get fork-join statistics."""
        stats = super().get_stats()
        
        if self.completed_entities:
            cycle_times = [
                e.history[-1][1] - e.creation_time 
                for e in self.completed_entities
            ]
            avg_cycle_time = sum(cycle_times) / len(cycle_times)
        else:
            avg_cycle_time = 0
        
        stats.update({
            "completed": len(self.completed_entities),
            "pending_joins": len(self.pending_joins),
            "avg_cycle_time": avg_cycle_time
        })
        return stats


class BatchProcess(Composite):
    """
    Batch processing station.
    
    Collects entities into batches and processes them together.
    
    Parameters:
        batch_size: Number of entities per batch
        max_wait_time: Maximum time to wait for batch to fill
        batch_service_time_dist: Service time for the entire batch
        capacity: Number of batches that can be processed simultaneously
        use_input_port: If True, read entities from input port
        use_output_port: If True, write entities to output port
    """
    
    def __init__(
        self,
        sim,
        name: str,
        batch_size: int,
        max_wait_time: float,
        batch_service_time_dist: Callable[[], float],
        capacity: int = 1,
        use_input_port: bool = False,
        use_output_port: bool = False
    ):
        super().__init__(sim, name)
        
        self.batch_size = batch_size
        self.max_wait_time = max_wait_time
        self.batch_service_time_dist = batch_service_time_dist
        self.use_input_port = use_input_port
        self.use_output_port = use_output_port
        
        # Current batch being formed
        self.current_batch: List[Entity] = []
        self.batch_formation_start: Optional[float] = None
        self.wait_timer: Optional[Any] = None
        
        # Processing resource
        self.processor = ResourcePool(
            sim, f"{name}_processor",
            capacity=capacity,
            service_time_dist=batch_service_time_dist
        )
        
        # Set up input/output ports
        self.input_port: Optional['EntityPort'] = None
        self.output_port: Optional['EntityPort'] = None
        
        if use_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
            # Start input reader process
            sim.process(self._input_reader_process)
        
        if use_output_port:
            from .primitives import EntityPort
            self.output_port = EntityPort(f"{name}_output", "output")
        
        # Statistics
        self.batches_processed = 0
        self.entities_processed = 0
        self.partial_batches = 0  # Batches sent due to timeout
        
        self.primitives = {"processor": self.processor}
    
    def arrive(self, entity: Entity):
        """Arrive an entity to be batched."""
        entity.record_event("batch_arrive", self.sim.now)
        
        # Start batch timer if first entity
        if not self.current_batch:
            self.batch_formation_start = self.sim.now
            self.wait_timer = self.sim.sched(
                self._timeout_batch, offset=self.max_wait_time
            )
        
        self.current_batch.append(entity)
        
        # Check if batch is full
        if len(self.current_batch) >= self.batch_size:
            self._process_batch()
    
    def _input_reader_process(self):
        """Process that reads entities from input port."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    self.arrive(entity)
            else:
                self.sim.sleep(0.1)
    
    def _timeout_batch(self):
        """Process partial batch due to timeout."""
        if self.current_batch:
            self.partial_batches += 1
            self._process_batch()
    
    def _process_batch(self):
        """Process the current batch."""
        if not self.current_batch:
            return
        
        # Cancel timer if still pending
        if self.wait_timer:
            pass
        
        batch = self.current_batch
        self.current_batch = []
        self.wait_timer = None
        self.batch_formation_start = None
        
        # Create batch entity
        batch_entity = Entity(
            id=random.randint(1000000, 9999999),
            creation_time=self.sim.now
        )
        batch_entity.attributes["batch_size"] = len(batch)
        batch_entity.attributes["entities"] = batch
        
        # Process the batch
        self.batches_processed += 1
        self.entities_processed += len(batch)
        
        def on_complete(entity: Entity):
            entity.record_event("batch_complete", self.sim.now)
            # Release individual entities
            for e in entity.attributes["entities"]:
                e.record_event("depart", self.sim.now)
                if self.use_output_port and self.output_port:
                    self.output_port.put(e)
                elif hasattr(self, '_output_callback'):
                    self._output_callback(e)
        
        self.processor.connect(on_complete)
        self.processor.arrive(batch_entity)
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def connect_output(self, callback: Callable[[Entity], None]):
        """Connect batch process output to downstream."""
        if self.output_port:
            class CallbackBridge:
                def __init__(self, cb):
                    self.callback = cb
                def put(self, entity):
                    self.callback(entity)
                    return True
            self.output_port.connect(CallbackBridge(callback))
        else:
            self._output_callback = callback
    
    def get_stats(self) -> Dict[str, Any]:
        """Get batch process statistics."""
        stats = super().get_stats()
        stats.update({
            "batches_processed": self.batches_processed,
            "entities_processed": self.entities_processed,
            "partial_batches": self.partial_batches,
            "avg_batch_size": (
                self.entities_processed / self.batches_processed 
                if self.batches_processed > 0 else 0
            ),
            "current_batch_size": len(self.current_batch)
        })
        return stats


class JobRouter(Composite):
    """
    Job Router - Routes entities to different outputs based on attributes.
    
    Routes entities to different downstream templates based on entity
    attributes or routing rules. Useful for manufacturing job shops
    with different job types or conditional processing paths.
    
    Parameters:
        routing_rules: Dictionary mapping attribute conditions to output ports
                       e.g., {"job_type == 'urgent'": "urgent_port", "default": "normal_port"}
        default_route: Name of default output port if no rules match
        use_input_port: If True, read entities from input port
    """
    
    def __init__(
        self,
        sim,
        name: str,
        routing_rules: Optional[Dict[str, str]] = None,
        default_route: str = "default",
        use_input_port: bool = True
    ):
        super().__init__(sim, name)
        
        self.routing_rules = routing_rules or {}
        self.default_route = default_route
        self.use_input_port = use_input_port
        
        # Output ports dictionary
        self.output_ports: Dict[str, Any] = {}
        self._output_callbacks: Dict[str, Callable[[Entity], None]] = {}
        
        # Statistics
        self.entities_routed = 0
        self.route_counts: Dict[str, int] = {}
        
        # Set up input port
        self.input_port: Optional['EntityPort'] = None
        if use_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
            sim.process(self._input_reader_process)
        
        self.primitives = {}
    
    def _input_reader_process(self):
        """Process that reads entities from input port and routes them."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    self.route_entity(entity)
            else:
                self.sim.sleep(0.1)
    
    def route_entity(self, entity: Entity):
        """
        Route an entity based on routing rules.
        
        Args:
            entity: The entity to route
        """
        entity.record_event("router_arrive", self.sim.now)
        
        # Evaluate routing rules
        routed = False
        for condition, route_name in self.routing_rules.items():
            if condition == "default":
                continue
            
            # Simple condition evaluation
            if self._evaluate_condition(condition, entity):
                self._send_to_route(entity, route_name)
                routed = True
                break
        
        if not routed:
            # Send to default route
            self._send_to_route(entity, self.default_route)
        
        self.entities_routed += 1
    
    def _evaluate_condition(self, condition: str, entity: Entity) -> bool:
        """
        Evaluate a routing condition against an entity.
        
        Supports simple conditions like:
        - "job_type == 'urgent'"
        - "priority > 5"
        - "size <= 10"
        """
        try:
            # Parse simple conditions
            for op in ['==', '!=', '>=', '<=', '>', '<']:
                if op in condition:
                    parts = condition.split(op)
                    if len(parts) == 2:
                        attr_name = parts[0].strip()
                        value_str = parts[1].strip().strip("'\"")
                        
                        attr_value = entity.attributes.get(attr_name)
                        if attr_value is None:
                            return False
                        
                        # Try to convert to number for comparison
                        try:
                            value = float(value_str)
                            attr_value = float(attr_value)
                        except (ValueError, TypeError):
                            value = value_str
                        
                        if op == '==':
                            return attr_value == value
                        elif op == '!=':
                            return attr_value != value
                        elif op == '>=':
                            return attr_value >= value
                        elif op == '<=':
                            return attr_value <= value
                        elif op == '>':
                            return attr_value > value
                        elif op == '<':
                            return attr_value < value
            
            # Check for attribute existence
            if condition in entity.attributes:
                return bool(entity.attributes[condition])
            
            return False
        except Exception:
            return False
    
    def _send_to_route(self, entity: Entity, route_name: str):
        """Send entity to a specific route."""
        entity.record_event(f"routed_to_{route_name}", self.sim.now)
        
        if route_name not in self.route_counts:
            self.route_counts[route_name] = 0
        self.route_counts[route_name] += 1
        
        if route_name in self._output_callbacks:
            self._output_callbacks[route_name](entity)
        elif route_name in self.output_ports:
            self.output_ports[route_name].put(entity)
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def connect_output(self, route_name: str, callback: Callable[[Entity], None]):
        """
        Connect an output route to a callback.
        
        Args:
            route_name: Name of the route
            callback: Function to call when entity is routed here
        """
        self._output_callbacks[route_name] = callback
        
        # Create port if needed
        if route_name not in self.output_ports:
            from .primitives import EntityPort
            self.output_ports[route_name] = EntityPort(f"{self.name}_output_{route_name}", "output")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get job router statistics."""
        stats = super().get_stats()
        stats.update({
            "entities_routed": self.entities_routed,
            "route_counts": self.route_counts.copy(),
            "routing_rules": list(self.routing_rules.keys())
        })
        return stats


class Sequencer(Composite):
    """
    Sequencer - Orders entities based on priority or sequence number.
    
    Collects entities and releases them in a specific order based on
    a sequence attribute. Useful for assembly lines requiring specific
    order or prioritized processing.
    
    Parameters:
        sequence_attribute: Entity attribute to use for sequencing
        batch_size: Number of entities to collect before releasing
        max_wait_time: Maximum time to wait for sequence completion
        use_input_port: If True, read entities from input port
        use_output_port: If True, write entities to output port
    """
    
    def __init__(
        self,
        sim,
        name: str,
        sequence_attribute: str = "sequence_num",
        batch_size: int = 1,
        max_wait_time: Optional[float] = None,
        use_input_port: bool = True,
        use_output_port: bool = False
    ):
        super().__init__(sim, name)
        
        self.sequence_attribute = sequence_attribute
        self.batch_size = batch_size
        self.max_wait_time = max_wait_time
        self.use_input_port = use_input_port
        self.use_output_port = use_output_port
        
        # Buffer for holding entities
        self.entity_buffer: List[Entity] = []
        self.next_sequence_num = 1
        self.wait_timer: Optional[Any] = None
        
        # Statistics
        self.entities_received = 0
        self.entities_released = 0
        self.batches_released = 0
        self.out_of_order_arrivals = 0
        
        # Set up ports
        self.input_port: Optional['EntityPort'] = None
        self.output_port: Optional['EntityPort'] = None
        
        if use_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
            sim.process(self._input_reader_process)
        
        if use_output_port:
            from .primitives import EntityPort
            self.output_port = EntityPort(f"{name}_output", "output")
        
        self.primitives = {}
    
    def _input_reader_process(self):
        """Process that reads entities from input port."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    self.arrive(entity)
            else:
                self.sim.sleep(0.1)
    
    def arrive(self, entity: Entity):
        """
        Arrive an entity to be sequenced.
        
        Args:
            entity: The entity to sequence
        """
        entity.record_event("sequencer_arrive", self.sim.now)
        self.entities_received += 1
        
        # Get sequence number from entity
        seq_num = entity.attributes.get(self.sequence_attribute, self.entities_received)
        entity.attributes[self.sequence_attribute] = seq_num
        
        # Check if arriving in order
        if seq_num != self.next_sequence_num and seq_num != self.entities_received:
            self.out_of_order_arrivals += 1
        
        # Add to buffer
        self.entity_buffer.append(entity)
        
        # Start wait timer if needed
        if self.max_wait_time and not self.wait_timer and len(self.entity_buffer) >= 1:
            self.wait_timer = self.sim.sched(
                self._timeout_release, offset=self.max_wait_time
            )
        
        # Try to release in sequence
        self._try_release()
    
    def _try_release(self):
        """Try to release entities in sequence order."""
        if not self.entity_buffer:
            return
        
        # Sort buffer by sequence number
        self.entity_buffer.sort(key=lambda e: e.attributes.get(self.sequence_attribute, 0))
        
        # Release entities in order
        to_release = []
        for entity in self.entity_buffer[:]:
            seq_num = entity.attributes.get(self.sequence_attribute, 0)
            if seq_num == self.next_sequence_num:
                to_release.append(entity)
                self.entity_buffer.remove(entity)
                self.next_sequence_num += 1
            else:
                break
        
        # Release batch if we have enough or all available in sequence
        if len(to_release) >= self.batch_size or (to_release and not self.entity_buffer):
            self._release_batch(to_release[:self.batch_size])
    
    def _timeout_release(self):
        """Release available entities due to timeout."""
        self.wait_timer = None
        
        if self.entity_buffer:
            # Sort and release what we have
            self.entity_buffer.sort(key=lambda e: e.attributes.get(self.sequence_attribute, 0))
            to_release = self.entity_buffer[:self.batch_size]
            self._release_batch(to_release)
    
    def _release_batch(self, entities: List[Entity]):
        """Release a batch of entities."""
        for entity in entities:
            entity.record_event("sequencer_release", self.sim.now)
            self.entities_released += 1
            
            if self.use_output_port and self.output_port:
                self.output_port.put(entity)
            elif hasattr(self, '_output_callback'):
                self._output_callback(entity)
        
        self.batches_released += 1
        
        # Reset timer
        if self.wait_timer:
            self.wait_timer = None
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def connect_output(self, callback: Callable[[Entity], None]):
        """Connect output to a callback."""
        if self.output_port:
            class CallbackBridge:
                def __init__(self, cb):
                    self.callback = cb
                def put(self, entity):
                    self.callback(entity)
                    return True
            self.output_port.connect(CallbackBridge(callback))
        else:
            self._output_callback = callback
    
    def get_stats(self) -> Dict[str, Any]:
        """Get sequencer statistics."""
        stats = super().get_stats()
        stats.update({
            "entities_received": self.entities_received,
            "entities_released": self.entities_released,
            "batches_released": self.batches_released,
            "out_of_order_arrivals": self.out_of_order_arrivals,
            "buffer_size": len(self.entity_buffer),
            "next_sequence_num": self.next_sequence_num
        })
        return stats


class LoadBalancer(Composite):
    """
    Load Balancer - Distributes entities across multiple downstream templates.
    
    Distributes incoming entities across multiple targets using various
    strategies. Useful for cloud computing clusters, multi-server setups,
    and parallel processing systems.
    
    Parameters:
        targets: List of target names to distribute to
        strategy: Distribution strategy ("round_robin", "least_loaded", "random")
        use_input_port: If True, read entities from input port
        use_output_ports: If True, write entities to output ports
    """
    
    STRATEGIES = ["round_robin", "least_loaded", "random"]
    
    def __init__(
        self,
        sim,
        name: str,
        targets: List[str],
        strategy: str = "round_robin",
        use_input_port: bool = True,
        use_output_ports: bool = True
    ):
        super().__init__(sim, name)
        
        if strategy not in self.STRATEGIES:
            raise ValueError(f"Unknown strategy: {strategy}. Must be one of {self.STRATEGIES}")
        
        self.targets = targets
        self.strategy = strategy
        self.use_input_port = use_input_port
        self.use_output_ports = use_output_ports
        
        # Output ports dictionary
        self.output_ports: Dict[str, Any] = {}
        self._output_callbacks: Dict[str, Callable[[Entity], None]] = {}
        
        # Load tracking
        self.target_loads: Dict[str, int] = {t: 0 for t in targets}
        self.round_robin_index = 0
        
        # Statistics
        self.entities_received = 0
        self.entities_distributed: Dict[str, int] = {t: 0 for t in targets}
        
        # Set up input port
        self.input_port: Optional['EntityPort'] = None
        if use_input_port:
            from .primitives import EntityPort
            self.input_port = EntityPort(f"{name}_input", "input")
            sim.process(self._input_reader_process)
        
        # Create output ports if needed
        if use_output_ports:
            from .primitives import EntityPort
            for target in targets:
                self.output_ports[target] = EntityPort(f"{name}_output_{target}", "output")
        
        self.primitives = {}
    
    def _input_reader_process(self):
        """Process that reads entities from input port."""
        while True:
            if self.input_port and self.input_port.is_connected():
                entity = self.input_port.get(block=True)
                if entity:
                    self.distribute(entity)
            else:
                self.sim.sleep(0.1)
    
    def distribute(self, entity: Entity):
        """
        Distribute an entity to a target based on the strategy.
        
        Args:
            entity: The entity to distribute
        """
        entity.record_event("load_balancer_arrive", self.sim.now)
        self.entities_received += 1
        
        # Select target based on strategy
        target = self._select_target(entity)
        
        # Update load tracking
        self.target_loads[target] += 1
        self.entities_distributed[target] += 1
        
        # Send to target
        entity.record_event(f"distributed_to_{target}", self.sim.now)
        
        if target in self._output_callbacks:
            self._output_callbacks[target](entity)
        elif target in self.output_ports:
            self.output_ports[target].put(entity)
        
        # Decrement load (assuming immediate handoff)
        self.target_loads[target] -= 1
    
    def _select_target(self, entity: Entity) -> str:
        """Select a target based on the distribution strategy."""
        if self.strategy == "round_robin":
            target = self.targets[self.round_robin_index]
            self.round_robin_index = (self.round_robin_index + 1) % len(self.targets)
            return target
        
        elif self.strategy == "least_loaded":
            # Find target with minimum load
            min_load = min(self.target_loads.values())
            candidates = [t for t, load in self.target_loads.items() if load == min_load]
            # Use round-robin among candidates for fairness
            return candidates[0]
        
        elif self.strategy == "random":
            return random.choice(self.targets)
        
        # Fallback to first target
        return self.targets[0]
    
    def connect_input(self, bridge):
        """Connect input port to a bridge."""
        if self.input_port:
            self.input_port.connect(bridge)
    
    def connect_output(self, target_name: str, callback: Callable[[Entity], None]):
        """
        Connect an output target to a callback.
        
        Args:
            target_name: Name of the target
            callback: Function to call when entity is distributed here
        """
        if target_name not in self.targets:
            raise ValueError(f"Unknown target: {target_name}. Must be one of {self.targets}")
        
        self._output_callbacks[target_name] = callback
    
    def get_stats(self) -> Dict[str, Any]:
        """Get load balancer statistics."""
        stats = super().get_stats()
        stats.update({
            "entities_received": self.entities_received,
            "entities_distributed": self.entities_distributed.copy(),
            "current_loads": self.target_loads.copy(),
            "strategy": self.strategy,
            "targets": self.targets.copy()
        })
        return stats
