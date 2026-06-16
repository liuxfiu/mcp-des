"""
MCP-DES Primitives Library

Core building blocks for discrete-event simulation using Simulus.
Each primitive is independently testable and composable.
"""

from __future__ import annotations

import simulus
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Any, Union
from enum import Enum
import random
import math


class QueueDiscipline(Enum):
    """Queue disciplines for ResourcePool."""
    FIFO = "fifo"
    LIFO = "lifo"
    PRIORITY = "priority"


@dataclass
class Entity:
    """Base entity flowing through the simulation."""
    id: int
    creation_time: float
    attributes: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        self.history: List[tuple] = []
    
    def record_event(self, event_type: str, time: float, details: Dict = None):
        """Record an event in the entity's history."""
        self.history.append((event_type, time, details or {}))


class Primitive(ABC):
    """Abstract base class for all simulation primitives."""
    
    def __init__(self, sim, name: str):
        self.sim = sim
        self.name = name
        self._initialized = False
    
    @abstractmethod
    def initialize(self):
        """Initialize the primitive. Called before simulation starts."""
        pass
    
    def ensure_initialized(self):
        if not self._initialized:
            self.initialize()
            self._initialized = True


class EntityGenerator(Primitive):
    """
    Generates entities according to an inter-arrival time distribution.
    
    Parameters:
        inter_arrival_dist: Callable that returns next inter-arrival time
        entity_factory: Optional callable to create custom entities
        max_entities: Optional limit on total entities generated
    """
    
    _entity_counter = 0
    
    def __init__(
        self,
        sim,
        name: str,
        inter_arrival_dist: Callable[[], float],
        entity_factory: Optional[Callable[[int, float], Entity]] = None,
        max_entities: Optional[int] = None
    ):
        super().__init__(sim, name)
        self.inter_arrival_dist = inter_arrival_dist
        self.entity_factory = entity_factory or self._default_entity_factory
        self.max_entities = max_entities
        
        self.entities_generated = 0
        self.generated_entities: List[Entity] = []
        self.output_callbacks: List[Callable[[Entity], None]] = []
    
    def _default_entity_factory(self, entity_id: int, creation_time: float) -> Entity:
        """Default entity factory."""
        return Entity(id=entity_id, creation_time=creation_time)
    
    def initialize(self):
        """Start the generation process."""
        self._schedule_next()
    
    def _schedule_next(self):
        """Schedule the next entity generation."""
        if self.max_entities is not None and self.entities_generated >= self.max_entities:
            return
        
        inter_arrival = self.inter_arrival_dist()
        self.sim.sched(self._generate_entity, offset=inter_arrival)
    
    @classmethod
    def reset_counter(cls):
        """Reset the entity counter. Useful for testing."""
        cls._entity_counter = 0
    
    def _generate_entity(self):
        """Generate an entity and schedule next."""
        EntityGenerator._entity_counter += 1
        entity = self.entity_factory(EntityGenerator._entity_counter, self.sim.now)
        entity.record_event("generated", self.sim.now)
        
        self.entities_generated += 1
        self.generated_entities.append(entity)
        
        # Notify all connected outputs
        for callback in self.output_callbacks:
            callback(entity)
        
        self._schedule_next()
    
    def connect(self, callback: Callable[[Entity], None]):
        """Connect output to another primitive's input."""
        self.output_callbacks.append(callback)
    
    def get_stats(self) -> Dict[str, Any]:
        """Return generation statistics."""
        return {
            "name": self.name,
            "entities_generated": self.entities_generated,
            "current_time": self.sim.now
        }


