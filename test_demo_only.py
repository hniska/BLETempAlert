#!/usr/bin/env python3
"""Test just the demo functionality without starting the server."""
import asyncio
from unified_state import UnifiedSensorState, SensorConfig
from unified_demo import test_state_functionality, show_simplification_summary

if __name__ == "__main__":
    show_simplification_summary()
    test_state_functionality()
    print("\n✅ Demo test completed successfully!")