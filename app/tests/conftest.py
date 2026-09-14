import os
import pytest
import redis

@pytest.fixture(scope="session", autouse=True)
def setup_test_redis_isolation():
    """
    Ensures tests run against an isolated Redis database (DB 15),
    preventing any test execution from touching or clearing production/development
    user search history or quota counters on DB 0.
    """
    import app.main as main_mod
    
    host = os.getenv('REDIS_HOST', 'localhost')
    test_client = redis.Redis(host=host, port=6379, db=15)
    
    # Save original client
    orig_client = main_mod.redis_client
    
    # Inject isolated DB 15 client
    main_mod.redis_client = test_client
    test_client.flushdb()
    
    yield
    
    # Clean up test DB after tests and restore
    test_client.flushdb()
    main_mod.redis_client = orig_client
