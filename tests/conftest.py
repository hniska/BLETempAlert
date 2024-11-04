import pytest
import asyncio
import warnings
import pytest_asyncio

# Filter out specific deprecation warnings
warnings.filterwarnings(
    "ignore",
    category=DeprecationWarning,
    message="There is no current event loop"
)
warnings.filterwarnings(
    "ignore",
    category=DeprecationWarning,
    message="'audioop' is deprecated"
)

@pytest.fixture(scope="session")
def event_loop_policy():
    """Fixture that provides the default event loop policy"""
    return asyncio.get_event_loop_policy()

@pytest_asyncio.fixture
async def event_loop(event_loop_policy):
    """Create and provide a new event loop for each test case"""
    loop = event_loop_policy.new_event_loop()
    asyncio.set_event_loop(loop)
    yield loop
    loop.close()