import asyncio
from asyncpascodevice import AsyncPASCODevice

async def main():
    print("Scanning for PASCO devices...")
    found_devices = await AsyncPASCODevice.scan()
    
    if not found_devices:
        print("No PASCO devices found!")
        return
    
    print("\nDevices Found:")
    for i, device in enumerate(found_devices):
        print(f'{i}: {device.name}')
    
    # Device selection
    selected_device = found_devices[0]
    if len(found_devices) > 1:
        while True:
            try:
                selection = int(input('Select a device (number): '))
                if 0 <= selection < len(found_devices):
                    selected_device = found_devices[selection]
                    break
                print("Invalid selection. Please try again.")
            except ValueError:
                print("Please enter a valid number.")
    
    print(f"\nConnecting to {selected_device.name}...")
    pasco_device = await AsyncPASCODevice.connect(selected_device)
    
    if pasco_device:
        print("Successfully connected!")
        measurements = pasco_device.get_measurement_list()
        print("\nAvailable measurements:", measurements)
        
        print("\nReading data samples:")
        try:
            for _ in range(5):
                for measurement in measurements:
                    value = await pasco_device.async_read_data(measurement)
                    print(f"{measurement}: {value}")
                await asyncio.sleep(1)
        except Exception as e:
            print(f"Error reading data: {e}")
        finally:
            await pasco_device.disconnect()
            print("\nDisconnected from device")
    else:
        print("Failed to connect to device")


if __name__ == "__main__":
    asyncio.run(main())