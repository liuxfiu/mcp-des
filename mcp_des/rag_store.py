"""
RAG (Retrieval-Augmented Generation) for MCP-DES

Provides dynamic example retrieval based on description similarity.
"""

import os
import json
import numpy as np
from typing import List, Dict, Any, Tuple
from dataclasses import dataclass

# Try to use sentence-transformers for embeddings
try:
    from sentence_transformers import SentenceTransformer
    SENTENCE_TRANSFORMERS_AVAILABLE = True
except ImportError:
    SENTENCE_TRANSFORMERS_AVAILABLE = False

# Fallback to simple keyword-based similarity if sentence-transformers not available
import re
from collections import Counter


@dataclass
class SimulationExample:
    """A simulation example for RAG."""
    description: str
    model_type: str
    parameters: Dict[str, Any]
    reasoning: str = ""
    
    def to_prompt_text(self) -> str:
        """Convert to text for inclusion in prompt."""
        params_str = ", ".join([f"{k}={v}" for k, v in self.parameters.items()])
        return f'"{self.description}"\n→ Model: {self.model_type}\n→ {params_str}'


class SimpleEmbeddingModel:
    """Simple keyword-based embedding model (fallback)."""
    
    def __init__(self):
        self.vocab = {}
        self.vocab_size = 0
    
    def _tokenize(self, text: str) -> List[str]:
        """Simple tokenization."""
        # Lowercase, remove punctuation, split
        text = re.sub(r'[^\w\s]', ' ', text.lower())
        return text.split()
    
    def encode(self, texts: List[str]) -> np.ndarray:
        """Create bag-of-words embeddings."""
        if isinstance(texts, str):
            texts = [texts]
        
        # Build vocabulary
        all_tokens = set()
        for text in texts:
            all_tokens.update(self._tokenize(text))
        
        self.vocab = {token: idx for idx, token in enumerate(sorted(all_tokens))}
        self.vocab_size = len(self.vocab)
        
        # Create embeddings
        embeddings = []
        for text in texts:
            tokens = self._tokenize(text)
            token_counts = Counter(tokens)
            
            embedding = np.zeros(self.vocab_size)
            for token, count in token_counts.items():
                if token in self.vocab:
                    embedding[self.vocab[token]] = count
            
            # Normalize
            norm = np.linalg.norm(embedding)
            if norm > 0:
                embedding = embedding / norm
            
            embeddings.append(embedding)
        
        return np.array(embeddings)


class RAGExampleStore:
    """Store and retrieve simulation examples using RAG."""
    
    def __init__(self, embedding_model_name: str = None):
        """
        Initialize RAG store.
        
        Args:
            embedding_model_name: Name of sentence-transformers model, or None for simple fallback
        """
        self.examples: List[SimulationExample] = []
        self.embeddings: np.ndarray = None
        
        # Initialize embedding model
        if embedding_model_name and SENTENCE_TRANSFORMERS_AVAILABLE:
            try:
                self.embedding_model = SentenceTransformer(embedding_model_name)
                print(f"[RAG] Using sentence-transformers: {embedding_model_name}")
            except Exception as e:
                print(f"[RAG] Failed to load {embedding_model_name}: {e}")
                self.embedding_model = SimpleEmbeddingModel()
                print("[RAG] Using simple keyword-based embeddings")
        else:
            self.embedding_model = SimpleEmbeddingModel()
            if not SENTENCE_TRANSFORMERS_AVAILABLE:
                print("[RAG] sentence-transformers not available, using simple embeddings")
            else:
                print("[RAG] Using simple keyword-based embeddings")
    
    def add_examples(self, examples: List[SimulationExample]):
        """Add examples to the store."""
        self.examples.extend(examples)
        # Recompute embeddings
        self._compute_embeddings()
    
    def _compute_embeddings(self):
        """Compute embeddings for all examples."""
        if not self.examples:
            return
        
        descriptions = [ex.description for ex in self.examples]
        self.embeddings = self.embedding_model.encode(descriptions)
    
    def search(self, query: str, k: int = 3) -> List[Tuple[SimulationExample, float]]:
        """
        Search for most similar examples.
        
        Args:
            query: Query description
            k: Number of results to return
            
        Returns:
            List of (example, similarity_score) tuples
        """
        if not self.examples:
            return []
        
        # Compute query embedding
        query_embedding = self.embedding_model.encode([query])
        
        # Compute similarities (cosine similarity)
        similarities = np.dot(self.embeddings, query_embedding.T).flatten()
        
        # Get top-k indices
        top_k_indices = np.argsort(similarities)[-k:][::-1]
        
        # Return examples with scores
        results = []
        for idx in top_k_indices:
            results.append((self.examples[idx], float(similarities[idx])))
        
        return results
    
    def get_prompt_context(self, query: str, k: int = 3) -> str:
        """
        Get formatted prompt context with similar examples.
        
        Args:
            query: Query description
            k: Number of examples to include
            
        Returns:
            Formatted prompt text with examples
        """
        results = self.search(query, k)
        
        if not results:
            return ""
        
        lines = ["Here are similar simulation examples:\n"]
        
        for i, (example, score) in enumerate(results, 1):
            lines.append(f"Example {i} (similarity: {score:.2f}):")
            lines.append(example.to_prompt_text())
            lines.append("")
        
        return "\n".join(lines)
    
    def save(self, filepath: str):
        """Save examples to JSON file."""
        data = [
            {
                "description": ex.description,
                "model_type": ex.model_type,
                "parameters": ex.parameters,
                "reasoning": ex.reasoning
            }
            for ex in self.examples
        ]
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
    
    def load(self, filepath: str):
        """Load examples from JSON file."""
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        self.examples = [
            SimulationExample(
                description=item["description"],
                model_type=item["model_type"],
                parameters=item["parameters"],
                reasoning=item.get("reasoning", "")
            )
            for item in data
        ]
        
        self._compute_embeddings()
        print(f"[RAG] Loaded {len(self.examples)} examples from {filepath}")


