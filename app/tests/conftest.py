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
    # Fall back to FakeRedis when no local Redis daemon is running so tests stay isolated and runnable offline.
    try:
        test_client = redis.Redis(host=host, port=6379, db=15, socket_connect_timeout=1.0)
        test_client.ping()
        test_client.flushdb()
    except (redis.exceptions.ConnectionError, redis.exceptions.TimeoutError):
        import fakeredis
        test_client = fakeredis.FakeRedis(decode_responses=False)
        test_client.flushdb()

    orig_client = main_mod.redis_client
    main_mod.redis_client = test_client

    yield

    test_client.flushdb()
    main_mod.redis_client = orig_client
