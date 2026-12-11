from common.resilience import CircuitBreaker


def test_circuit_breaker_lifecycle():
    t = [0.0]
    cb = CircuitBreaker("svc", failure_threshold=3, recovery_timeout=10, clock=lambda: t[0])
    for _ in range(3):
        assert cb.allow()
        cb.failure()
    assert cb.state == "OPEN" and not cb.allow()      # fail fast while open
    t[0] = 11
    assert cb.allow() and cb.state == "HALF_OPEN"      # one probe allowed
    assert not cb.allow()                              # ...but only one
    cb.failure()
    assert cb.state == "OPEN"                          # failed probe re-opens
    t[0] = 25
    assert cb.allow()
    cb.success()
    assert cb.state == "CLOSED" and cb.allow()