class ResourcePool(Primitive):
    """
    Server resource with queue management.
    
    Parameters:
        capacity: Number of simultaneous servers
        service_time_dist: Callable returning service time
        queue_discipline: FIFO, LIFO, or PRIORITY
    """
    
    def __init__(
        self,
        sim,
        name: str,
        capacity: int = 1,
        service_time_dist: Optional[Callable[[], float]] = None,
        queue_discipline: QueueDiscipline = QueueDiscipline.FIFO
    ):
        super().__init__(sim, name)
        self.capacity = capacity
        self.service_time_dist = service_time_dist
        self.queue_discipline = queue_discipline
        
        # Map QueueDiscipline to simulus QDIS
        qdis_map = {
            QueueDiscipline.FIFO: simulus.QDIS.FIFO,
            QueueDiscipline.LIFO: simulus.QDIS.LIFO,
            QueueDiscipline.PRIORITY: simulus.QDIS.PRIORITY
        }
        
        # Simulus resource for capacity management
        self.resource = sim.resource(
            name=name,
            capacity=capacity,
            qdis=qdis_map[queue_discipline]
        )
        
        # Track entities in the system
        self.queue: List[tuple] = []  # (priority, entity, arrival_time) or (entity, arrival_time)
        self.in_service: Dict[int, Entity] = {}  # process_id -> entity
        
        # Statistics
        self.entities_processed = 0
        self.total_wait_time = 0.0
        self.total_service_time = 0.0
        self.queue_lengths: List[tuple] = []  # (time, length)
        
        self.output_callbacks: List[Callable[[Entity], None]] = []
    
    def initialize(self):
        """Initialize the resource pool."""
        self.queue_lengths.append((self.sim.now, 0))
    
    def arrive(self, entity: Entity, priority: int = 0):
        """
        Entity arrives at the resource pool.
        
        Args:
            entity: The arriving entity
            priority: Priority level (higher = served first in PRIORITY mode)
        """
        entity.record_event("arrive_resource", self.sim.now, {"resource": self.name})
        
        arrival_time = self.sim.now
        
        # Store entity info for tracking
        if self.queue_discipline == QueueDiscipline.PRIORITY:
            self.queue.append((-priority, entity, arrival_time))
        else:
            self.queue.append((entity, arrival_time))
        
        self._record_queue_length()
        
        # Start a process to handle this entity through the resource
        self.sim.process(self._service_process, entity, priority, arrival_time)
    
    def _service_process(self, entity: Entity, priority: int, arrival_time: float):
        """Process that handles entity service."""
        # Acquire the resource (blocks if none available)
        with self.resource:
            # Record wait time
            wait_time = self.sim.now - arrival_time
            self.total_wait_time += wait_time
            
            # Remove from queue tracking
            self._remove_from_queue(entity)
            self._record_queue_length()
            
            # Record service start
            entity.record_event("start_service", self.sim.now, {"resource": self.name})
            proc_id = id(self.sim.cur_process())
            self.in_service[proc_id] = entity
            
            # Service time
            if self.service_time_dist:
                service_time = self.service_time_dist()
                self.sim.sleep(service_time)
                self.total_service_time += service_time
            
            # Service complete
            entity.record_event("complete_service", self.sim.now, {"resource": self.name})
            self.entities_processed += 1
            
            if proc_id in self.in_service:
                del self.in_service[proc_id]
        
        # Send to output (outside the 'with' block, after release)
        for callback in self.output_callbacks:
            callback(entity)
    
    def _remove_from_queue(self, entity: Entity):
        """Remove entity from queue tracking."""
        if self.queue_discipline == QueueDiscipline.PRIORITY:
            self.queue = [(p, e, t) for p, e, t in self.queue if e.id != entity.id]
        else:
            self.queue = [(e, t) for e, t in self.queue if e.id != entity.id]
    
    def _record_queue_length(self):
        """Record current queue length."""
        self.queue_lengths.append((self.sim.now, len(self.queue)))
    
    def connect(self, callback: Callable[[Entity], None]):
        """Connect output to another primitive's input."""
        self.output_callbacks.append(callback)
    
    def get_stats(self) -> Dict[str, Any]:
        """Return resource pool statistics."""
        avg_wait = self.total_wait_time / self.entities_processed if self.entities_processed > 0 else 0
        
        # Calculate time-weighted average queue length
        if len(self.queue_lengths) > 1:
            total_time = 0
            weighted_length = 0
            for i in range(len(self.queue_lengths) - 1):
                duration = self.queue_lengths[i + 1][0] - self.queue_lengths[i][0]
                weighted_length += self.queue_lengths[i][1] * duration
                total_time += duration
            avg_queue_length = weighted_length / total_time if total_time > 0 else 0
        else:
            avg_queue_length = 0
        
        return {
            "name": self.name,
            "capacity": self.capacity,
            "entities_processed": self.entities_processed,
            "avg_wait_time": avg_wait,
            "avg_queue_length": avg_queue_length,
            "total_wait_time": self.total_wait_time,
            "current_queue_length": len(self.queue)
        }


