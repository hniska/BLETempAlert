#!/usr/bin/env python3
"""Test the SSE fix with real-time updates."""
import asyncio
import uvicorn
from unified_state import UnifiedSensorState, SensorConfig
from unified_routes import create_unified_app, set_app_state
import random
import time
from datetime import datetime


async def simulate_realistic_temperature_updates(state: UnifiedSensorState):
    """Simulate realistic temperature changes that you'd see in monitoring."""
    print("Starting realistic temperature simulation...")
    
    # Set initial temperatures
    temps = {"sensor_1": 23.0, "sensor_2": 22.5}
    
    while True:
        try:
            for sensor_id in state.sensors:
                # Gradual temperature drift (like real environment)
                current_temp = temps.get(sensor_id, 23.0)
                
                # Small random walk (+/- 0.1°C per update)
                temp_change = random.uniform(-0.1, 0.1)
                new_temp = current_temp + temp_change
                
                # Keep within realistic bounds
                new_temp = max(15.0, min(35.0, new_temp))
                temps[sensor_id] = new_temp
                
                # Update the state
                await state.update_temperature(sensor_id, new_temp)
                
                print(f"Updated {sensor_id}: {new_temp:.2f}°C")
            
            # Wait 3 seconds between updates (realistic monitoring interval)
            await asyncio.sleep(3)
            
        except Exception as e:
            print(f"Simulation error: {e}")
            await asyncio.sleep(5)


async def run_sse_test():
    """Run the SSE test with realistic simulation."""
    print("=" * 50)
    print("TESTING SSE REAL-TIME UPDATES")
    print("=" * 50)
    
    # Create state with sensors
    state = UnifiedSensorState()
    
    # Add sensors with alert thresholds that will trigger
    config1 = SensorConfig(min_temp=21.0, max_temp=24.0, alert_enabled=True)
    config2 = SensorConfig(min_temp=21.5, max_temp=23.5, alert_enabled=True)
    
    state.add_sensor("sensor_1", "Living Room", config1)
    state.add_sensor("sensor_2", "Bedroom", config2)
    
    # Set up the web application
    app = create_unified_app()
    set_app_state(state)
    
    # Start temperature simulation
    simulation_task = asyncio.create_task(simulate_realistic_temperature_updates(state))
    
    print("\n📊 Temperature simulation started")
    print("🌐 Starting web server...")
    print("🔗 Open http://localhost:8001 in your browser")
    print("\n👀 Watch for:")
    print("   - Real-time temperature updates (every 3 seconds)")
    print("   - Temperature values changing gradually")
    print("   - Alert triggers when temps go outside ranges")
    print("   - No page refresh needed!")
    print("\n⏹️  Press Ctrl+C to stop")
    print("=" * 50)
    
    try:
        config = uvicorn.Config(
            app, 
            host="0.0.0.0", 
            port=8001,  # Different port to avoid conflicts
            log_level="info",
            access_log=True
        )
        server = uvicorn.Server(config)
        await server.serve()
    except KeyboardInterrupt:
        print("\n🛑 Stopping test...")
        simulation_task.cancel()
        try:
            await simulation_task
        except asyncio.CancelledError:
            pass
        print("✅ Test stopped")


if __name__ == "__main__":
    asyncio.run(run_sse_test())