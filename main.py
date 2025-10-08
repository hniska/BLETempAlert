import asyncio
import signal
import sys
import logging
import argparse

from fasthtml.common import fast_app, setup_toasts, serve
from starlette.staticfiles import StaticFiles
from pathlib import Path

from device_utils import initialize_device_class
from state_manager import state
import routes

logger = logging.getLogger(__name__)

async def cleanup():
    """Cleanup function to disconnect device and stop monitoring"""
    logger.info("Starting cleanup...")
    
    # Signal shutdown to all tasks
    state._shutdown_event.set()
    
    # Stop monitoring
    state.monitoring = False
    
    # Cancel all active tasks
    tasks = list(state.active_tasks)
    if tasks:
        for task in tasks:
            if not task.done():
                task.cancel()
        
        await asyncio.gather(*tasks, return_exceptions=True)
    
    # Close database connection
    if state.db_manager:
        await state.db_manager.close()
    
    # Disconnect device
    await state.disconnect_current_device()
    
    logger.info("Cleanup completed")

def signal_handler(sig, frame):
    """Handle shutdown signals"""
    logger.info(f"Received signal {sig}")
    
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
    async def shutdown():
        await cleanup()
        loop.stop()
    
    try:
        if loop.is_running():
            loop.create_task(shutdown())
        else:
            loop.run_until_complete(cleanup())
    except Exception as e:
        logger.error(f"Error during cleanup: {str(e)}", exc_info=True)
    finally:
        logger.info("Shutting down...")
        sys.exit(0)


# Parse arguments first
parser = argparse.ArgumentParser(description="Temperature Monitor")
parser.add_argument(
    "--test-mode", 
    action="store_true",
    help="Run in test mode with simulated device"
)
args, _ = parser.parse_known_args()

# Initialize device class at global scope
initialize_device_class(args.test_mode)

# Create app after device initialization
app, rt = fast_app()

# Initialize toasts
setup_toasts(app)

# Add static file handling
app.mount("/static", StaticFiles(directory=Path("static")), name="static")

# Register routes at global scope
routes.register_routes(rt)

def main():
    # Add at the start of the file after imports
    logging.basicConfig(
        level=logging.INFO,  # Changed from DEBUG to INFO
        format='%(asctime)s - %(name)s - %(levelname)s - %(funcName)s - %(message)s'
    )
    # Set bleak backend logging to WARNING level for all platforms
    logging.getLogger('bleak.backends').setLevel(logging.WARNING)
    # Additional specific loggers for different platforms
    logging.getLogger('bleak.backends.bluezdbus.manager').setLevel(logging.WARNING)  # Linux
    logging.getLogger('bleak.backends.winrt').setLevel(logging.WARNING)  # Windows
    # Set watchfiles logging to WARNING
    logging.getLogger('watchfiles.main').setLevel(logging.WARNING)

    # Reduce database logging verbosity
    logging.getLogger('aiosqlite').setLevel(logging.WARNING)  # Suppress aiosqlite DEBUG logs
    logging.getLogger('database_manager').setLevel(logging.INFO)  # Keep INFO level for database
    logging.getLogger('monitoring').setLevel(logging.INFO)  # Reduce monitoring debug spam
    
    # Suppress HTTP client debug logs
    logging.getLogger('httpcore').setLevel(logging.WARNING)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore.connection').setLevel(logging.WARNING)
    logging.getLogger('httpcore.http11').setLevel(logging.WARNING)

    # Register signal handlers with platform check
    if sys.platform != 'win32':  # POSIX systems (Linux, macOS)
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    else:  # Windows
        # Windows doesn't support SIGTERM
        signal.signal(signal.SIGINT, signal_handler)
        
        # Add Windows-specific console handler if available
        try:
            import win32api
            def windows_handler(ctrl_type):
                if ctrl_type in (0, 2):  # CTRL_C_EVENT or CTRL_CLOSE_EVENT
                    signal_handler(signal.SIGINT, None)
                    return True
                return False
            win32api.SetConsoleCtrlHandler(windows_handler, True)
            logger.info("Windows console control handler registered")
        except ImportError:
            logger.warning("win32api not available, Windows console handler not registered")
    
    # Start the server
    logger.info(f"Starting server in {'test' if args.test_mode else 'normal'} mode")
    serve()

if __name__ == "__main__":
    main()
