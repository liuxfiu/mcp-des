"""
Time Parser Module for MCP-DES

Parses time units from natural language expressions and normalizes them
to seconds for simulation parameters.

All time values are normalized to seconds as the base unit.
"""

import re
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from enum import Enum


class TimeUnit(Enum):
    """Standard time units with conversion factors to seconds."""
    NANOSECOND = ("ns", "nanosecond", "nanoseconds", 1e-9)
    MICROSECOND = ("us", "microsecond", "microseconds", 1e-6)
    MILLISECOND = ("ms", "millisecond", "milliseconds", 0.001)
    SECOND = ("s", "second", "seconds", 1.0)
    MINUTE = ("min", "minute", "minutes", 60.0)
    HOUR = ("h", "hour", "hours", 3600.0)
    DAY = ("d", "day", "days", 86400.0)
    WEEK = ("w", "week", "weeks", 604800.0)
    MONTH = ("mo", "month", "months", 2592000.0)  # 30 days
    YEAR = ("y", "year", "years", 31536000.0)  # 365 days
    
    def __init__(self, short: str, singular: str, plural: str, seconds: float):
        self.short = short
        self.singular = singular
        self.plural = plural
        self.seconds = seconds
    
    @classmethod
    def from_string(cls, text: str) -> Optional["TimeUnit"]:
        """Parse a time unit from a string."""
        text_lower = text.lower().strip()
        for unit in cls:
            if text_lower in (unit.short, unit.singular, unit.plural):
                return unit
        return None
    
    @classmethod
    def get_all_patterns(cls) -> List[str]:
        """Get all possible unit patterns for regex."""
        patterns = []
        for unit in cls:
            patterns.extend([unit.short, unit.singular, unit.plural])
        # Sort by length descending to match longer patterns first
        return sorted(patterns, key=len, reverse=True)


@dataclass
class ParsedTime:
    """Result of parsing a time expression."""
    value: float
    unit: TimeUnit
    original_text: str
    normalized_seconds: float
    
    def to_unit(self, target_unit: TimeUnit) -> float:
        """Convert to a different time unit."""
        return self.normalized_seconds / target_unit.seconds
    
    def to_seconds(self) -> float:
        """Convert to seconds."""
        return self.normalized_seconds


@dataclass
class CompoundTime:
    """A compound time expression (e.g., '2 hours and 30 minutes')."""
    components: List[ParsedTime]
    original_text: str
    
    @property
    def total_seconds(self) -> float:
        """Get total time in seconds."""
        return sum(c.normalized_seconds for c in self.components)
    
    def to_unit(self, target_unit: TimeUnit) -> float:
        """Convert to a different time unit."""
        return self.total_seconds / target_unit.seconds