def create_default_examples() -> List[SimulationExample]:
    """Create a default set of simulation examples."""
    examples = [
        # GGcQueue examples (replaces MMcQueue with support for arbitrary distributions)
        SimulationExample(
            description="A coffee shop with 2 baristas serving 10 customers per hour, taking 5 minutes each",
            model_type="GGcQueue",
            parameters={"num_servers": 2, "arrival_rate": 0.167, "service_rate": 0.2},
            reasoning="2 baristas = 2 servers, 10/hour = 0.167/min, 5min = 0.2/min rate"
        ),
        SimulationExample(
            description="A call center with 5 agents handling 50 calls per hour, 6 minute average handle time",
            model_type="GGcQueue",
            parameters={"num_servers": 5, "arrival_rate": 0.833, "service_rate": 0.167},
            reasoning="5 agents = 5 servers, 50/hour = 0.833/min, 6min = 0.167/min rate"
        ),
        SimulationExample(
            description="A hospital emergency room with 3 doctors treating 20 patients per hour, 9 minutes per patient",
            model_type="GGcQueue",
            parameters={"num_servers": 3, "arrival_rate": 0.333, "service_rate": 0.111},
            reasoning="3 doctors = 3 servers, 20/hour = 0.333/min, 9min = 0.111/min rate"
        ),
        SimulationExample(
            description="An airport security checkpoint with 4 lanes processing 120 passengers per hour, 2 minutes per passenger",
            model_type="GGcQueue",
            parameters={"num_servers": 4, "arrival_rate": 2.0, "service_rate": 0.5},
            reasoning="4 lanes = 4 servers, 120/hour = 2/min, 2min = 0.5/min rate"
        ),
        # GGcQueue with non-exponential distributions
        SimulationExample(
            description="A factory with deterministic 5-minute processing time per part",
            model_type="GGcQueue",
            parameters={"num_servers": 1, "arrival_rate": 0.1, "service_dist": {"type": "deterministic", "value": 5}},
            reasoning="Deterministic service time of exactly 5 minutes per part"
        ),
        
        # InventorySystem examples
        SimulationExample(
            description="A warehouse with initial stock of 1000, reorder point at 200, order up to 1200, 5 day lead time",
            model_type="InventorySystem",
            parameters={"initial_level": 1000, "reorder_point": 200, "order_up_to": 1200, "lead_time": 5},
            reasoning="Stock management with (s,S) policy"
        ),
        SimulationExample(
            description="A pharmacy with 500 units initial inventory, reorder at 100, target 600, 3 day delivery",
            model_type="InventorySystem",
            parameters={"initial_level": 500, "reorder_point": 100, "order_up_to": 600, "lead_time": 3},
            reasoning="Medication inventory with reorder point policy"
        ),
        SimulationExample(
            description="A retail store stocking 200 items, reorder when 50 left, order up to 250, 7 day supplier lead time",
            model_type="InventorySystem",
            parameters={"initial_level": 200, "reorder_point": 50, "order_up_to": 250, "lead_time": 7},
            reasoning="Retail inventory management"
        ),
        
        # AssemblyStation examples
        SimulationExample(
            description="A manufacturing line assembling 4 components into a product, taking 15 minutes per assembly",
            model_type="AssemblyStation",
            parameters={"num_inputs": 4, "assembly_time": 15},
            reasoning="Multi-component assembly process"
        ),
        SimulationExample(
            description="An electronics factory combining 6 parts into a circuit board, 10 minute assembly time",
            model_type="AssemblyStation",
            parameters={"num_inputs": 6, "assembly_time": 10},
            reasoning="Electronics assembly with multiple components"
        ),
        
        # Multi-stage examples
        SimulationExample(
            description="A hospital with triage by 2 nurses taking 5 minutes, then treatment by 3 doctors taking 20 minutes, 15 patients per hour",
            model_type="GGcQueue",
            parameters={"triage_servers": 2, "triage_service_rate": 0.2, "treatment_servers": 3, "treatment_service_rate": 0.05, "arrival_rate": 0.25},
            reasoning="Two-stage: triage (2 nurses, 5min) then treatment (3 doctors, 20min)"
        ),
        
        # LoadBalancer examples
        SimulationExample(
            description="A cloud computing cluster distributing requests to 8 servers using round-robin, 100ms processing time",
            model_type="LoadBalancer",
            parameters={"num_targets": 8, "strategy": "round_robin", "service_rate": 600},
            reasoning="Load balancing across 8 servers with round-robin distribution"
        ),
        
        # JobRouter examples
        SimulationExample(
            description="A job shop routing urgent jobs to fast track and standard jobs to normal processing",
            model_type="JobRouter",
            parameters={"routing_attribute": "priority"},
            reasoning="Priority-based job routing"
        ),
    ]
    
    return examples


# Global RAG store instance
_rag_store = None

def get_rag_store() -> RAGExampleStore:
    """Get or create global RAG store."""
    global _rag_store
    if _rag_store is None:
        _rag_store = RAGExampleStore()
        # Add default examples
        examples = create_default_examples()
        _rag_store.add_examples(examples)
        print(f"[RAG] Initialized with {len(examples)} default examples")
    return _rag_store