class Store(Primitive):
    """
    Countable inventory store with put/get operations.
    
    Parameters:
        initial_level: Starting inventory level
        capacity: Maximum inventory (None for unlimited)
    """
    
    def __init__(
        self,
        sim,
        name: str,
        initial_level: int = 0,
        capacity: Optional[int] = None
    ):
        super().__init__(sim, name)
        self.capacity = capacity
        self._level = initial_level
        
        # Simulus store for synchronization
        self.store = sim.store()
        
        # Statistics
        self.total_puts = 0
        self.total_gets = 0
        self.put_amount = 0
        self.get_amount = 0
        self.level_history: List[tuple] = [(0, initial_level)]
        
        # Pending get requests
        self.pending_gets: List[tuple] = []  # (amount, callback, request_time)
    
    def initialize(self):
        """Initialize the store."""
        pass
    
    @property
    def level(self) -> int:
        """Current inventory level."""
        return self._level
    
    def put(self, amount: int = 1, entity: Optional[Entity] = None) -> bool:
        """
        Add inventory to the store.
        
        Args:
            amount: Amount to add
            entity: Optional entity associated with this put
        
        Returns:
            True if successful, False if would exceed capacity
        """
        if self.capacity is not None and self._level + amount > self.capacity:
            return False
        
        self._level += amount
        self.total_puts += 1
        self.put_amount += amount
        self.level_history.append((self.sim.now, self._level))
        
        if entity:
            entity.record_event("store_put", self.sim.now, {"store": self.name, "amount": amount})
        
        # Try to fulfill pending gets
        self._process_pending_gets()
        
        return True
    
    def get(self, amount: int = 1, entity: Optional[Entity] = None, 
            callback: Optional[Callable[[bool, int], None]] = None) -> bool:
        """
        Remove inventory from the store.
        
        Args:
            amount: Amount to remove
            entity: Optional entity associated with this get
            callback: Optional callback(success, amount_received)
        
        Returns:
            True if successful, False if insufficient inventory
        """
        if self._level < amount:
            if callback:
                # Queue the request
                self.pending_gets.append((amount, callback, self.sim.now))
            return False
        
        self._level -= amount
        self.total_gets += 1
        self.get_amount += amount
        self.level_history.append((self.sim.now, self._level))
        
        if entity:
            entity.record_event("store_get", self.sim.now, {"store": self.name, "amount": amount})
        
        if callback:
            callback(True, amount)
        
        return True
    
    def _process_pending_gets(self):
        """Try to fulfill pending get requests."""
        fulfilled = []
        for i, (amount, callback, request_time) in enumerate(self.pending_gets):
            if self._level >= amount:
                self._level -= amount
                self.total_gets += 1
                self.get_amount += amount
                self.level_history.append((self.sim.now, self._level))
                fulfilled.append(i)
                callback(True, amount)
        
        # Remove fulfilled requests (in reverse order)
        for i in reversed(fulfilled):
            self.pending_gets.pop(i)
    
    def get_stats(self) -> Dict[str, Any]:
        """Return store statistics."""
        # Calculate time-weighted average level
        if len(self.level_history) > 1:
            total_time = 0
            weighted_level = 0
            for i in range(len(self.level_history) - 1):
                duration = self.level_history[i + 1][0] - self.level_history[i][0]
                weighted_level += self.level_history[i][1] * duration
                total_time += duration
            avg_level = weighted_level / total_time if total_time > 0 else 0
        else:
            avg_level = self._level
        
        return {
            "name": self.name,
            "current_level": self._level,
            "capacity": self.capacity,
            "total_puts": self.total_puts,
            "total_gets": self.total_gets,
            "avg_level": avg_level,
            "pending_gets": len(self.pending_gets)
        }