class TimeParser:
    """
    Parser for time expressions in natural language.
    
    All time values are normalized to seconds as the base unit.
    
    Handles:
    - Simple time units ("5 minutes", "2 hours")
    - Compound expressions ("2 hours and 30 minutes")
    - Rates ("5 per hour", "every 2 minutes")
    """
    
    def __init__(self):
        # Build regex pattern for time units
        unit_patterns = "|".join(re.escape(p) for p in TimeUnit.get_all_patterns())
        
        # Pattern for simple time: "5 minutes", "2.5 hours", "10s"
        self.simple_time_pattern = re.compile(
            rf'(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>{unit_patterns})\b',
            re.IGNORECASE
        )
        
        # Pattern for per-unit rates: "5 per hour", "10/minute"
        self.rate_pattern = re.compile(
            rf'(?P<value>\d+(?:\.\d+)?)\s*(?:per|/)\s*(?P<unit>{unit_patterns})\b',
            re.IGNORECASE
        )
        
        # Pattern for fractional expressions
        unit_patterns_for_frac = "|".join(re.escape(p) for p in TimeUnit.get_all_patterns())
        self.fraction_pattern = re.compile(
            r'(?P<num>\d+)/(?P<den>\d+)\s*(?:of\s+(?:a\s+)?)?(?P<unit>' + unit_patterns_for_frac + r')\b',
            re.IGNORECASE
        )
    
    def parse_simple(self, text: str) -> Optional[ParsedTime]:
        """
        Parse a simple time expression like "5 minutes" or "2 hours".
        
        Args:
            text: Natural language time expression
            
        Returns:
            ParsedTime object or None if no match
        """
        match = self.simple_time_pattern.search(text)
        if match:
            value = float(match.group('value'))
            unit_str = match.group('unit')
            unit = TimeUnit.from_string(unit_str)
            
            if unit:
                return ParsedTime(
                    value=value,
                    unit=unit,
                    original_text=match.group(0),
                    normalized_seconds=value * unit.seconds
                )
        return None
    
    def parse_compound(self, text: str) -> Optional[CompoundTime]:
        """
        Parse a compound time expression like "2 hours and 30 minutes".
        
        Args:
            text: Natural language compound time expression
            
        Returns:
            CompoundTime object or None if no match
        """
        # Find all simple time expressions in the text
        matches = list(self.simple_time_pattern.finditer(text))
        
        if len(matches) >= 2:
            components = []
            for match in matches:
                value = float(match.group('value'))
                unit_str = match.group('unit')
                unit = TimeUnit.from_string(unit_str)
                
                if unit:
                    components.append(ParsedTime(
                        value=value,
                        unit=unit,
                        original_text=match.group(0),
                        normalized_seconds=value * unit.seconds
                    ))
            
            if components:
                return CompoundTime(
                    components=components,
                    original_text=text
                )
        
        return None
    
    def parse_rate(self, text: str) -> Optional[ParsedTime]:
        """
        Parse a rate expression like "5 per hour" or "every 2 minutes".
        
        Returns the inter-arrival time (inverse of rate) in seconds.
        
        Args:
            text: Natural language rate expression
            
        Returns:
            ParsedTime object representing the inter-arrival time
        """
        match = self.rate_pattern.search(text)
        if match:
            rate_value = float(match.group('value'))
            unit_str = match.group('unit')
            unit = TimeUnit.from_string(unit_str)
            
            if unit and rate_value > 0:
                # Convert rate to inter-arrival time
                inter_arrival_seconds = unit.seconds / rate_value
                return ParsedTime(
                    value=inter_arrival_seconds / unit.seconds,
                    unit=unit,
                    original_text=match.group(0),
                    normalized_seconds=inter_arrival_seconds
                )
        
        # Also try "every X units" pattern
        every_pattern = re.compile(
            rf'every\s+(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>{"|".join(re.escape(p) for p in TimeUnit.get_all_patterns())})\b',
            re.IGNORECASE
        )
        match = every_pattern.search(text)
        if match:
            value = float(match.group('value'))
            unit_str = match.group('unit')
            unit = TimeUnit.from_string(unit_str)
            
            if unit:
                return ParsedTime(
                    value=value,
                    unit=unit,
                    original_text=match.group(0),
                    normalized_seconds=value * unit.seconds
                )
        
        return None
    
    def parse_fraction(self, text: str) -> Optional[ParsedTime]:
        """
        Parse a fractional time expression like "1/2 hour" or "3/4 minute".
        
        Args:
            text: Natural language fractional expression
            
        Returns:
            ParsedTime object or None if no match
        """
        match = self.fraction_pattern.search(text)
        if match:
            numerator = float(match.group('num'))
            denominator = float(match.group('den'))
            unit_str = match.group('unit')
            unit = TimeUnit.from_string(unit_str)
            
            if unit and denominator != 0:
                value = numerator / denominator
                return ParsedTime(
                    value=value,
                    unit=unit,
                    original_text=match.group(0),
                    normalized_seconds=value * unit.seconds
                )
        return None
    
    def parse(self, text: str) -> Dict[str, Any]:
        """
        Parse any time expression from text and normalize to seconds.
        
        Tries multiple parsing strategies in order:
        1. Compound expressions (2 hours and 30 minutes)
        2. Fractional expressions (1/2 hour)
        3. Rate expressions (5 per hour)
        4. Simple expressions (5 minutes)
        
        Args:
            text: Natural language time expression
            
        Returns:
            Dictionary with parsing results, always normalized to seconds
        """
        result = {
            "original_text": text,
            "parsed": False,
            "type": None,
            "value_seconds": None,
            "original_value": None,
            "original_unit": None
        }
        
        # Try compound first
        compound = self.parse_compound(text)
        if compound:
            result.update({
                "parsed": True,
                "type": "compound",
                "value_seconds": compound.total_seconds,
                "original_value": compound.total_seconds,
                "original_unit": "seconds",
                "components": [
                    {"value": c.value, "unit": c.unit.singular, "seconds": c.normalized_seconds}
                    for c in compound.components
                ]
            })
            return result
        
        # Try fraction
        fraction = self.parse_fraction(text)
        if fraction:
            result.update({
                "parsed": True,
                "type": "fraction",
                "value_seconds": fraction.normalized_seconds,
                "original_value": fraction.value,
                "original_unit": fraction.unit.singular
            })
            return result
        
        # Try rate
        rate = self.parse_rate(text)
        if rate:
            result.update({
                "parsed": True,
                "type": "rate",
                "value_seconds": rate.normalized_seconds,
                "original_value": rate.value,
                "original_unit": rate.unit.singular,
                "is_inter_arrival": True
            })
            return result
        
        # Try simple
        simple = self.parse_simple(text)
        if simple:
            result.update({
                "parsed": True,
                "type": "simple",
                "value_seconds": simple.normalized_seconds,
                "original_value": simple.value,
                "original_unit": simple.unit.singular
            })
            return result
        
        return result
    
    def parse_to_seconds(self, text: str) -> Optional[float]:
        """
        Parse time expression and return value in seconds.
        
        Args:
            text: Natural language time expression
            
        Returns:
            Time value in seconds, or None if parsing fails
        """
        parsed = self.parse(text)
        if parsed["parsed"]:
            return parsed["value_seconds"]
        return None


# Singleton instance
_default_parser: Optional[TimeParser] = None


def get_parser() -> TimeParser:
    """Get or create the default time parser instance."""
    global _default_parser
    if _default_parser is None:
        _default_parser = TimeParser()
    return _default_parser


def parse_time(text: str) -> Dict[str, Any]:
    """Convenience function to parse a time expression."""
    parser = get_parser()
    return parser.parse(text)


def parse_time_to_seconds(text: str) -> Optional[float]:
    """Convenience function to parse time and return seconds."""
    parser = get_parser()
    return parser.parse_to_seconds(text)
