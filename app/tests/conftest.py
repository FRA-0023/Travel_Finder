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
    # ARCHITETTURA: Fallback deterministico a FakeRedis se il demone Redis locale non è attivo.
    # Garantisce isolamento ermetico dei test sia dentro container Docker che su host locale.
    try:
        test_client = redis.Redis(host=host, port=6379, db=15, socket_connect_timeout=1.0)
        test_client.ping()
        test_client.flushdb()
    except (redis.exceptions.ConnectionError, redis.exceptions.TimeoutError):
        import fakeredis
        test_client = fakeredis.FakeRedis(decode_responses=False)
        test_client.flushdb()

    # Save original client
    orig_client = main_mod.redis_client

    # Inject isolated DB 15 / FakeRedis client
    main_mod.redis_client = test_client

    yield

    # Clean up test DB after tests and restore
    test_client.flushdb()
    main_mod.redis_client = orig_client