class EventScheduler(Primitive):
    """
    General-purpose discrete event scheduler.
    
    Allows scheduling arbitrary events with callbacks.
    """
    
    def __init__(
        self,
        sim,
        name: str
    ):
        super().__init__(sim, name)
        self.events_scheduled = 0
        self.events_executed = 0
        self.event_log: List[Dict[str, Any]] = []
        self.scheduled_events: Dict[int, Any] = {}
    
    def initialize(self):
        """Initialize the scheduler."""
        pass
    
    def schedule(
        self,
        delay: float,
        callback: Callable[..., Any],
        *args,
        **kwargs
    ) -> int:
        """
        Schedule an event to occur after a delay.
        
        Args:
            delay: Time delay before event
            callback: Function to call
            *args, **kwargs: Arguments to callback
        
        Returns:
            Event ID
        """
        self.events_scheduled += 1
        event_id = self.events_scheduled
        
        def wrapped_callback():
            self.events_executed += 1
            self.event_log.append({
                "event_id": event_id,
                "time": self.sim.now,
                "callback": callback.__name__ if hasattr(callback, '__name__') else str(callback)
            })
            callback(*args, **kwargs)
        
        self.sim.sched(wrapped_callback, offset=delay)
        return event_id
    
    def schedule_absolute(
        self,
        time: float,
        callback: Callable[..., Any],
        *args,
        **kwargs
    ) -> int:
        """
        Schedule an event at an absolute time.
        
        Args:
            time: Absolute simulation time
            callback: Function to call
            *args, **kwargs: Arguments to callback
        
        Returns:
            Event ID
        """
        delay = max(0, time - self.sim.now)
        return self.schedule(delay, callback, *args, **kwargs)
    
    def get_stats(self) -> Dict[str, Any]:
        """Return scheduler statistics."""
        return {
            "name": self.name,
            "events_scheduled": self.events_scheduled,
            "events_executed": self.events_executed,
            "pending_events": self.events_scheduled - self.events_executed
        }


