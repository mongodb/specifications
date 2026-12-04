# OpenTelemetry Tests

______________________________________________________________________

## Testing

### Automated Tests

The YAML and JSON files in this directory are platform-independent tests meant to exercise a driver's implementation of
the OpenTelemetry specification. These tests utilize the
[Unified Test Format](../../unified-test-format/unified-test-format.md).

For each test, create a MongoClient, configure it to enable tracing.

```yaml
createEntities:
  - client:
      id: client0
      observeTracingMessages:
        enableCommandPayload: true
```

These tests require the ability to collect tracing [spans](../open-telemetry.md) data in a structured form as described
in the
[Unified Test Format specification.expectTracingMessages](../../unified-test-format/unified-test-format.md#expectTracingMessages).
For example the Java driver uses [Micrometer](https://jira.mongodb.org/browse/JAVA-5732) to collect tracing spans.

```yaml
expectTracingMessages:
  client: client0
  ignoreExtraSpans: false
  spans:
   ...
```

### Prose Tests

*Test 1: Tracing Enable/Disable via Environment Variable*

1. Set the environment variable `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED` to `false`.
2. Create a `MongoClient` without explicitly enabling tracing.
3. Perform a database operation (e.g., `find()` on a test collection).
4. Assert that no OpenTelemetry tracing spans are emitted for the operation.
5. Set the environment variable `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED` to `true`.
6. Create a new `MongoClient` without explicitly enabling tracing.
7. Perform the same database operation.
8. Assert that OpenTelemetry tracing spans are emitted for the operation.

*Test 2: Command Payload Emission via Environment Variable*

1. Set the environment variable `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED` to `true`.
2. Set the environment variable `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_QUERY_TEXT_MAX_LENGTH` to a positive integer
    (e.g., 1024).
3. Create a `MongoClient` without explicitly enabling command payload emission.
4. Perform a database operation (e.g., `find()`).
5. Assert that the emitted tracing span includes the `db.query.text` attribute.
6. Unset the environment variable `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_QUERY_TEXT_MAX_LENGTH`.
7. Create a new `MongoClient`.
8. Perform the same database operation.
9. Assert that the emitted tracing span does not include the `db.query.text` attribute.

*Test 3: `getMore` inside a `withTransaction` callback nests under the transaction span*

This test covers the convenient transaction API. The core transaction API case is covered by the unified test
[tests/transaction/get_more.yml](transaction/get_more.yml).

This test requires a replica set or a sharded cluster running server version 4.4 or later, matching the existing
convenient transaction API fixture [tests/transaction/convenient.yml](transaction/convenient.yml).

1. Create a `MongoClient` with tracing enabled.
2. Insert three documents into a test collection.
3. Start a session and call `withTransaction`. In the callback, create a cursor over that collection with `find` and a
    `batchSize` of `2`, then iterate the cursor until it is exhausted. This sends exactly one `getMore` inside the
    transaction.
4. Assert that a `transaction` span was emitted, and that both the `find` operation span and the `getMore` operation
    span are nested directly under it.
5. Assert that the `getMore` operation span is a sibling of the `find` operation span, and is not nested under it.

*Test 4: `getMore` records the cursor id it sent, not the cursor id returned*

The unified fixtures assert `db.mongodb.cursor_id: { $$gte: 1 }`, which rules out the `0` the reply carries. This test
asserts the stronger claim that the value equals the id the driver sent, which no matching operator can express.

1. Create a `MongoClient` with tracing enabled.
2. Insert three documents into a test collection.
3. Create a cursor over that collection with `find` and a `batchSize` of `2`. Consume the first batch, then record the
    cursor id before iterating further.
4. Iterate the cursor until it is exhausted. This sends exactly one `getMore`, and the server's reply to that `getMore`
    returns a cursor id of `0`.
5. Assert that both the `getMore` operation span and the `getMore` command span have a `db.mongodb.cursor_id` attribute
    whose value equals the cursor id recorded in step 3.

*Test 5: `error.type` is the exception class name for a non-server error*

The unified fixture [tests/operation/error_type.yml](operation/error_type.yml) asserts that `error.type` is a string on
both the command and operation spans for a non-server error, but matching cannot compare two observed attributes. This
test asserts the value the fixture cannot: `error.type` equals the `exception.type` recorded on the same span, the
exception class name.

1. Create a `MongoClient` with tracing enabled and `retryReads` disabled.
2. Configure a `failCommand` fail point on `find` with `closeConnection: true`.
3. Call `find` on a test collection and let it fail.
4. Assert that the command span's `error.type` attribute equals its `exception.type` attribute.
5. Assert that the operation span's `error.type` attribute equals its `exception.type` attribute.

*Test 6: `error.type` on the operation span is the exception class name for a server error*

The unified fixture's server-error case asserts only that the operation span's `error.type` is a string, since matching
cannot compare one observed attribute against another, or assert that it differs from the command span's server error
code. The specification recommends that the operation span's `error.type` be the exception class name, not the server
error code. This test asserts both.

1. Create a `MongoClient` with tracing enabled.
2. Configure a `failCommand` fail point on `find` with a non-retryable `errorCode`.
3. Call `find` on a test collection and let it fail.
4. Assert that the operation span's `error.type` attribute equals its `exception.type` attribute, and that both differ
    from the `db.response.status_code` attribute on the `find` command span.

#### Server Trace Context Propagation

The following tests verify that servers join the driver's distributed trace (see
[Propagating Trace Context to the Server](../open-telemetry.md#propagating-trace-context-to-the-server)). Server-created
spans are only observable through the server's OpenTelemetry file exporter, which writes spans as OTLP JSON — one export
batch per line (NDJSON) — to a directory on the server's filesystem. There is no wire protocol to retrieve them: the
test runner reads the files directly and therefore must share a filesystem with the server.

These tests require:

- A MongoDB 9.0+ (`maxWireVersion` >= 29) deployment compiled with OpenTelemetry support, started with the OpenTelemetry
    file exporter configured. [drivers-evergreen-tools](https://github.com/mongodb-labs/drivers-evergreen-tools)
    provisions this when orchestration is started with `OTEL=1`, and communicates the trace directory to the test suite
    via the `OTEL_TRACE_DIR` environment variable (see `.evergreen/orchestration/README.md` in that repository). Enable
    `OTEL` only in a dedicated task or variant pinned to a 9.0+ server.
- Skip these tests when `OTEL_TRACE_DIR` is unset or empty. This covers every environment that did not opt in; drivers
    do not need any further environment detection.

Reading server spans:

- Read all files recursively under `OTEL_TRACE_DIR` (each cluster member writes to its own per-port subdirectory). Parse
    each line as an OTLP JSON export batch and collect the spans from `resourceSpans[].scopeSpans[].spans[]`. `traceId`,
    `spanId`, and `parentSpanId` are lowercase hex strings.
- Spans are batched (default flush interval 1000 ms), so poll with a generous timeout (e.g. 30 seconds) rather than
    sleeping once.
- Select only spans whose `traceId` matches a span emitted by the test's own `MongoClient`; the directory may contain
    spans from other tests or from the server's internal sampling.

*Test 7: Server spans join the driver's trace*

1. Create a `MongoClient` with tracing enabled, connected to the deployment described above.
2. Perform an `insertOne` operation on a test collection and record the driver's **command span** for the resulting
    `insert` command (its `traceId` and `spanId`).
3. Poll `OTEL_TRACE_DIR` until a server span appears whose `traceId` equals the command span's `traceId`, or the timeout
    elapses.
4. Assert that exactly one such server span exists for the `insert` command and that its `parentSpanId` equals the
    driver command span's `spanId`.

*Test 8: One server span per retry attempt*

This test uses a retryable read so that it runs on all topologies, including standalone (retryable writes require a
replica set or sharded cluster).

1. Create a `MongoClient` with tracing enabled and retryable reads enabled (the default).

2. Configure the following failpoint (on sharded clusters, configure it on the same `mongos` the client is connected
    to):

    ```javascript
    {
        configureFailPoint: "failCommand",
        mode: { times: 1 },
        data: {
            failCommands: ["find"],
            errorCode: 91           // ShutdownInProgress (retryable)
        }
    }
    ```

3. Perform a `find` operation and assert it succeeds. Record the driver's command spans for both `find` attempts (the
    failed first attempt and the successful retry); assert they share one `traceId` and have distinct `spanId` values.

4. Poll `OTEL_TRACE_DIR` for server spans with that `traceId`.

5. Assert that there are exactly two server spans whose `parentSpanId` is one of the two command span `spanId`s, and
    that each attempt's command span has exactly one such child (i.e. the server spans are parented per attempt, not
    both under one span).

6. Disable the failpoint.

*Test 9: No trace context for authentication and monitoring commands*

1. Create a `MongoClient` with tracing enabled against a deployment that requires authentication.
2. Perform a `find` operation on a test collection, so that connection handshakes, authentication (e.g.
    `saslStart`/`saslContinue`), and server monitoring (`hello`) have all occurred.
3. Record the set of `traceId` values of every span emitted by the driver.
4. Poll `OTEL_TRACE_DIR` until the server span for the `find` command appears (this bounds the wait for the remaining
    assertions), then collect all server spans whose `traceId` is in the recorded set.
5. Assert that no collected server span corresponds to an authentication or monitoring command (`hello`, legacy hello,
    `saslStart`, `saslContinue`, `authenticate`): the driver attaches no trace context to those commands, so any server
    spans they produce cannot join the driver's traces.

> [!NOTE]
> The server may create spans for commands the driver did not trace (head-based sampling applies server-side too).
> Assertions are therefore always made on the join between driver `traceId`s and server spans, never on the raw contents
> of the trace directory.

#### Log Message Correlation

These tests verify [Correlating Log Messages with Traces](../open-telemetry.md#correlating-log-messages-with-traces).
They require command, server selection, and connection logging; Test 13 also requires topology logging. Drivers that
provide both a synchronous and an asynchronous API run these tests through both. They also require the ability to
capture log message data in a structured form, as described in the
[Unified Test Format specification](../../unified-test-format/unified-test-format.md#expectedLogMessage), and to collect
spans as described in [Automated Tests](#automated-tests) above.

Before each test:

1. Enable tracing with a span collector the test can read.
2. Capture the driver's log messages.
3. A driver that [logs through a framework](../open-telemetry.md#logging-through-a-framework) installs a log handler,
    formatter, or log-correlation integration that records the current span when each message is emitted (for example a
    Logback MDC bridge, Python `LoggingInstrumentor`, .NET `ActivityTrackingOptions`, Rust `tracing-opentelemetry`,
    Ruby `opentelemetry-instrumentation-logger`), and reads the trace id and span id it recorded for each captured
    message. A driver with [driver-managed log output](../open-telemetry.md#driver-managed-log-output) reads the
    message's `trace_id` and `span_id` fields.

`trace_flags` is produced by the driver only for driver-managed log output and is asserted in Test 14.

A driver that cannot do step 3, because its ecosystem has no such integration or because its tracing API cannot expose
the span ids, marks these tests as not applicable and records why. Messages belonging to one operation are matched to
attempts in emission order. Unless stated otherwise, these tests run on all topologies.

*Test 10: Command log messages carry their own command span*

If testing with a sharded cluster, only connect to one mongos. This is intended to ensure that the fail point applies to
the mongos that executes the `find`.

1. Create a `MongoClient` with tracing enabled, `retryReads` enabled, and the `command` log component at `debug`.
2. Configure a `failCommand` fail point on `find` with `errorCode: 91` and `times: 1`.
3. Call `find` on a test collection; it fails once and succeeds on retry.
4. Record the two `find` command spans under the operation span, in order. Match the four command messages to the two
    attempts in emission order: "Command started" and "Command failed" belong to the first attempt, then "Command
    started" and "Command succeeded" belong to the second.
5. Assert that the first attempt's "Command started" and "Command failed" messages carry the trace id and span id of the
    first command span.
6. Assert that the second attempt's "Command started" and "Command succeeded" messages carry the trace id and span id of
    the second command span.
7. Assert that none of the four messages carries the operation span's id.
8. Disable the fail point.

*Test 11: Operation-path log messages carry the operation span*

Does not run on load balanced topologies. Steps 7 to 10 require SCRAM authentication, because only SCRAM sends
`saslContinue` as a standalone command.

1. Create a `MongoClient` with tracing enabled and the `serverSelection` and `connection` log components at `debug`.
2. Perform an `insertOne` on a test collection and record its operation span.
3. Assert that "Server selection started", "Server selection succeeded", "Connection checkout started", "Connection
    checked out", and "Connection checked in" carry the operation span's trace id and span id.
4. Create a second `MongoClient` with tracing enabled, the `serverSelection` log component at `debug`, a host that does
    not exist, and a short `serverSelectionTimeoutMS` (for example 500 ms). Single-threaded drivers MUST also set
    `serverSelectionTryOnce` to `false`, otherwise the waiting message is never logged.
5. Perform an `insertOne`; it fails with a server selection error. Record its operation span.
6. Assert that "Waiting for suitable server to become available" and "Server selection failed" carry that operation
    span's trace id and span id.
7. Configure a `failCommand` fail point on `saslContinue` with `closeConnection: true`, `mode: { times: 1 }`, and
    `appName` set to a value unique to this test. Authentication happens only on application connections, so
    monitoring is unaffected.
8. Create a third `MongoClient` with tracing enabled, the `connection` log component at `debug`, that `appName`,
    `retryReads: false`, and a high `heartbeatFrequencyMS` (for example 10000).
9. Perform a `find` on a test collection; it fails. Record its operation span.
10. Assert that "Connection checkout started" and "Connection checkout failed" carry that operation span's trace id and
    span id.

*Test 12: Log messages inside a transaction*

Requires a replica set or sharded cluster.

1. Create a `MongoClient` with tracing enabled and the `command`, `serverSelection`, and `connection` log components at
    `debug`.
2. Start a session and call `withTransaction`; in the callback, perform an `insertOne` on a test collection.
3. Record the `transaction` span, the `insert` operation span under it, and the `insert` command span under that.
4. Assert that the `insert` command's "Command started" and "Command succeeded" messages carry the command span's id and
    the `transaction` span's trace id.
5. Assert that the "Server selection started", "Server selection succeeded", "Connection checkout started", "Connection
    checked out", and "Connection checked in" messages emitted for the `insert` carry the `insert` operation span's id
    and the `transaction` span's trace id, and that none of them carries the `transaction` span's id.

*Test 13: Background log messages are not attributed to an operation*

Requires a multi-threaded or asynchronous driver and a topology other than load balanced. Load balanced clients start no
monitoring connection, so they emit no heartbeat messages. Single-threaded drivers scan inline on the operation's
thread, so their heartbeat messages may legitimately carry the operation span. Connection lifecycle messages are not
asserted on: the specification allows them to be emitted inside a scope that is open during checkout or check-in.

1. Create a `MongoClient` with tracing enabled and the `topology` log component at `debug`.
2. Perform an `insertOne` on a test collection and record its trace id.
3. Wait until a `ServerHeartbeatSucceededEvent` or a "Server heartbeat succeeded" message is observed after the
    operation completed. A fixed delay is not sufficient: if no heartbeat message is captured, step 4 has nothing to
    check and passes without testing anything.
4. Assert that every `topology` message emitted after the operation completed carries neither the operation's trace id
    nor the span id of any span it emitted.

*Test 14: Trace context fields for driver-managed log output*

Applies only to drivers with [driver-managed log output](../open-telemetry.md#driver-managed-log-output). Each step that
creates a `MongoClient` enables the `command`, `serverSelection`, and `connection` log components at `debug`. The
tracing SDK uses its default sampler throughout.

1. Create a `MongoClient` with tracing enabled, perform an `insertOne` on a test collection, and record its operation
    span and `insert` command span.
2. Assert that "Command started" and "Command succeeded" carry `trace_id` equal to the command span's trace id (32
    lowercase hex characters), `span_id` equal to the command span's id (16 lowercase hex characters), and
    `trace_flags` equal to `01`.
3. Assert that "Server selection started", "Server selection succeeded", "Connection checkout started", "Connection
    checked out", and "Connection checked in" carry the operation span's `trace_id` and `span_id`, and `trace_flags`
    equal to `01`.
4. Make a non-recording span whose context has trace flags `00` current, and perform an `insertOne` inside it. Assert
    that the messages of steps 2 and 3 carry their covering span's `trace_id` and `span_id`, and `trace_flags` equal to
    `00`.
5. Create a `MongoClient` with tracing disabled, perform an `insertOne`, and assert that no message for the operation
    contains `trace_id`, `span_id`, or `trace_flags`.

*Test 15: Current span in application-supplied log destinations*

Applies only to drivers with [driver-managed log output](../open-telemetry.md#driver-managed-log-output) whose log
destination can be an application-supplied callback running in the application's execution context, for example an
object with a `write(log)` method.

1. Create a `MongoClient` with tracing enabled, the `command` log component at `debug`, and such a callback as the log
    destination. Perform an `insertOne` on a test collection and record its `insert` command span.
2. Inside the callback, assert that the current span is the `insert` command span when "Command started" and "Command
    succeeded" are written.

#### Metrics

These tests verify [Instrumenting Metrics](../open-telemetry.md#instrumenting-metrics). They require an in-memory metric
reader (or the equivalent in the driver's instrumentation framework) that exposes recorded data points with their
attributes and, for Test 19, their exemplars. Drivers that provide both a synchronous and an asynchronous API run these
tests through both. "Metrics enabled" means the `metrics.enabled` client option or the
`OTEL_#{LANG}_INSTRUMENTATION_MONGODB_METRICS_ENABLED` variable.

*Test 16: Operation duration histogram*

1. Create a `MongoClient` with metrics enabled and tracing disabled.
2. Perform an `insertOne` on a test collection.
3. Assert that exactly one `db.client.operation.duration` data point was recorded for the `insert` command, with
    `db.system.name` = `mongodb`, `db.operation.name` = `insert`, `db.namespace` = the test database,
    `db.collection.name` = the test collection, `server.address` and `server.port` of the server used, and no
    `error.type`, `db.response.status_code`, `db.query.summary`, `db.query.text` or `db.mongodb.*` attribute other than
    `db.mongodb.client.name`.
4. Configure a `failCommand` fail point for `find` with error code `8` (`UnknownError`) once, perform a `find`, and
    assert the resulting data point carries `error.type` = `8` and `db.response.status_code` = `8`.
5. Configure a `failCommand` fail point for `find` with error code `91` (`ShutdownInProgress`) once, perform a `find`
    with retryable reads enabled, and assert two `find` data points were recorded: one with `error.type` = `91` and one
    without `error.type`.
6. Assert every value recorded differs from the `duration` reported by the corresponding `CommandSucceededEvent` or
    `CommandFailedEvent`, converted to seconds, by at most 10% or 1 ms, whichever is larger.

*Test 17: Commands without a command span are not measured*

1. Create a `MongoClient` with metrics enabled against a server that requires authentication, and perform one
    `insertOne`.
2. Assert that no `db.client.operation.duration` data point has `db.operation.name` equal to `hello`, `isMaster`,
    `saslStart`, `saslContinue` or `authenticate`, after waiting for at least one heartbeat. Skip the authentication
    names when the test environment has no authentication enabled.
3. Assert that exactly one `db.client.operation.duration` data point exists for `insert`.
4. Run `createUser` through the database `runCommand` API (then `dropUser`), and assert that no data point has
    `db.operation.name` = `createUser`.

*Test 18: Connection pool metrics*

Applies to drivers that record the connection pool metrics.

1. Create a `MongoClient` with metrics enabled, `maxPoolSize=1` and `minPoolSize=0`, and perform one `insertOne`.
2. Assert that `db.client.connection.count` reports `1` with `db.client.connection.state` = `idle` and nothing with
    `used` once the operation completed; that `db.client.connection.pending_requests` reports `0`; that
    `db.client.connection.limit` reports `1`; and that `db.client.connection.create_time`,
    `db.client.connection.wait_time` and `db.client.connection.use_time` each recorded exactly one value. Every data
    point carries `db.client.connection.pool.name` = `host:port` of the server, `db.system.name`, `server.address` and
    `server.port`.
3. Check out the only connection (for example by blocking an operation with a `failCommand` `blockConnection` fail point
    on a second thread, or through the driver's internal pool API), then attempt a second operation with
    `timeoutMS=100` (or `waitQueueTimeoutMS=100` where the driver supports it and not `timeoutMS`). Assert it fails
    with a checkout timeout, that `db.client.connection.timeouts` reports `1`, and that during the wait
    `db.client.connection.pending_requests` reported `1`.
4. Clear the pool by performing an `insertOne` with `retryWrites=false` that a `failCommand` fail point fails once with
    error code `91` (a "node is shutting down" error, which clears the pool on a non-load-balanced topology). Wait for
    the `ConnectionClosedEvent` of the stale connection, then assert `db.client.connection.count` reports `0` for both
    states.

*Test 19: Exemplars on recorded measurements*

Applies to drivers whose metrics SDK or test reader exposes exemplars. Drivers whose metrics API cannot expose exemplars
under test MAY skip this test and MUST say so in their test suite.

1. Create a `MongoClient` with metrics and tracing enabled, an always-on sampler and the SDK's default exemplar filter.
2. Start an application span, perform an `insertOne` inside it, and record the `insert` command span.
3. Assert that the `db.client.operation.duration` data point for `insert` has an exemplar whose trace id equals the
    command span's trace id and whose span id equals the command span's span id.
4. Configure a `failCommand` fail point for `find` with error code `91` once and perform a `find` inside the application
    span with retryable reads enabled. Assert that the `find` data point with `error.type` = `91` has an exemplar whose
    span id is the first `find` command span's id, and that the `find` data point without `error.type` has an exemplar
    whose span id is the retry's command span id.
5. Using a new MeterProvider with a fresh in-memory reader, outside any application span, create a `MongoClient` with
    metrics enabled and tracing disabled, perform an `insertOne`, and assert the `insert` data point has no exemplar.

*Test 20: Metrics and tracing are independent*

1. Create a `MongoClient` with metrics enabled and tracing disabled, perform an `insertOne`, and assert that at least
    one `db.client.operation.duration` data point was recorded and no span was emitted.
2. Create a `MongoClient` with tracing enabled and metrics disabled, perform an `insertOne`, and assert that spans were
    emitted and no `db.client.operation.duration` data point was recorded.
3. Set `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_METRICS_ENABLED` to `true` and
    `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED` to `false`, create a `MongoClient` without explicit options, perform
    an `insertOne`, and assert the same as step 1.
4. For drivers whose metrics API takes an explicit context on the record call: in step 1, assert the measurement was
    recorded even though no span was available to put in the context.

*Test 21: Client identity*

1. Create two `MongoClient` instances against the same server, one with `appName=client-a` and one with
    `appName=client-b`, both with metrics enabled and sharing one MeterProvider, and perform one `insertOne` with each.
2. Assert two `db.client.operation.duration` series for `insert` exist, identical except for `db.mongodb.client.name` =
    `client-a` and `client-b`, and, for drivers that record pool metrics, two `db.client.connection.count` series
    likewise.
3. Create a third `MongoClient` without `appName`, perform an `insertOne`, and assert its data point carries no
    `db.mongodb.client.name` attribute (absent, not empty).

*Test 22: Close*

Applies to drivers that record the connection pool metrics.

1. Create a `MongoClient` with metrics enabled. On a second thread, perform an `insertOne` that a `failCommand` fail
    point (set through a separate client) blocks with `blockConnection: true, blockTimeMS: 500`. While it is blocked,
    close the client and wait for the blocked operation to finish.
2. Force a collection cycle and assert that `db.client.connection.count` reports `0` for both `idle` and `used`, that
    `db.client.connection.pending_requests` reports `0`, and that `db.client.connection.limit` reports `0` for that
    client's series, and that no observable callback registered by the client is invoked on later collection cycles.
