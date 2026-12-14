# Validation Package

This package captures a reproducible offline feature demonstration, automated tests, a lightweight performance measurement, edge/failure checks, defects addressed and explicit validation limits.

## Reproduce

Run these commands from the `x23` directory using Python 3.12+:

```powershell
python -m unittest discover -s tests -v
python demo.py
python demo.py --output docs\validation\demo_evidence.json
python -m tests.benchmark_feature_slice
python -m compileall -q shared services demo.py tests
```

The unit tests and demo need no third-party package, API credential, Redis, Alpaca or Ollama. The demo uses fixed synthetic quote/analysis/decision data, then calls the same `shared/strategy.py` and `shared/execution.py` helpers used by the Brain and Executor. Its order is simulated and must not be interpreted as a broker submission.

## Test strategy and coverage

| Layer | Tests/checks | Purpose |
|---|---|---|
| Unit — strategy | Confirmed BUY; missing-analysis HOLD; duplicate-position HOLD; stop-loss precedence; no-position SELL HOLD; sell override; rules-disabled pass-through | Validate deterministic policy boundaries and fail-closed behavior. |
| Unit — execution | 95% cash cap; minimum-notional and empty-cash skips; non-positive price rejection; sell quantity/position checks; invalid action and non-finite signal price rejection | Validate sizing and message edge cases before any order client call. |
| Offline integration | Fixed quote + analysis fixture → production strategy helper → validated signal → production sizing helper | Demonstrate a connected feature slice with no external service dependency. |
| Syntax | `compileall` over helpers, services, demo and tests | Catch Python syntax/import-compilation errors without importing external SDKs. |
| Performance | 10,000 iterations of rule evaluation and buy sizing | Establish a local baseline for pure in-process logic only. |

## Results (local run)

- Unit/feature tests: **13 passed, 0 failed**.
- Syntax compilation: **passed**.
- In-process benchmark: **10,000 iterations**; mean **0.011706 ms**, median **0.009200 ms**, p95 **0.011800 ms** in the recorded run.
- Demonstration output: `demo_evidence.json` shows a fixture `BUY` approved by the gate and a simulated 0.0396 ETH order at estimated $100 notional. The order is explicitly labeled simulated.
- Container configuration/build: `docker compose config --quiet` passed and `docker compose build` successfully built the ingestor, brain, executor and analyst images. A `docker run --rm` smoke check imported each service module and shared helpers from each image without credentials.
- Measurement caveat: this is one local Windows/Python 3.14 run, not an isolated benchmark environment. It excludes TensorFlow inference, model training, provider latency, Redis and container overhead.

## Edge cases and failures exercised

- Empty/missing technical analysis: yields `HOLD` rather than an unguarded model action.
- Existing position: blocks a duplicate buy when position guard is enabled.
- Stop-loss threshold boundary: stop loss takes precedence over a model `HOLD`.
- Sell without an open position: remains `HOLD`.
- Sell override without profit or bearish/support-break signals: remains `HOLD`.
- Zero buying power and below-minimum buy notional: no order size is returned.
- Non-positive market price and NaN signal price: rejected.
- `HOLD` signal or unsupported action: rejected by executable signal validation.
- Sell with absent/zero/under-minimum position: no order quantity is returned.

## Defects fixed during validation work

1. Missing-analysis path could proceed without usable indicator data. It now fails closed to `HOLD`.
2. Executor's `else` branch interpreted all non-BUY action values as SELL. Only BUY/SELL signals with a positive finite price are now executable.
3. Both `RULE_OVERRIDE_SELL` and the existing plural alias `RULES_OVERRIDE_SELL` are supported.
4. Docker build context previously excluded shared helpers; all service builds now use the repository root and copy the shared package.
5. Embedded credential literals were removed from the legacy smoke check. The local `.env` file is excluded from Git and preserved only on the workstation.

## Not validated / remaining limitations

- No complete Redis + Alpaca + Ollama end-to-end service start was performed. Container build and import smoke tests do not prove external connectivity or order behavior.
- No real account data, provider traffic, TensorFlow training/inference, or news search was exercised.
- No backtest, holdout accuracy, calibration, strategy return, slippage/fees analysis, or real-time end-to-end latency is reported.
- Brain position API failures are currently treated as no open position; harden this to block BUY when the position state is unknown.
- Redis pub/sub messages are transient. Durable order audit, idempotency, fill reconciliation, health checks and alerting remain outstanding.

The benchmark and evidence can be regenerated with the commands at the top. Do not modify the recorded output by hand; rerun the demo to replace it.
