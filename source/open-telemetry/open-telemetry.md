# OpenTelemetry

- Title: OpenTelemetry
- Status: Accepted
- Minimum Server Version: N/A

______________________________________________________________________

## Abstract

This specification defines requirements for drivers' OpenTelemetry integration and behavior. Drivers will trace database
commands and driver operations with a pre-defined set of attributes, and record a pre-defined set of client metrics,
when OpenTelemetry is enabled and configured in an application.

## META

The keywords "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "MAY", and
"OPTIONAL" in this document are to be interpreted as described in [RFC 2119](https://www.ietf.org/rfc/rfc2119.txt).

## Specification

### Terms

**Host Application**

An application that uses the MongoDB driver.

**Span**

A Span represents a single operation within a trace. Spans can be nested to form a trace tree. Each trace contains a
root span, which typically describes the entire operation and, optionally, one or more sub-spans for its sub-operations.

Spans encapsulate:

- The span name
- An immutable SpanContext that uniquely identifies the Span
- A parent span in the form of a Span, SpanContext, or null
- A SpanKind
- A start timestamp
- An end timestamp
- Attributes
- A list of links to other Spans
- A list of timestamped Events
- A Status

**Meter**

A Meter is the OpenTelemetry Metrics API object that creates instruments. Instruments are identified within a Meter by
name, kind, unit and description; identical instruments created twice from one Meter feed one metric stream.

<span id="exemplar"></span>

**Exemplar**

An Exemplar is a sample measurement that the OpenTelemetry SDK attaches to a metric data point. It carries the
measurement's value and timestamp and, when a sampled span was current at the moment of recording, that span's trace id
and span id. Exemplars are produced by the SDK; instrumentation never constructs them.

<span id="recorded-measurement"></span>

**Recorded measurement**

A measurement the driver reports at the moment the event happens, through the instrument's `record` or `add` call, on
whatever thread or callback that moment occurs. OpenTelemetry calls the instruments involved "synchronous instruments";
this specification avoids that word because a recorded measurement in the completion callback of an asynchronous driver
API is still a recorded measurement.

<span id="observable-instrument"></span>

**Observable instrument**

An instrument whose value the SDK obtains by polling a callback the driver registered, at collection time, on the SDK's
own thread. OpenTelemetry calls these "asynchronous instruments". No span is current when the callback runs, so
observable instruments never carry exemplars.

<span id="logging-through-a-framework"></span>

**Logging through a framework**

A driver logs through a framework when every log destination it supports is a logging interface or framework configured
by the host application (see
[Minimizing Required Code Changes](../logging/logging.md#minimizing-required-code-changes)), and the code receiving each
message can read the current trace context. A log-correlation integration installed by the application can then attach
the current span without help from the driver. Examples: `SLF4J`, `Microsoft.Extensions.Logging`, Python `logging`, Rust
`tracing`, a Ruby `logger`.

<span id="driver-managed-log-output"></span>

**Driver-managed log output**

A driver has driver-managed log output when, for at least one destination, it writes the final log output itself
(stdout, stderr, a file) or hands messages to a receiver that cannot read the current trace context, such as a callback
with no context parameter in a language where the trace context is passed explicitly rather than stored per thread or
task. Examples: libmongoc's structured log handler, the Go driver's `LogSink`, the Node.js driver's `MONGODB_LOG_PATH`
output.

The two classifications are exclusive and apply to the whole driver. A driver with any driver-managed destination has
driver-managed log output. A receiver that cannot read the trace context never counts as a framework, even if the
application supplies it.

### Implementation Requirements

#### External Dependencies

**OpenTelemetry API and SDK**

OpenTelemetry offers two components for implementing instrumentation – API and SDK. The OpenTelemetry API provides all
the necessary types and method signatures. If there is no OpenTelemetry SDK available at runtime, API methods are
no-ops. OpenTelemetry SDK is an actual implementation of the API. If the SDK is available, API methods do work.

Drivers MAY add a dependency to the corresponding OpenTelemetry API. This is the recommended way for implementing
OpenTelemetry in libraries. Alternatively, drivers can implement OpenTelemetry support using any suitable tools within
the driver ecosystem. Drivers MUST NOT add a dependency to OpenTelemetry SDK.

The same applies to metrics. Drivers MAY depend on the OpenTelemetry Metrics API, or implement metrics with any suitable
instrumentation framework of their ecosystem, and MUST NOT depend on the OpenTelemetry SDK for metrics.

#### Enabling, Disabling, and Configuring OpenTelemetry

OpenTelemetry SHOULD be disabled by default. Tracing and metrics are enabled independently of each other: every switch
below exists once for tracing and once for metrics, and neither signal's switch affects the other. Exemplars that point
at driver spans (see [Recording Measurements Within the Span Scope](#recording-measurements-within-the-span-scope))
appear only when both are enabled.

Drivers SHOULD support configuring OpenTelemetry on multiple levels.

- **MongoClient Level**: Drivers SHOULD provide a configuration option for `MongoClient`'s Configuration/Settings that
    enables or disables tracing, and a second option that enables or disables metrics, for operations and commands
    executed with this client. This option MUST override settings on higher levels. This configuration can be
    implemented with a `MongoClient` option. See [Client Options](#client-options) section below.
- **Driver Level**: Drivers SHOULD provide a global setting that enables or disables OpenTelemetry for all `MongoClient`
    instances (excluding those that explicitly override the setting). This configuration SHOULD be implemented with an
    environment variable `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED` for tracing and
    `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_METRICS_ENABLED` for metrics. Drivers MAY provide other means to globally
    disable OpenTelemetry that are more suitable for their language ecosystem. This option MUST override settings on the
    higher level.
- **Host Application Level**: If the host application enables OpenTelemetry for all available instrumentations, and a
    driver can detect this, both tracing and metrics SHOULD be enabled in the driver.

Drivers MUST NOT try to detect whether the OpenTelemetry SDK library is available, and enable tracing or metrics based
on this. Drivers MUST NOT add means that configure OpenTelemetry SDK (e.g., setting a specific exporter). Drivers MUST
NOT add means that configure OpenTelemetry on the host application level (e.g., setting a specific sampler). For metrics
this includes metric readers, exporters, views, exemplar filters and exemplar reservoirs.

<span id="client-options"></span>

##### `MongoClient` Options for configuring OpenTelemetry on the client level

Drivers SHOULD add new options to `MongoClient` for configuring OpenTelemetry as described above. These options SHOULD
be grouped by signal: a dictionary named `tracing` for tracing options and a dictionary named `metrics` (below) for
metrics options. The `tracing` dictionary SHOULD contain at least the following options:

- `enabled`: A boolean that enables or disables tracing for this `MongoClient` instance. Default is `false` (i.e., use
    the driver-level setting).
- `query_text_max_length`: An integer that sets the maximum length of the `db.query.text` attribute of command spans.
    Default is `0` (i.e., do not add the attribute).

Drivers SHOULD add a second dictionary named `metrics`, containing at least:

- `enabled`: A boolean that enables or disables metrics for this `MongoClient` instance. Default is `false` (i.e., use
    the driver-level setting).

Drivers SHOULD also accept, in `MongoClient` options and where the language's OpenTelemetry API supports injection, the
MeterProvider (or the API's container object that supplies one) the driver obtains its Meter from. When none is
supplied, drivers MUST use the API's global provider. The same applies to the TracerProvider.

#### Environment Variables for configuring OpenTelemetry

Drivers SHOULD support configuration of OpenTelemetry on the driver level via at least the following environment
variables:

- `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED`: enables tracing when set to `1`, `true`, `yes`.
- `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_QUERY_TEXT_MAX_LENGTH`: An integer that sets the maximum length of the
    `db.query.text` attribute of command spans. Default is `0` (i.e., do not add the attribute).
- `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_METRICS_ENABLED`: enables metrics when set to `1`, `true`, `yes`. Independent of
    `OTEL_#{LANG}_INSTRUMENTATION_MONGODB_ENABLED`, which enables tracing only.

#### Tracer and Meter Attributes

If a driver creates a Tracer or a Meter using OpenTelemetry API, drivers MUST use the following attributes for both, so
that both signals share one instrumentation scope:

- `name`: A string that identifies the driver. It can be the name of a driver's component (e.g., "mongo", "PyMongo") or
    a package name (e.g., "com.mongo.Driver"). Drivers SHOULD select a name that is idiomatic for their language and
    ecosystem. Drivers SHOULD follow the Instrumentation Scope guidance.
- `version`: A string that represents internal driver version. The version formatting is not defined; drivers SHOULD
    apply the same formatting as the use for `client.driver.version` attribute of the
    [handshake](https://github.com/mongodb/specifications/blob/master/source/mongodb-handshake/handshake.md#clientdriverversion).
- `schema_url` (where the API supports it): the schema URL of the OpenTelemetry semantic conventions version this
    specification follows, currently `https://opentelemetry.io/schemas/1.45.0`.

#### Instrumenting Driver Operations

When a user calls the driver's public API, the driver MUST create a span for every driver operation. Drivers MUST start
the span as soon as possible so that the span’s duration reflects all activities made by the driver, such as server
selection and serialization/deserialization.

The span for the operation MUST be created within the current span of the host application, with the exceptions listed
below.

##### Transactions

When a user starts a transaction with `startTransaction`, the driver SHOULD create a span for the pseudo operation
`transaction`. This span MUST have only one attribute `db.system.name` with the value `mongodb`. All operations executed
within the transaction SHOULD be nested to the `transaction` span.

When a user commits or aborts a transaction with `commitTransaction` or `abortTransaction`, the driver SHOULD finish the
`transaction` span.

##### `withTransaction`

In case of `withTransaction` operation spans for operations that are executed inside the callbacks SHOULD be nested into
the `withTransaction` span.

##### Cursor Iteration (`getMore`)

If the driver does not expose the cursor to the caller, but iterates it internally to produce the return value of one
public API call (e.g., a `find` helper returning an array of all matching documents), the driver MUST NOT create
additional operation spans. Every `getMore` command span for that call MUST be nested under the call's single operation
span.

If the driver returns the cursor to the caller and the caller drives iteration, the driver MUST create a new operation
span for each `getMore` it sends. The span MUST be created within the current span of the host application and MUST be
named according to [Operation Span Name](#operation-span-name): `getMore db.collection_name` for a cursor over a
collection, or `getMore db` when the cursor targets no specific collection (e.g., a cursor from `listCollections`), per
[db.collection.name](#dbcollectionname). The `getMore` command span MUST be nested under it, per
[Instrumenting Server Commands](#instrumenting-server-commands).

This operation span MUST NOT be nested under the operation span of the command that created the cursor. A host
application may do unrelated work between batches, and nesting each `getMore` under the cursor-creating operation would
attribute that work to the original operation. Ordinary nesting still applies otherwise. A cursor iterated inside a
`withTransaction` callback nests into the `withTransaction` span, and a cursor iterated inside a transaction started
with the core transaction API nests into the pseudo operation `transaction` span.

Each `getMore` operation span MUST be finished once its command completes. No span is scoped to a cursor's lifetime, so
a cursor that is never exhausted (e.g., a tailable cursor) leaves nothing unfinished.

A `getMore` is not retryable, but a change stream may resume after one fails. A resume MUST NOT extend the failed
`getMore` operation span: drivers MUST finish that span with its error, and the `aggregate` and `getMore` commands that
re-establish the cursor MUST each be nested under new operation spans. Drivers MUST NOT create an operation span for the
`killCursors` a resume sends; it is internal cleanup rather than a public API call, so its command span is created
within whatever span is current.

##### Operation Span Name

The span name SHOULD be:

- `driver_operation_name db.collection_name` if the operation is executed on a collection (e.g.,
    `collection.findOneAndDelete(filter)` will report `findAndModify warehouse_db.users_coll`).

**Note**: since the `findOneAndDelete` operation is implemented as a `findAndModify` command, the operation name in the
span is `findAndModify`. This ensures consistency between drivers when naming operations. See the
[covered operations](#covered-operations) table below for mapping of public API methods to operation names.

- `driver_operation_name db` if there is no specific collection for the operation (e.g., `runCommand warehouse`).

##### Operation Span Kind

Span kind MUST be "client".

##### Operation Span Attributes

Spans SHOULD have the following attributes:

| Attribute              | Type     | Description                                                                | Requirement Level               |
| :--------------------- | :------- | :------------------------------------------------------------------------- | :------------------------------ |
| `db.system.name`       | `string` | MUST be 'mongodb'                                                          | Required                        |
| `db.namespace`         | `string` | The database name                                                          | Required if available           |
| `db.collection.name`   | `string` | The collection being accessed within the database stated in `db.namespace` | Required if available           |
| `db.operation.name`    | `string` | The name of the driver operation being executed                            | Required                        |
| `db.operation.summary` | `string` | Equivalent to span name                                                    | Required                        |
| `db.mongodb.cursor_id` | `int64`  | If a cursor is created or used in the operation (see below)                | Conditional                     |
| `error.type`           | `string` | (see [error.type](#errortype-operation-spans) below)                       | Required if the operation fails |

Not all attributes are available at the moment of span creation. Drivers need to add attributes at later stages, which
requires an operation span to be available throughout the complete operation lifecycle.

###### db.namespace

This attribute SHOULD be set to current database name except for operations executing against admin db ex: (transaction,
client `bulkWrite`) operations.

Examples:

- `find` on `test.users` → `test`
- `runCommand` on `admin` → `admin`
- `commitTransaction` → `admin`
- `abortTransaction` → `admin`
- client `bulkWrite` → `admin`

The name of this attribute is defined in the
[OpenTelemetry Specifications](https://opentelemetry.io/docs/specs/semconv/registry/attributes/db/#db-namespace). In
order to be compliant with these, we use this name even though the term `namespace` has a different
[meaning](https://www.mongodb.com/docs/manual/reference/glossary/) for MongoDB.

###### db.collection.name

This attribute should be set to the user's collection if the operation is executing against a collection, this field is
omitted for commands running against `admin` database or commands that do not target a specific collection.

Examples:

- `find` on `test.users` → `users`
- `runCommand` on `admin` → *omitted*
- `commitTransaction` → *omitted*
- `abortTransaction` → *omitted*
- client `bulkWrite` → *omitted*

<span id="operation-cursor-id"></span>

###### db.mongodb.cursor_id

If the operation creates a cursor, or operates on a single existing cursor, the `cursor_id` attribute MUST be added to
the operation span, following the same rules as the command span attribute of the same name, including its omissions:
never a literal `0`, and never for a command that may operate on several cursors at once, such as `killCursors` (see
[db.mongodb.cursor_id](#command-cursor-id)). When the driver iterates a cursor internally, the value is the id of the
cursor the operation created; for a caller-driven `getMore`, it is the id the driver sent.

##### Exceptions

If the driver operation fails with an exception, drivers MUST record an exception to the current operation span. This
does not relate to exceptions that happen on the server command level (see below). Those exceptions MUST be recorded to
the corresponding command span.

When recording an exception, drivers SHOULD add the following attributes to the span, when the content for the attribute
if available:

- `exception.message`
- `exception.type`
- `exception.stacktrace`

###### error.type (operation spans)

Operation spans MUST NOT have an `error.type` attribute when the operation succeeds, even if one of its commands failed:
an operation can succeed through a retry, so a failed command's `error.type` does not carry over. Drivers MUST add this
attribute to the span when the operation itself fails. Its value SHOULD be the name of the exception class raised to the
application, the same value as the operation span's `exception.type` attribute above.

#### Instrumenting Server Commands

Drivers MUST create a span for every server command sent to the server as a result of a public API call, except for
sensitive commands as listed in the command logging and monitoring specification.

Spans for commands MUST be nested to the span for the corresponding driver operation span. If the command is being
retried, the driver MUST create a separate span for each retry; all the retries MUST be nested to the same operation
span.

##### Command Span Name

The span name SHOULD be the command name. For example, `find`, `insert`, `update`, etc.

##### Command Span Kind

Span kind MUST be "client".

##### Command Span Attributes

Spans SHOULD have the following attributes:

| Attribute                         | Type     | Description                                                                                                                                              | Requirement Level             |
| :-------------------------------- | :------- | :------------------------------------------------------------------------------------------------------------------------------------------------------- | :---------------------------- |
| `db.system.name`                  | `string` | MUST be 'mongodb'                                                                                                                                        | Required                      |
| `db.namespace`                    | `string` | The database name                                                                                                                                        | Required if available         |
| `db.collection.name`              | `string` | The collection being accessed within the database stated in `db.namespace`                                                                               | Required if available         |
| `db.command.name`                 | `string` | The name of the server command being executed                                                                                                            | Required                      |
| `db.response.status_code`         | `string` | MongoDB error code represented as a string. This attribute should be added only if an error happens.                                                     | Required if an error happens  |
| `error.type`                      | `string` | (see [error.type](#errortype-command-spans) below)                                                                                                       | Required if the command fails |
| `server.port`                     | `int64`  | Server port number                                                                                                                                       | Required                      |
| `server.address`                  | `string` | Name of the database host, or IP address if name is not known                                                                                            | Required                      |
| `network.transport`               | `string` | MUST be 'tcp' or 'unix' depending on the protocol                                                                                                        | Required                      |
| `db.query.summary`                | `string` | (see explanation below)                                                                                                                                  | Required                      |
| `db.mongodb.server_connection_id` | `int64`  | Server connection id                                                                                                                                     | Required if available         |
| `db.mongodb.driver_connection_id` | `int64`  | Local connection id                                                                                                                                      | Required if available         |
| `db.query.text`                   | `string` | Database command that was sent to the server. Content should be equivalent to the `document` field of the CommandStartedEvent of the command monitoring. | Conditional                   |
| `db.mongodb.cursor_id`            | `int64`  | If a cursor is created or used in the command (see below)                                                                                                | Conditional                   |
| `db.mongodb.lsid`                 | `string` | Logical session id                                                                                                                                       | Required if available         |
| `db.mongodb.txn_number`           | `int64`  | Transaction number                                                                                                                                       | Required if available         |

Besides the attributes listed in the table above, drivers MAY add other attributes from the
[Semantic Conventions for Databases](https://opentelemetry.io/docs/specs/semconv/registry/attributes/db/) that are
applicable to MongoDB.

###### db.namespace

This attribute SHOULD be set to current database name except for operations executing against admin db ex: (transaction,
client `bulkWrite`) operations.

Examples:

- `find` on `test.users` → `test`
- `runCommand` on `admin` → `admin`
- `commitTransaction` → `admin`
- `abortTransaction` → `admin`
- client `bulkWrite` → `admin`

The name of this attribute is defined in the
[OpenTelemetry Specifications](https://opentelemetry.io/docs/specs/semconv/registry/attributes/db/#db-namespace). In
order to be compliant with these, we use this name even though the term `namespace` has a different
[meaning](https://www.mongodb.com/docs/manual/reference/glossary/) for MongoDB.

###### db.collection.name

This attribute should be set to the user's collection if the operation is executing against a collection, this field is
omitted for commands running against `admin` database or commands that do not target a specific collection.

Examples:

- `find` on `test.users` → `users`
- `runCommand` on `admin` → *omitted*
- `commitTransaction` → *omitted*
- `abortTransaction` → *omitted*
- client `bulkWrite` → *omitted*

###### db.query.summary

This attribute SHOULD contain:

- `command_name db.collection_name` if the command is executed on a collection.
- `command_name db` if there is no specific collection for the command.
- `command_name admin` in other cases (e.g., commands executed against `admin` database, transaction or client
    `bulkWrite`).

###### db.query.text

This attribute contains the full database command executed serialized to Relaxed Extended JSON. If not truncated, the
content of this attribute SHOULD be equivalent to the `document` field of the CommandStartedEvent of the command
monitoring excluding the following fields: `lsid`, `$db`, `$clusterTime`, `signature`.

Drivers MUST NOT add this attribute by default. Drivers MUST provide a toggle to enable this attribute. This
configuration can be implemented with an environment variable
`OTEL_#{LANG}_INSTRUMENTATION_MONGODB_QUERY_TEXT_MAX_LENGTH` set to a positive integer value. The attribute will be
added and truncated to the provided value (similar to the Logging specification).

On the `MongoClient` level this configuration can be implemented with a `MongoClient` option, for example,
`tracing.query_text_max_length`.

<span id="command-cursor-id"></span>

###### db.mongodb.cursor_id

If the command creates a cursor (e.g., `find`, `aggregate`, `listIndexes`) and the server returns a non-zero cursor id,
the `cursor_id` attribute MUST be added.

If the command operates on a single existing cursor (e.g., `getMore`), the attribute MUST be added, holding the cursor
id the driver sent. It MUST still be added when the reply returns a cursor id of `0` to signal the cursor is now
exhausted; the id the command operated on is the one worth recording.

If a command may operate on several cursors at once (e.g., `killCursors`, whose `cursors` field is an array), the
attribute MUST be omitted: it is a single `int64` and has no defined value for such a command.

A cursor id of `0` means no server-side cursor remains. Drivers MUST NOT add the attribute with a value of `0`, and MUST
omit it when a cursor-creating command's reply returns `0`.

##### Exceptions

If the server command fails with an exception, drivers MUST record an exception to the current command span. When
recording an exception, drivers SHOULD add the following attributes to the span, when the content for the attribute if
available:

- `exception.message`
- `exception.type`
- `exception.stacktrace`

###### error.type (command spans)

Drivers MUST add this attribute to the command span when the command fails. This attribute SHOULD match
`db.response.status_code` when the command failed with a server error, meaning the server returned an error code in its
response. Otherwise, this attribute SHOULD be the name of the exception class associated with that command's failure,
whether or not the operation ultimately raises it to the application: a retry of the same operation may still succeed.

Drivers MUST NOT set this attribute when the command succeeds. Per the
[OpenTelemetry semantic conventions for `error.type`](https://opentelemetry.io/docs/specs/semconv/registry/attributes/error/#error-type),
this attribute SHOULD have a low cardinality, because tracing backends use it as a dimension for grouping and alerting
on failures.

`error.type` is the OpenTelemetry semantic-convention attribute for this purpose, and the name tracing backends
recognize for it. `exception.type` (see the exception attributes above) is not part of that convention, even though
drivers also add it to the span. For a non-server error, `error.type` carries the same value as `exception.type`.

#### Instrumenting Metrics

When metrics are enabled, drivers MUST record the metric defined in
[db.client.operation.duration](#dbclientoperationduration) and SHOULD record the metrics defined in
[Connection Pool Metrics](#connection-pool-metrics). Names, instrument kinds, units and attributes follow the
[OpenTelemetry Semantic Conventions for Database Client Metrics](https://opentelemetry.io/docs/specs/semconv/database/database-metrics/)
version 1.45.0; a later rename is adopted only through an amendment of this specification.

Instruments MUST be created once per Meter, when the `MongoClient` or its metrics component is initialised, and retained
for the client's lifetime. Several `MongoClient` instances that share a Meter share its instruments; their series are
distinguished by [db.mongodb.client.name](#dbmongodbclientname). Drivers MUST NOT encode a client identity into a metric
name or create a separate instrumentation scope per client. A failure to create an instrument or to register a callback
MUST be reported through the metrics API's error handler and MUST NOT fail client construction or any operation.

When metrics are disabled, drivers MUST NOT create instruments, register observable instrument callbacks, build metric
attributes or record measurements.

##### db.client.operation.duration

A Histogram with unit `s` and a floating point value. Drivers SHOULD pass the bucket boundaries advisory
`[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 5, 10]` where the API supports advisory parameters.

Drivers MUST record one measurement for every command that would receive a command span under
[Instrumenting Server Commands](#instrumenting-server-commands), whether or not tracing is enabled: every server command
sent as a result of a public API call, except sensitive commands. Each retry is a separate measurement. The following
MUST NOT be measured: connection handshake commands (`hello` or legacy hello sent while establishing a connection),
authentication commands (including `saslStart`, `saslContinue` and `authenticate`), server monitoring and
round-trip-time commands, and sensitive commands as defined in the Command Logging and Monitoring specification.

The value is the `duration` that the
[Command Logging and Monitoring](../command-logging-and-monitoring/command-logging-and-monitoring.md) specification
defines on `CommandSucceededEvent` and `CommandFailedEvent`, converted to seconds. It therefore covers the interval the
command span covers.

Attributes, with the same values the command span of that attempt carries:

| Attribute                 | Type     | Description                                                          | Requirement                   |
| ------------------------- | -------- | -------------------------------------------------------------------- | ----------------------------- |
| `db.system.name`          | `string` | MUST be `mongodb`                                                    | Required                      |
| `db.operation.name`       | `string` | The command name; the value of `db.command.name` on the command span | Required                      |
| `db.namespace`            | `string` | The database name                                                    | Required                      |
| `db.collection.name`      | `string` | Same rule as for command spans                                       | Required if applicable        |
| `server.address`          | `string` | Name or IP address of the server the command was sent to             | Required                      |
| `server.port`             | `int64`  | Port of the server the command was sent to                           | Required                      |
| `db.response.status_code` | `string` | Same rule as for command spans                                       | Required if an error happens  |
| `error.type`              | `string` | Same rule as for command spans                                       | Required if the command fails |
| `db.mongodb.client.name`  | `string` | See [db.mongodb.client.name](#dbmongodbclientname)                   | Required if `appName` is set  |

Drivers MUST NOT add any other attribute. In particular, `db.query.summary`, `db.query.text`, `network.peer.address`,
`network.peer.port`, `db.mongodb.cursor_id`, `db.mongodb.server_connection_id`, `db.mongodb.driver_connection_id`,
session identifiers and transaction numbers MUST NOT be metric attributes. See [Cardinality](#cardinality) for the
reason.

##### db.mongodb.client.name

The value of the `appName` configured on the `MongoClient`, the same string the
[handshake](../mongodb-handshake/handshake.md) sends. Drivers MUST add it to every metric defined in this specification
when `appName` is set to a non-empty value, and MUST omit it otherwise. Several `MongoClient` instances in one process
that share a Meter and have no `appName` produce merged series; applications that run more than one client against the
same servers are expected to set a distinct `appName` on each.

##### Connection Pool Metrics

Drivers SHOULD record all of the following metrics, or none of them. Each is derived from events the
[Connection Monitoring and Pooling](../connection-monitoring-and-pooling/connection-monitoring-and-pooling.md)
specification requires; drivers MAY compute them internally rather than through the public event API.

| Metric                                  | Instrument, unit                                                                         | Derived from                                                                                                                                                                                                                                                       |
| --------------------------------------- | ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `db.client.connection.count`            | UpDownCounter, `{connection}`, attribute `db.client.connection.state` = `idle` or `used` | `idle` +1 at `ConnectionReadyEvent`; `idle` to `used` at `ConnectionCheckedOutEvent`; `used` to `idle` at `ConnectionCheckedInEvent`; −1 from the connection's current state at `ConnectionClosedEvent`, only for a connection that emitted `ConnectionReadyEvent` |
| `db.client.connection.limit`            | UpDownCounter, `{connection}`                                                            | `maxPoolSize` when non-zero                                                                                                                                                                                                                                        |
| `db.client.connection.idle.min`         | UpDownCounter, `{connection}`                                                            | `minPoolSize` (MAY be omitted)                                                                                                                                                                                                                                     |
| `db.client.connection.pending_requests` | UpDownCounter, `{request}`                                                               | +1 at `ConnectionCheckOutStartedEvent`; −1 at `ConnectionCheckedOutEvent` or `ConnectionCheckOutFailedEvent`                                                                                                                                                       |
| `db.client.connection.timeouts`         | Counter, `{timeout}`                                                                     | `ConnectionCheckOutFailedEvent` with reason `timeout`                                                                                                                                                                                                              |
| `db.client.connection.create_time`      | Histogram, `s`                                                                           | `ConnectionCreatedEvent` to `ConnectionReadyEvent`                                                                                                                                                                                                                 |
| `db.client.connection.wait_time`        | Histogram, `s`                                                                           | `ConnectionCheckOutStartedEvent` to `ConnectionCheckedOutEvent`; successful checkouts only                                                                                                                                                                         |
| `db.client.connection.use_time`         | Histogram, `s`                                                                           | `ConnectionCheckedOutEvent` to `ConnectionCheckedInEvent`                                                                                                                                                                                                          |

`db.client.connection.idle.max` is not recorded: MongoDB bounds idle connections by time (`maxIdleTimeMS`), not by
count. For the three histograms, drivers SHOULD pass the same bucket boundaries advisory as for
`db.client.operation.duration`; SDK default boundaries are designed for millisecond values.

Every pool metric carries these attributes:

| Attribute                        | Type     | Description                                                                      | Requirement                  |
| -------------------------------- | -------- | -------------------------------------------------------------------------------- | ---------------------------- |
| `db.client.connection.pool.name` | `string` | `host:port` of the pool's server; an IPv6 address is enclosed in square brackets | Required                     |
| `db.system.name`                 | `string` | MUST be `mongodb`                                                                | Required                     |
| `server.address`                 | `string` | Name or IP address of the pool's server                                          | Required                     |
| `server.port`                    | `int64`  | Port of the pool's server                                                        | Required                     |
| `db.mongodb.client.name`         | `string` | See [db.mongodb.client.name](#dbmongodbclientname)                               | Required if `appName` is set |

The pool name is the semantic conventions' own fallback for a pool that has no name and no namespace; pools of different
clients that target the same server are told apart by `db.mongodb.client.name`.

Increments and decrements of an UpDownCounter MUST use identical attributes, and each connection and each checkout
request MUST be counted and uncounted exactly once. Because the Connection Monitoring and Pooling specification closes
every connection of a cleared or closed pool, including in-use connections when they are checked in, and fails every
waiting request, the event mapping above returns `db.client.connection.count` and
`db.client.connection.pending_requests` to zero without additional adjustment. When a `MongoClient` is closed, drivers
MUST decrement `db.client.connection.limit` and `db.client.connection.idle.min` by the amounts they added, and MUST
unregister every [observable instrument](#observable-instrument) callback they registered for it, so that no series
keeps reporting a stale value. The same applies to a pool closed because its server left the topology.

Drivers MAY expose `db.client.connection.count`, `db.client.connection.limit`, `db.client.connection.idle.min` and
`db.client.connection.pending_requests` through observable instruments backed by the pool's existing counters, from a
single batch callback where the API offers one. Such a callback runs on the SDK's collection thread and MUST only read
atomic counters or snapshots; it MUST NOT take the pool's lock or walk its connection list. The four histograms are
always [recorded measurements](#recorded-measurement).

##### Recording Measurements Within the Span Scope

OpenTelemetry SDKs attach an exemplar to a measurement by reading the span that is current when the measurement is
recorded (see [Exemplar](#exemplar) in Terms). This section therefore specifies which span is current when a driver
records a measurement, in the same way that
[Correlating Log Messages with Traces](#correlating-log-messages-with-traces) specifies it for log messages. The
"covering span" of a measurement is the span it belongs to.

| Measurement                                                                                                                                                                                               | Covering span                                   |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------- |
| `db.client.operation.duration`                                                                                                                                                                            | The command span of that attempt                |
| `db.client.connection.wait_time`, `db.client.connection.timeouts`                                                                                                                                         | The operation span; checkout happens inside it  |
| `db.client.connection.use_time`, `db.client.connection.create_time`, `db.client.connection.count`, `db.client.connection.limit`, `db.client.connection.idle.min`, `db.client.connection.pending_requests` | None; recorded wherever they occur, or observed |

When tracing and metrics are both enabled, drivers MUST record each measurement that has a covering span with a valid
context (see [Implementation Guidelines](#implementation-guidelines)) while that span is the current span. In
asynchronous code the driver MUST make the covering span current on whichever thread or callback records the
measurement. Where the metrics API takes an explicit context on the `record` call instead of reading an ambient one, the
driver MUST pass the context that carries the covering span; when tracing is disabled, or no covering span exists, it
MUST pass the context it received from the application, or an empty context if it has none, and MUST NOT skip the
`record` call.

This section does not change span timing, and does not require a span to be made current for measurements that have no
covering span.

Drivers MUST NOT read, construct or attach exemplars themselves, and MUST NOT configure exemplar filters or reservoirs.
When the current span is not sampled, the SDK records the measurement without an exemplar; this is the OpenTelemetry
default (`TraceBased` exemplar filter) and not a driver defect. With tracing disabled the measurement carries no
exemplar pointing at a driver span; it may carry one pointing at an application span that is current. Observable
instruments never carry exemplars. When the server joins the trace (see
[Propagating Trace Context to the Server](#propagating-trace-context-to-the-server)), an exemplar on
`db.client.operation.duration` leads to a trace that also contains the server's span for that command.

##### Cardinality

Every distinct combination of attribute values is a separate time series that the application's backend stores forever.
Metric attributes defined in this specification are bounded by design: command names, database and collection names,
server addresses, error types and the client name. Identifiers that grow with traffic (cursor ids, connection ids,
session identifiers, transaction numbers, query text) MUST NOT be metric attributes. The one user-controlled command
name is the first key of a `runCommand` document; it is bounded in practice. Applications with very many collections or
databases can drop `db.collection.name` or `db.namespace` with an SDK View; OpenTelemetry SDKs also apply a default
limit of 2000 series per metric and route the excess to a series marked `otel.metric.overflow=true`.

#### Propagating Trace Context to the Server

Drivers MUST propagate the trace context of the **command span** to servers that support it, so that server-generated
spans join the same distributed trace as the driver's spans.

The trace context is carried in an `OP_MSG` section with [`Payload Type 3`](../message/OP_MSG.md), whose payload is a
single BSON document with the following schema:

```json
{ "otel": { "traceparent": "<string>" } }
```

`traceparent` is the [W3C traceparent](https://www.w3.org/TR/trace-context/#traceparent-header) value of the **command
span**: the propagated context MUST be that of the command span for the command being sent, so server spans join the
trace as children of the exact command (and retry attempt) that produced them.

Drivers MUST attach the section to a command if and only if all of the following hold:

1. Tracing is enabled for the `MongoClient` (see
    [Enabling, Disabling, and Configuring OpenTelemetry](#enabling-disabling-and-configuring-opentelemetry)).
2. The connection's `maxWireVersion` is greater than or equal to 29 (MongoDB 9.0).
3. A valid `traceparent` value is available from the command span for the command being sent.

A `traceparent` value is valid if and only if it is exactly 55 characters of the form
`00-<trace-id: 32 lowercase hex>-<parent-id: 16 lowercase hex>-<trace-flags: 2 lowercase hex>` (the field names are
those of the [W3C traceparent header](https://www.w3.org/TR/trace-context/#traceparent-header); `00` is the version, and
`parent-id` carries the command span's own span id — the parent of the spans the server creates) and neither the
trace-id nor the parent-id is all zeroes. This mirrors the server-side validation. If no valid value is available,
drivers MUST omit the section entirely rather than send an invalid or truncated value. Drivers MUST propagate unsampled
trace contexts (trace-flags `00`); the sampling decision MUST NOT affect whether the section is attached.

A message MUST NOT contain more than one telemetry section. Commands that carry no command span (for example server
monitoring, authentication, and security-sensitive commands) naturally send no section.

No tracing data is returned in server responses as part of this feature.

##### Expected Server Behavior

This subsection is non-normative: it describes how servers behave, which this specification does not govern.

The server MAY ignore the propagated trace context entirely, for example when tracing is not enabled on the server, in
which case no server spans are created for commands the driver sends. Where tracing is enabled on the server, the server
continues only traces whose `traceparent` marks the trace as sampled, and MAY drop such traces subject to its own rate
limiting, so a sampled driver trace does not guarantee that server spans are produced. The server does not expose the
propagated trace context in its diagnostics: the trace id does not appear in server logs, the profiler, `currentOp`, or
slow-query logs, because the trace context arrives outside the command body.

These behaviors do not affect the requirements above: drivers MUST still propagate the trace context on every eligible
command regardless of the sampling decision or of whether the server acts on it.

#### Correlating Log Messages with Traces

OpenTelemetry log integrations correlate a log record with a trace by reading the current span when the record is
created. This section therefore specifies which span is current when a driver emits a log message, not the message's
contents.

##### Covered Log Messages

The "covering span" of a message is the span the message belongs to.

| Specification                                                                                                  | Log messages                                                                                                                           | Covering span                    |
| -------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------- |
| [Command Logging and Monitoring](../command-logging-and-monitoring/command-logging-and-monitoring.md)          | "Command started", "Command succeeded", "Command failed"                                                                               | The command span of that attempt |
| [Server Selection](../server-selection/server-selection.md)                                                    | "Server selection started", "Server selection succeeded", "Server selection failed", "Waiting for suitable server to become available" | The operation span               |
| [Connection Monitoring and Pooling](../connection-monitoring-and-pooling/connection-monitoring-and-pooling.md) | "Connection checkout started", "Connection checkout failed", "Connection checked out", "Connection checked in"                         | The operation span               |

The `transaction` span is never a covering span. Inside a transaction, command messages still belong to the command
span. Server selection and connection checkout messages are emitted before any command span exists, so they belong to
the operation span, in or out of a transaction.

Other messages are not covered. Pool lifecycle, connection lifecycle ("Connection created", "Connection ready",
"Connection closed"), topology, and heartbeat messages may come from background work with no covering span. Drivers MAY
emit them inside a scope that happens to be open, but MUST NOT make a span current in order to emit them. Commands with
no command span (see [Instrumenting Server Commands](#instrumenting-server-commands)) have no covered messages.

##### Emitting Covered Messages Within the Span Scope

When tracing is enabled, drivers MUST emit each covered message while its covering span is the current span. In
asynchronous code the driver MUST make the covering span current on whichever thread or callback emits the message, for
example by re-entering the command span's scope before emitting "Command succeeded" in a completion callback.

The covering span may already have ended, for example when "Connection checked in" is emitted after the operation
completed. The requirement still applies: the OpenTelemetry Tracing API guarantees that "any mechanisms for putting the
Span into a Context MUST still work after the Span was ended" and that its span context "may be used even after the Span
is finished" (see [End](https://opentelemetry.io/docs/specs/otel/trace/api/#end) and
[Get Context](https://opentelemetry.io/docs/specs/otel/trace/api/#get-context) in the Tracing API specification).

This section does not change span timing. Drivers MUST NOT start a span earlier or end it later than
[Instrumenting Driver Operations](#instrumenting-driver-operations) and
[Instrumenting Server Commands](#instrumenting-server-commands) require.

When tracing is disabled, this section does not apply.

##### Trace Context Fields in Log Messages

The Logging specification defines `trace_id`, `span_id`, and `trace_flags` in
[Trace Context in Log Messages](../logging/logging.md#trace-context-in-log-messages).

- A driver that [logs through a framework](#logging-through-a-framework) MUST NOT add these fields. The application's
    integration supplies them.
- A driver with [driver-managed log output](#driver-managed-log-output) SHOULD add them to every covered message, from
    the covering span, once per message and for all destinations. They MUST be added only when tracing is enabled and
    the covering span's context is valid (see [Implementation Guidelines](#implementation-guidelines)); otherwise all
    three MUST be omitted.

The only exception to this SHOULD is a tracing API that cannot expose the current span's trace id and span id without
the OpenTelemetry SDK, which drivers MUST NOT depend on.

The following non-normative table records the expected classification at the time of writing. Each driver classifies
itself using [Terms](#terms).

| Driver              | Log emission mechanism                                                                   | Classification              |
| ------------------- | ---------------------------------------------------------------------------------------- | --------------------------- |
| Java, Kotlin, Scala | SLF4J                                                                                    | Logging through a framework |
| C#                  | Microsoft.Extensions.Logging via `LoggingSettings`                                       | Logging through a framework |
| Python              | `logging` module                                                                         | Logging through a framework |
| Rust                | `tracing` events                                                                         | Logging through a framework |
| Ruby                | `logger` module                                                                          | Logging through a framework |
| Node.js             | `MongoLogger` writing to stderr, stdout, or a `write(log)` object                        | Driver-managed log output   |
| Go                  | `LogSink` interface without a context parameter; default sink writes to stderr or a file | Driver-managed log output   |
| C, C++              | `mongoc_structured_log` handler; default handler writes to stderr                        | Driver-managed log output   |
| PHP                 | Spec-defined messages are produced by the bundled libmongoc default handler              | Driver-managed log output   |

## Motivation for Change

A common complaint from our support team is that they don't know how to easily get debugging information from drivers.
Some drivers provide debug logging, but others do not. For drivers that do provide it, the log messages produced and the
mechanisms for enabling debug logging are inconsistent.

OpenTelemetry is currently the industry standard for instrumenting, generating, and collecting telemetry data (metrics,
logs, and traces). By instrumenting our drivers natively, we allow our end users to collect traces in a
batteries-included way, with the additional benefits that the tracing is developed and maintained in-house, and conforms
to the open-source standard for tracing. This also ensures that traces generated on the client-side on driver operations
can tie into other traces, thus giving our end users a broader picture of the network hops that a single request might
take.

## Test Plan

See [OpenTelemetry Tests](tests/README.md) for the test plan.

## Covered operations

The OpenTelemetry specification covers all driver operations including but not limited to the following operations:

| Operation                | Test                                                                           |
| :----------------------- | :----------------------------------------------------------------------------- |
| `aggregate`              | [tests/operation/aggregate.yml](tests/operation/aggregate.yml)                 |
| `findAndModify`          | [tests/operation/find_and_modify.yml](tests/operation/find_and_modify.yml)     |
| `bulkWrite`              | [tests/operation/bulk_write.yml](tests/operation/bulk_write.yml)               |
| `commitTransaction`      | [tests/transaction/core_api.yml](tests/transaction/core_api.yml)               |
| `abortTransaction`       | [tests/transaction/core_api.yml](tests/transaction/core_api.yml)               |
| `withTransaction`        | [tests/transaction/convenient.yml](tests/transaction/convenient.yml)           |
| `createCollection`       | [tests/operation/create_collection.yml](tests/operation/create_collection.yml) |
| `createIndexes`          | [tests/operation/create_indexes.yml](tests/operation/create_indexes.yml)       |
| `distinct`               | [tests/operation/distinct.yml](tests/operation/distinct.yml)                   |
| `dropCollection`         | [tests/operation/drop_collection.yml](tests/operation/drop_collection.yml)     |
| `dropIndexes`            | [tests/operation/drop_indexes.yml](tests/operation/drop_indexes.yml)           |
| `find`                   | [tests/operation/find.yml](tests/operation/find.yml)                           |
| `getMore`                | [tests/operation/get_more.yml](tests/operation/get_more.yml)                   |
| `listCollections`        | [tests/operation/list_collections.yml](tests/operation/list_collections.yml)   |
| `listDatabases`          | [tests/operation/list_databases.yml](tests/operation/list_databases.yml)       |
| `listIndexes`            | [tests/operation/list_indexes.yml](tests/operation/list_indexes.yml)           |
| `mapReduce`              | [tests/operation/map_reduce.yml](tests/operation/map_reduce.yml)               |
| `estimatedDocumentCount` | [tests/operation/count.yml](tests/operation/count.yml)                         |
| `insert`                 | [tests/operation/insert.yml](tests/operation/insert.yml)                       |
| `delete`                 | [tests/operation/delete.yml](tests/operation/delete.yml)                       |
| `update`                 | [tests/operation/update.yml](tests/operation/update.yml)                       |
| `createSearchIndexes`    | [tests/operation/atlas_search.yml](tests/operation/atlas_search.yml)           |
| `dropSearchIndex`        | [tests/operation/atlas_search.yml](tests/operation/atlas_search.yml)           |
| `updateSearchIndex`      | [tests/operation/delete.yml](tests/operation/delete.yml)                       |
| `delete`                 | [tests/operation/atlas_search.yml](tests/operation/atlas_search.yml)           |

## Backwards Compatibility

Introduction of OpenTelemetry in new driver versions should not significantly affect existing applications that do not
enable OpenTelemetry. However, since the disabled instrumentation may introduce some performance degradation (see
[Performance Implications section](#performance-implications)), customers should be informed of this feature and how to
minimize performance impact.

If a driver is used in an application that has OpenTelemetry enabled, customers will see traces from the driver in their
OpenTelemetry backends. This may be unexpected and MAY cause negative effects in some cases (e.g., the OpenTelemetry
backend MAY not have enough capacity to process new traces). Customers should be informed of this feature and how to
disable tracing.

## Security Implication

Drivers MUST take care to avoid exposing sensitive information (e.g. authentication credentials) in traces. Drivers
SHOULD follow the
[Security](https://github.com/mongodb/specifications/blob/master/source/command-logging-and-monitoring/command-logging-and-monitoring.md#security)
guidance of the Command Logging and Monitoring spec. The same applies to metrics: sensitive commands produce no
measurement, and no metric attribute may carry command content.

## Performance Implications

Drivers MUST measure the performance impact of their OpenTelemetry implementations as described in
[Benchmarking](#benchmarking), and SHOULD follow the [Implementation Guidelines](#implementation-guidelines). This
specification sets no numeric limit: the cost depends on the language runtime, the host and the workload. In this
section, "SDK" means the tracer or meter implementation a host application installs; where tracing is built into the
runtime, it means the component that subscribes to and records the runtime's spans.

### Implementation Guidelines

Not every span is recorded, for two reasons. First, when no SDK is installed and the current context holds no valid
span, the tracing API returns a span whose context is not valid: its trace id and span id are all zeroes. Such a span is
never recorded, and it cannot be a parent or be propagated. Drivers check this with
[IsValid](https://opentelemetry.io/docs/specs/otel/trace/api/#isvalid) in the OpenTelemetry API, or the tracing API's
equivalent.

Second, a span with a valid context may still not be recorded: the sampler decided to drop it, or no SDK is installed
and the context came from an upstream service. Drivers check this with
[IsRecording](https://opentelemetry.io/docs/specs/otel/trace/api/#isrecording) in the OpenTelemetry API, or the tracing
API's equivalent.

Both checks need a span that has already been created, so a driver chooses the attributes to provide at creation before
it knows whether the span will be recorded. Those attributes are built even for spans that are dropped, but only they
are visible to the sampler. Keeping the creation set small and deferring the rest is an acceptable trade-off: only
custom samplers keying on deferred attributes are affected.

Drivers SHOULD:

1. Create a span with a minimum set of attributes that are cheap to create. The recommended set for command spans is
    `db.system.name`, `db.namespace`, `db.collection.name`, `db.command.name`, `server.address`, `server.port`,
    `network.transport`, `db.mongodb.server_connection_id`, and `db.mongodb.driver_connection_id`. The recommended set
    for operation spans is `db.system.name`, `db.namespace`, `db.collection.name`, and `db.operation.name`.
2. After creating the span, check whether its context is valid. If not, skip all span work: making the span current,
    adding attributes, recording the outcome, and ending the span.
3. Otherwise, check whether the span is being recorded:
    - If it is, add the rest of the attributes and record the outcome (status, error attributes, and exceptions).
    - If it is not, add no more attributes and do not record the outcome. The span is still made current, so that the
        spans created within it are nested under it and its context is
        [propagated](#propagating-trace-context-to-the-server).

Note that when a host application samples at the collector rather than in process (tail-based sampling), it configures
the in-process sampler to record every span; the guidance above then yields no saving, and the driver-side cost is that
of the `sdk-always` configuration plus the cost of exporting every span.

Drivers SHOULD compute values that do not change during the life of an object once, and reuse them: connection
attributes for the life of a connection, operation names per operation type, the formatted session id per server
session. Such caches MUST be safe for concurrent use.

For metrics, drivers SHOULD additionally:

1. Create instruments once per Meter and retain them (see [Instrumenting Metrics](#instrumenting-metrics)). Creating or
    looking up an instrument per command or per checkout costs a registry lookup on every call and, in some SDKs, a
    duplicate-registration warning.
2. Build the per-command attribute set once and hand it to both the command span and the `db.client.operation.duration`
    measurement; the two differ only in the attributes the metric omits. Cache per-connection and per-pool attribute
    sets for the life of the connection or pool.
3. Treat histograms as the expensive instrument. Recording into a histogram typically takes a lock or a compare-and-swap
    loop in the SDK. This specification defines four histograms; drivers SHOULD NOT add more on the command path, and
    SHOULD record after the reply has been handed to the caller's continuation where the architecture allows.
4. Keep [observable instrument](#observable-instrument) callbacks to reads of atomic counters, from one batch callback
    where the API offers one.

### Benchmarking

Drivers MUST benchmark the following configurations, and record the overhead of each relative to the baseline as a
metric of its own. The benchmark harness, not the driver, installs and configures the SDK and its sampler for the SDK
configurations. No configuration has an active parent span, so that `api-only` produces no valid span in any driver.

| Configuration        | Tracing setup                                                                                       |
| :------------------- | :-------------------------------------------------------------------------------------------------- |
| `off`                | tracing disabled; the baseline                                                                      |
| `api-only`           | tracing enabled; no SDK, so every tracing call is a no-op                                           |
| `sdk-ratio`          | tracing enabled; SDK installed; `TraceIdRatioBased` sampler with a representative ratio (e.g. 1%)   |
| `sdk-always`         | tracing enabled; SDK installed; every span sampled                                                  |
| `metrics-api-only`   | metrics enabled; tracing disabled; no SDK, so every metrics call is a no-op                         |
| `metrics-sdk`        | metrics enabled; tracing disabled; SDK installed with an in-memory reader and no exporter           |
| `sdk-always-metrics` | as `sdk-always`, with metrics also enabled; shows the cost of exemplars on top of spans and metrics |

The differences between consecutive configurations are meaningful: `off` → `api-only` is the cost of the driver's own
code, which drivers control, and `api-only` → `sdk-ratio` → `sdk-always` adds the cost of the SDK and of recording. If
`sdk-ratio` costs nearly as much as `sdk-always`, attribute building is not gated on the sampling decision.

`off` → `metrics-api-only` → `metrics-sdk` isolates the cost of metrics alone, and `sdk-always` → `sdk-always-metrics`
the cost of recording measurements inside sampled spans.

Additionally, when a driver first releases OpenTelemetry support, it SHOULD compare its default configuration (normally
`off`) once against the commit before OpenTelemetry support was added, and record the overhead it measures.

Drivers MUST use their standardized performance testing infrastructure (see
[Performance Benchmarking](../benchmarking/benchmarking.md)) rather than a purpose-built OpenTelemetry benchmark.

Drivers MUST measure the `Small doc insertOne` and `Find one by ID` tasks, through both the synchronous and the
asynchronous API where a driver has both.

The overheads measured are small differences between two noisy numbers. Drivers SHOULD run the whole set of
configurations interleaved and rotate their order between repetitions, run compared configurations on the same host, and
judge the trend over several runs rather than a single run against a threshold.

Drivers SHOULD run the benchmarks in the runtime's default production configuration, with warm-up and iterations as in
[Performance Benchmarking](../benchmarking/benchmarking.md).

Drivers MAY also record the CPU time per operation alongside the throughput score: it excludes waiting on the server, so
it is usually less noisy than throughput.

SDK configurations SHOULD NOT install an exporter or a span processor. Spans are still sampled and recorded without
them; processing cost depends on the host application's choice of processor.

## Future Work

### Query Parametrization

It might be beneficial to implement query parametrization for the `db.query.text` attribute.

One might want to replace dynamic values in queries with placeholders. For example, the query

```json
{ find: "users", filter: { age: { $gt: 30 } } }
```

will be transformed to

```json
{ find: "users", filter: { age: { $gt: "?" } } }
```

for purposes of obfuscating queries in traces or query aggregation.

In the case of CSFLE, the query might already have BSON binary values (with the encrypted subtype) by the time the query
is sent along for tracing, which can also be considered a form of parameterization. In that case, a driver could easily
replace those binary values with placeholders (assuming the encrypted blobs are irrelevant for logging).

### Metrics

- Move the metric prose tests into the unified test format once it has a metric expectation schema.
- `db.client.response.returned_rows`, once per-batch document accounting for cursors is settled.
- Promote the connection pool metrics from SHOULD to MUST when the semantic conventions mark them stable.

## Design Rationale

### No URI options

Enabling tracing may have performance and security implications. Copying and using a connection string that enables
tracing may have unexpected negative outcome.

Further, we already have two attributes that configure tracing, and we expect there might be more.

A URI options can be added later if we realise our users need it, while the opposite is not easily accomplished.

### Wire protocol version gate instead of a hello capability

An alternative was for servers to advertise support via a `hello` response field. Gating on `maxWireVersion` was chosen
instead: the wire protocol version acts as the schema contract for the telemetry payload, so drivers know exactly which
fields a server accepts, and any future payload additions require a wire version bump rather than a second, parallel
negotiation mechanism.

### BSON document instead of a bare traceparent string

Carrying the traceparent inside a BSON document allows future propagation fields to be added to the same section without
redesigning the payload format.

### Log correlation relies on the current span rather than on log message fields

Every OpenTelemetry log integration (Java MDC bridges, Python `LoggingInstrumentor`, .NET `ActivityTrackingOptions`,
Rust `tracing-opentelemetry`, Node.js logger instrumentations, Ruby `opentelemetry-instrumentation-logger`) reads the
current span when a record is created. A driver that [logs through such a framework](#logging-through-a-framework) gets
correlation for free if it emits each message while the right span is current. Writing the trace id and span id into
messages instead would duplicate what the integration adds. It would also not help on its own: if a message is emitted
while a different span is current, the integration and the driver stamp two different span ids on the same line. When
this section was written, two implementations with native tracing emitted "Command started" under the operation span and
"Command succeeded" under the command span, so the scope requirement addresses an observed problem, not a hypothetical
one.

### Trace context fields only for driver-managed log output

When no integration can read the trace context, the driver is the only component that can add the trace id and span id,
so the fields are limited to drivers with driver-managed log output. The criterion is whether the receiver can read the
trace context, not who owns the output. Go's `LogSink` is application code, yet it receives no `context.Context`, so it
falls on the driver-managed side.

The field names follow OpenTelemetry's convention for trace context in non-OTLP log formats, so backends recognise them.
They are added once per message rather than per destination, because the driver cannot know where a user callback
forwards a record. If a record is forwarded into an instrumented framework, the driver and the integration write the
same names, and the same values, since the scope requirement applies to these drivers too.

### Prose tests for log correlation

The unified test runner cannot observe which span was current when a message was emitted, and `runOnRequirements` cannot
express "drivers with [driver-managed log output](#driver-managed-log-output)". A unified test skipped by half the
drivers would read as non-compliance. Prose tests describe both checks once and let each driver run what applies.

### One duration measurement per command attempt

The semantic conventions define `db.client.operation.duration` so that its value matches the duration of the database
span it accompanies, and their MongoDB example uses the command name as `db.operation.name`. The command span is that
span. Measuring the driver operation instead would fold server selection, checkout and retries into one number that no
server-side metric can be compared with. Retries appear as additional samples, which is what an operator alerting on a
high percentile wants to see.

### Actual server in `server.address` on metrics

The semantic conventions describe `server.address` on client metrics as the configured target. For a replica set the
value of the metric is per-node latency, the cardinality is bounded by topology size, and the command span already
carries the same value, so the two signals stay joinable.

### No `db.query.summary` on metrics

The summary embeds collection names and multiplies series. The command span carries it for the cases where it matters.

### Metrics enabled independently of tracing

Metrics are cheap, unsampled and normally always on; traces are sampled and often switched off to save backend cost.
Coupling the two would force applications that want only latency histograms to pay for spans, or lose histograms when
they turn tracing off. The existing tracing variable keeps its meaning so that no shipped driver changes behavior.

### Metrics disabled by default

Some database clients in other ecosystems emit metrics by default, gated only on an SDK listener being present. This
specification forbids detecting the SDK, tracing is disabled by default, and a silent default change would double-count
for applications that already collect driver metrics through an ecosystem framework.

### Client identity through `appName`

Instruments are shared per Meter, so several `MongoClient` instances in one process are told apart by an attribute.
Other clients use a random per-instance id, an application name, or an address string; the semantic conventions have an
open issue on the question. `appName` is stable across restarts, chosen by the user, already configured for the
handshake, and produces series a dashboard can name. Folding it into the pool name would leave
`db.client.operation.duration` without client identity.

### Exemplars by span scope rather than by hand

Every OpenTelemetry SDK attaches exemplars by reading the current sampled span when a measurement is recorded. As with
log correlation, the driver's job is to make the right span current; constructing exemplars in the driver would
duplicate the SDK and would not work without it.

### No first-response latency and no per-connection attributes

Some clients record both time to first response and time to completion per command; MongoDB returns one reply per
command, so only completion is recorded. Some clients offer per-connection granularity behind a default-off switch with
a cardinality warning; this specification keeps connection identifiers out of metric attributes altogether.

### Prose tests for metrics

The unified test runner has no metric expectations and cannot observe which span is current when a measurement is
recorded.

## Changelog

- 2026-MM-DD: Added the Instrumenting Metrics section: drivers record `db.client.operation.duration` per command attempt
    and SHOULD record the connection pool metrics, under an enablement switch independent of tracing, with
    `db.mongodb.client.name` identifying the client, and record each measurement while its covering span is current so
    that SDK exemplars link metrics to traces (DRIVERS-3767).

- 2026-11-12: Added the Correlating Log Messages with Traces section: covered log messages MUST be emitted while their
    covering span is current, and drivers with driver-managed log output SHOULD add the trace context fields defined in
    the Logging specification (DRIVERS-3739).

- 2026-11-04: Added the Performance Implications section (DRIVERS-3620).

- 2026-10-26: Added a non-normative description of expected server behavior for propagated trace context: the server may
    ignore it, may continue only sampled traces and may drop them under its own rate limiting, and does not expose it in
    server diagnostics such as logs, the profiler, `currentOp`, or slow-query logs.

- 2026-08-19: Specified the `error.type` attribute on command spans, which drivers MUST add when a command fails and
    which matches `db.response.status_code` when the command failed with a server error and is otherwise the name of the
    exception class associated with that command's failure. Specified that drivers MUST NOT set it when the command
    succeeds, that it SHOULD have a low cardinality, and that operation spans MUST NOT carry it unless the operation
    itself fails, in which case it matches the operation span's `exception.type`.

- 2026-08-11: Specified that each `getMore` command is nested under its own new operation span, sibling to the operation
    span of the command that created the cursor, when the caller drives cursor iteration. Specified that
    `db.mongodb.cursor_id` MUST be added to operation spans and to command spans that create a cursor with a non-zero id
    or that operate on a single existing cursor, and MUST be omitted rather than set to `0` when no server-side cursor
    remains.

- 2026-07-31: Allowed the `update` test to accept `multi` and `upsert` at their default values, and added `initialData`
    to the operation tests that create or modify collections.

- 2026-07-21: Add trace context propagation to the server via the `OP_MSG` telemetry section (DRIVERS-3454).

- 2026-06-16: Clarified that the `db.query.text` attribute should be serialized to Relaxed Extended JSON.

- 2026-02-09: Renamed `db.system` to `db.system.name` according to the corresponding update of OpenTelemetry semantic
    conventions.
