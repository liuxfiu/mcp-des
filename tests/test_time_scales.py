"""
Tests for time parsing in MCP-DES.

Tests time unit parsing and conversion.
"""

import pytest
from mcp_des.time_parser import (
    TimeParser, TimeUnit, ParsedTime, CompoundTime,
    parse_time, parse_time_to_seconds
)


class TestTimeUnitParsing:
    """Test parsing of individual time units."""
    
    def test_parse_simple_seconds(self):
        """Test parsing simple seconds expression."""
        parser = TimeParser()
        result = parser.parse_simple("5 seconds")
        assert result is not None
        assert result.value == 5.0
        assert result.unit == TimeUnit.SECOND
        assert result.normalized_seconds == 5.0
    
    def test_parse_simple_minutes(self):
        """Test parsing simple minutes expression."""
        parser = TimeParser()
        result = parser.parse_simple("10 minutes")
        assert result is not None
        assert result.value == 10.0
        assert result.unit == TimeUnit.MINUTE
        assert result.normalized_seconds == 600.0
    
    def test_parse_simple_hours(self):
        """Test parsing simple hours expression."""
        parser = TimeParser()
        result = parser.parse_simple("2 hours")
        assert result is not None
        assert result.value == 2.0
        assert result.unit == TimeUnit.HOUR
        assert result.normalized_seconds == 7200.0
    
    def test_parse_simple_days(self):
        """Test parsing simple days expression."""
        parser = TimeParser()
        result = parser.parse_simple("3 days")
        assert result is not None
        assert result.value == 3.0
        assert result.unit == TimeUnit.DAY
        assert result.normalized_seconds == 259200.0
    
    def test_parse_decimal_value(self):
        """Test parsing decimal time values."""
        parser = TimeParser()
        result = parser.parse_simple("2.5 minutes")
        assert result is not None
        assert result.value == 2.5
        assert result.normalized_seconds == 150.0
    
    def test_parse_abbreviated_units(self):
        """Test parsing abbreviated time units."""
        parser = TimeParser()
        
        result = parser.parse_simple("5s")
        assert result is not None
        assert result.unit == TimeUnit.SECOND
        
        result = parser.parse_simple("10min")
        assert result is not None
        assert result.unit == TimeUnit.MINUTE
        
        result = parser.parse_simple("2h")
        assert result is not None
        assert result.unit == TimeUnit.HOUR
    
    def test_parse_milliseconds(self):
        """Test parsing milliseconds."""
        parser = TimeParser()
        result = parser.parse_simple("500 milliseconds")
        assert result is not None
        assert result.unit == TimeUnit.MILLISECOND
        assert result.normalized_seconds == 0.5


class TestCompoundTimeParsing:
    """Test parsing of compound time expressions."""
    
    def test_parse_compound_hours_minutes(self):
        """Test parsing compound hours and minutes."""
        parser = TimeParser()
        result = parser.parse_compound("2 hours and 30 minutes")
        assert result is not None
        assert len(result.components) == 2
        assert result.total_seconds == 9000.0  # 2*3600 + 30*60
    
    def test_parse_compound_with_plus(self):
        """Test parsing compound with plus sign."""
        parser = TimeParser()
        result = parser.parse_compound("1 hour + 15 minutes")
        assert result is not None
        assert result.total_seconds == 4500.0  # 3600 + 900


class TestTimeParserConvenience:
    """Test convenience functions."""
    
    def test_parse_time_function(self):
        """Test the parse_time convenience function."""
        result = parse_time("5 minutes")
        assert result is not None
        # Result is a dict with parsed time info
        assert result["original_value"] == 5.0
        assert result["original_unit"] == "minute"
        assert result["value_seconds"] == 300.0
    
    def test_parse_time_to_seconds(self):
        """Test parse_time_to_seconds function."""
        result = parse_time_to_seconds("2 hours")
        assert result == 7200.0
        
        result = parse_time_to_seconds("30 minutes")
        assert result == 1800.0


class TestTimeUnitConversions:
    """Test time unit conversions."""
    
    def test_unit_conversions(self):
        """Test conversion between time units."""
        # 1 hour = 60 minutes = 3600 seconds
        assert TimeUnit.HOUR.seconds == 3600.0
        assert TimeUnit.MINUTE.seconds == 60.0
        assert TimeUnit.SECOND.seconds == 1.0
        
        # 1 day = 24 hours
        assert TimeUnit.DAY.seconds == 86400.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