class EntityPort:
    """
    Input/Output port for entity flow between templates.
    
    Used to connect templates in a composition. Ports can be:
    - Input ports: Receive entities from upstream templates
    - Output ports: Send entities to downstream templates
    """
    
    def __init__(self, name: str, port_type: str = "input"):
        self.name = name
        self.port_type = port_type  # "input" or "output"
        self.connected_bridge: Optional['Bridge'] = None
        self.entity_buffer: List[Entity] = []
        self.entity_count = 0
    
    def connect(self, bridge: 'Bridge'):
        """Connect this port to a bridge."""
        self.connected_bridge = bridge
    
    def put(self, entity: Entity) -> bool:
        """
        Put an entity into this port (for output ports).
        Returns True if successful.
        """
        if self.port_type != "output":
            raise ValueError(f"Cannot put to input port {self.name}")
        
        self.entity_count += 1
        
        if self.connected_bridge:
            return self.connected_bridge.put(entity)
        else:
            # No connection - buffer locally
            self.entity_buffer.append(entity)
            return True
    
    def get(self, block: bool = True, timeout: Optional[float] = None) -> Optional[Entity]:
        """
        Get an entity from this port (for input ports).
        Returns entity or None if not available.
        """
        if self.port_type != "input":
            raise ValueError(f"Cannot get from output port {self.name}")
        
        if self.connected_bridge:
            return self.connected_bridge.get(block, timeout)
        else:
            # No connection - check local buffer
            if self.entity_buffer:
                return self.entity_buffer.pop(0)
            return None
    
    def peek(self) -> Optional[Entity]:
        """Peek at next entity without removing it."""
        if self.connected_bridge:
            return self.connected_bridge.peek()
        elif self.entity_buffer:
            return self.entity_buffer[0]
        return None
    
    def is_connected(self) -> bool:
        """Check if port is connected to a bridge."""
        return self.connected_bridge is not None
    
    def has_entity(self) -> bool:
        """Check if an entity is available."""
        if self.connected_bridge:
            return self.connected_bridge.has_entity()
        return len(self.entity_buffer) > 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Return port statistics."""
        return {
            "name": self.name,
            "type": self.port_type,
            "connected": self.is_connected(),
            "entity_count": self.entity_count,
            "buffer_size": len(self.entity_buffer)
        }


class Bridge:
    """
    Bridge for inter-template entity communication.
    
    Provides blocking entity passing between templates using Simulus events
    for proper synchronization. Entities are preserved with their state 
    (attributes, history) across template boundaries.
    
    Supports both synchronous (direct) usage and asynchronous (process-based)
    usage within Simulus simulations.
    """
    
    _bridge_counter = 0
    
    def __init__(self, sim, name: Optional[str] = None, capacity: int = 0):
        """
        Initialize a bridge.
        
        Args:
            sim: Simulus simulator instance
            name: Optional bridge name (auto-generated if not provided)
            capacity: Max entities in bridge (0 = unlimited)
        """
        Bridge._bridge_counter += 1
        self.name = name or f"bridge_{Bridge._bridge_counter}"
        self.sim = sim
        self.capacity = capacity if capacity > 0 else float('inf')
        
        # Python list for actual entity storage
        self._entity_queue: List[Entity] = []
        
        # List of processes waiting for entities (for proper synchronization)
        self._waiting_getters: List = []
        
        # Statistics
        self.entities_passed = 0
        self.put_count = 0
        self.get_count = 0
        self.blocked_puts = 0
        self.blocked_gets = 0
    
    def _in_process_context(self) -> bool:
        """Check if we're running inside a Simulus process."""
        return self.sim.cur_process() is not None
    
    def _resume_waiters(self):
        """Resume any processes waiting for entities."""
        for proc in self._waiting_getters:
            if proc is not None and hasattr(proc, 'resume'):
                try:
                    proc.resume()
                except:
                    pass  # Process may already be resumed
        self._waiting_getters.clear()
    
    def put(self, entity: Entity) -> bool:
        """
        Put an entity into the bridge.
        Blocks if bridge is at capacity.
        
        Args:
            entity: Entity to pass
            
        Returns:
            True if successful
        """
        self.put_count += 1
        
        # Record the bridge crossing in entity history
        entity.record_event("bridge_crossing", self.sim.now, {
            "bridge": self.name,
            "direction": "enter"
        })
        
        # Add entity to queue
        self._entity_queue.append(entity)
        self.entities_passed += 1
        
        # Resume any waiting getter processes
        self._resume_waiters()
        
        return True
    
    def get(self, block: bool = True, timeout: Optional[float] = None) -> Optional[Entity]:
        """
        Get an entity from the bridge.
        Blocks until entity available if block=True and in process context.
        
        Args:
            block: If True, block until entity available (only in process context)
            timeout: Maximum time to wait (None = forever)
            
        Returns:
            Entity or None if not available
        """
        self.get_count += 1
        
        # Check if we're in a Simulus process
        in_process = self._in_process_context()
        
        if block and in_process:
            # Blocking get - wait until entity available
            if timeout is not None:
                # Use timeout with polling
                start_time = self.sim.now
                while len(self._entity_queue) == 0:
                    if self.sim.now - start_time >= timeout:
                        return None
                    self.sim.sleep(0.01)
            else:
                # Block until entity available using Simulus sleep/suspend
                while len(self._entity_queue) == 0:
                    self.blocked_gets += 1
                    # Register as waiting and suspend
                    cur_proc = self.sim.cur_process()
                    if cur_proc is not None:
                        self._waiting_getters.append(cur_proc)
                    # Sleep briefly to allow other processes to run
                    # This is cooperative multitasking - put() will resume us
                    self.sim.sleep(0.001)
        elif block and not in_process:
            # Blocking not supported outside process context
            # Just check if available
            if len(self._entity_queue) == 0:
                return None
        else:
            # Non-blocking get
            if len(self._entity_queue) == 0:
                return None
        
        if not self._entity_queue:
            return None
        
        entity = self._entity_queue.pop(0)
        
        entity.record_event("bridge_crossing", self.sim.now, {
            "bridge": self.name,
            "direction": "exit"
        })
        
        return entity
    
    def peek(self) -> Optional[Entity]:
        """Peek at next entity without removing it."""
        if self._entity_queue:
            return self._entity_queue[0]
        return None
    
    def has_entity(self) -> bool:
        """Check if an entity is available in the bridge."""
        return len(self._entity_queue) > 0
    
    def size(self) -> int:
        """Return number of entities currently in bridge."""
        return len(self._entity_queue)
    
    def is_full(self) -> bool:
        """Check if bridge is at capacity."""
        if self.capacity == float('inf'):
            return False
        return len(self._entity_queue) >= self.capacity
    
    def is_empty(self) -> bool:
        """Check if bridge is empty."""
        return len(self._entity_queue) == 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Return bridge statistics."""
        return {
            "name": self.name,
            "capacity": self.capacity if self.capacity != float('inf') else 0,
            "current_size": self.size(),
            "entities_passed": self.entities_passed,
            "put_count": self.put_count,
            "get_count": self.get_count,
            "is_full": self.is_full(),
            "is_empty": self.is_empty()
        }


class EntityFlowManager:
    """
    Manages entity flow for a template with input/output ports.
    
    Handles:
    - Entity generation (if no input connected)
    - Entity disposal (if no output connected)
    - Port management and bridge connections
    """
    
    def __init__(self, sim, name: str):
        self.sim = sim
        self.name = name
        self.input_ports: Dict[str, EntityPort] = {}
        self.output_ports: Dict[str, EntityPort] = {}
        self.bridges: Dict[str, Bridge] = {}
        
        # Entity generation (for first template in chain)
        self.entity_generator: Optional[EntityGenerator] = None
        self.inter_arrival_dist: Optional[Callable[[], float]] = None
        
        # Entity disposal tracking (for last template in chain)
        self.disposed_entities: List[Entity] = []
        self.dispose_callback: Optional[Callable[[Entity], None]] = None
    
    def add_input_port(self, name: str) -> EntityPort:
        """Add an input port."""
        port = EntityPort(name, "input")
        self.input_ports[name] = port
        return port
    
    def add_output_port(self, name: str) -> EntityPort:
        """Add an output port."""
        port = EntityPort(name, "output")
        self.output_ports[name] = port
        return port
    
    def connect_input(self, port_name: str, bridge: Bridge):
        """Connect an input port to a bridge."""
        if port_name not in self.input_ports:
            raise ValueError(f"Input port {port_name} not found")
        self.input_ports[port_name].connect(bridge)
    
    def connect_output(self, port_name: str, bridge: Bridge):
        """Connect an output port to a bridge."""
        if port_name not in self.output_ports:
            raise ValueError(f"Output port {port_name} not found")
        self.output_ports[port_name].connect(bridge)
    
    def set_entity_generator(self, inter_arrival_dist: Callable[[], float],
                            entity_factory: Optional[Callable[[int, float], Entity]] = None):
        """Set up entity generation for when no input is connected."""
        self.inter_arrival_dist = inter_arrival_dist
        self.entity_generator = EntityGenerator(
            self.sim, f"{self.name}_generator", inter_arrival_dist, entity_factory
        )
    
    def enable_generation_if_no_input(self, default_inter_arrival: Callable[[], float]):
        """Enable entity generation if no input ports are connected."""
        has_connected_input = any(p.is_connected() for p in self.input_ports.values())
        
        if not has_connected_input and self.entity_generator is None:
            self.set_entity_generator(default_inter_arrival)
            self.entity_generator.initialize()
    
    def get_input_entity(self, port_name: str, block: bool = True) -> Optional[Entity]:
        """Get an entity from an input port."""
        if port_name not in self.input_ports:
            return None
        return self.input_ports[port_name].get(block)
    
    def put_output_entity(self, port_name: str, entity: Entity) -> bool:
        """Put an entity to an output port."""
        if port_name not in self.output_ports:
            # No output port - dispose entity
            self._dispose_entity(entity)
            return True
        
        port = self.output_ports[port_name]
        if port.is_connected():
            return port.put(entity)
        else:
            # Output not connected - dispose entity
            self._dispose_entity(entity)
            return True
    
    def _dispose_entity(self, entity: Entity):
        """Dispose of an entity (end of chain)."""
        entity.record_event("disposed", self.sim.now)
        self.disposed_entities.append(entity)
        
        if self.dispose_callback:
            self.dispose_callback(entity)
    
    def set_dispose_callback(self, callback: Callable[[Entity], None]):
        """Set callback for entity disposal."""
        self.dispose_callback = callback
    
    def get_stats(self) -> Dict[str, Any]:
        """Return flow manager statistics."""
        return {
            "name": self.name,
            "input_ports": {name: port.get_stats() for name, port in self.input_ports.items()},
            "output_ports": {name: port.get_stats() for name, port in self.output_ports.items()},
            "disposed_entities": len(self.disposed_entities),
            "has_generator": self.entity_generator is not None
        }
