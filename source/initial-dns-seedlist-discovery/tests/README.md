# Initial DNS Seedlist Discovery tests

This directory contains platform-independent tests that drivers can use to prove their conformance to the Initial DNS
Seedlist Discovery spec.

## Prose Tests

For the following prose tests, it is assumed drivers are be able to stub DNS results to easily test invalid DNS
resolution results.

### 1. Allow SRVs with fewer than 3 `.` separated parts

When running validation on an SRV string before DNS resolution, do not throw a error due to number of SRV parts.

- `mongodb+srv://localhost`
- `mongodb+srv://mongo.local`

### 2. Throw when return address does not end with SRV domain

When given a returned address that does NOT end with the original SRV's domain name, throw a runtime error.

For this test, run each of the following cases:

- the SRV `mongodb+srv://localhost` resolving to `localhost.mongodb`
- the SRV `mongodb+srv://mongo.local` resolving to `test_1.evil.local`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `blogs.evil.com`

Remember, the domain of an SRV with one or two `.` separated parts is the SRVs entire hostname.

### 3. Throw when return address is identical to SRV hostname

When given a returned address that is identical to the SRV hostname and the SRV hostname has fewer than three `.`
separated parts, throw a runtime error.

For this test, run each of the following cases:

- the SRV `mongodb+srv://localhost` resolving to `localhost`
- the SRV `mongodb+srv://mongo.local` resolving to `mongo.local`

### 4. Throw when return address does not contain `.` separating shared part of domain

When given a returned address that does NOT share the domain name of the SRV record because it's missing a `.`, throw a
runtime error.

For this test, run each of the following cases:

- the SRV `mongodb+srv://localhost` resolving to `test_1.cluster_1localhost`
- the SRV `mongodb+srv://mongo.local` resolving to `test_1.my_hostmongo.local`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `cluster.testmongodb.com`

### 5. srvHostValidator accepts a host the default verification would reject

When `srvHostValidator` is configured, it replaces the default verification entirely, so a returned address that the
default verification check would reject must be accepted if the validator returns `true`.

Configure a validator that returns `true` for every host name, then run each of the following cases:

- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `blogs.evil.com`, which does not share the SRV's domain name,
    produces a seedlist containing `blogs.evil.com`
- the SRV `mongodb+srv://mongo.local` resolving to `mongo.local`, which does not add a domain level to an SRV hostname
    with fewer than three `.` separated parts, produces a seedlist containing `mongo.local`

### 6. Reject a host the default verification would accept

Configure a validator that returns `false` for every host name and assert that the SRV `mongodb+srv://blogs.mongodb.com`
resolving to `cluster.mongodb.com` throws an error, even though the returned address shares the SRV's domain name.

### 7. The validator receives the normalized host name

The returned address is normalized before verification, so the validator must be passed the normalized form rather than
the address exactly as returned by DNS.

Configure a validator that records the host names it is passed and returns `true`, then run the SRV
`mongodb+srv://blogs.mongodb.com` resolving to `CLUSTER.MONGODB.COM.` and assert that the validator was passed
`cluster.mongodb.com`.

### 8. Wrap an error raised by the validator

When the validator raises an error during initial seedlist resolution, the driver must catch it and re-raise it wrapped
in a driver error rather than letting it propagate unchanged.

Configure a validator that raises an error and assert that the SRV `mongodb+srv://blogs.mongodb.com` resolving to
`cluster.mongodb.com` throws an error which retains the error raised by the validator.

### 9. Throw when both `srvAllowedHostsSuffix` and `srvHostValidator` are configured

The two options are mutually exclusive.

Assert that configuring a MongoClient with both `srvAllowedHostsSuffix=.mongodb.com` and any `srvHostValidator` throws
an error.

### 10. Accept a mixed case returned address with `srvAllowedHostsSuffix`

Returned addresses must be normalized before verification.

Configure a MongoClient with `srvAllowedHostsSuffix=.mongodb.com` and assert that the SRV
`mongodb+srv://blogs.mongodb.com` resolving to `CLUSTER.MONGODB.COM.` produces a seedlist containing
`cluster.mongodb.com`.

### 11. Throw when `srvHostValidator` is not callable

Drivers whose language cannot express a non-callable value for `srvHostValidator` -- because the type is checked when
the program is compiled -- MUST skip this test.

Assert that configuring a MongoClient with a `srvHostValidator` that is not callable, such as the string
`"notacallable"`, throws a error.

### 12. Accept a reserved single label as `srvAllowedHostsSuffix`

A single label is a public suffix under the Public Suffix List's `*` rule, but the names reserved for private or special
use listed in [srvAllowedHostsSuffix](../initial-dns-seedlist-discovery.md#srvallowedhostssuffix) must be accepted
despite that.

Configure a MongoClient with `srvAllowedHostsSuffix=localhost` and assert that the SRV `mongodb+srv://cluster.localhost`
resolving to `db.cluster.localhost` produces a seedlist containing `db.cluster.localhost`.

### 13. Throw when `srvHostValidator` is used with a non-SRV URI

`srvHostValidator` only has an effect on SRV resolution, so it MUST NOT be accepted alongside a non-SRV URI.

Assert that configuring a MongoClient with any `srvHostValidator` and the non-SRV URI `mongodb://localhost:27017` throws
an error.

### 14. Throw when `srvHostValidator` returns a non-boolean value

Drivers whose language cannot express a non-boolean return value for `srvHostValidator` -- because the type is checked
when the program is compiled -- MUST skip this test. During initial seedlist resolution, a validator that returns a
value that is not a bool results in an error.

Configure a validator that returns the string `"true"` and assert that the SRV `mongodb+srv://blogs.mongodb.com`
resolving to `cluster.mongodb.com` throws an error.

### 15. Accept an underscore in `srvAllowedHostsSuffix`

Drivers MUST NOT apply hostname syntax validation to `srvAllowedHostsSuffix` beyond the steps listed in
[srvAllowedHostsSuffix](../initial-dns-seedlist-discovery.md#srvallowedhostssuffix), so a value containing an underscore
must be accepted.

Configure a MongoClient with `srvAllowedHostsSuffix=.my_domain.net` and assert that the SRV
`mongodb+srv://blogs.my_domain.net` resolving to `cluster.my_domain.net` produces a seedlist containing
`cluster.my_domain.net`.

### 16. Do not connect to a host outside the SRV domain through a crafted returned address

A returned SRV address is validated by comparing it with the original SRV's domain name, and then parsed again when the
driver builds a seed address and connects. If validation and parsing disagree about where the host name ends, a returned
address can pass validation while the driver connects to a different host. For example, a driver that accepts any
returned address ending in the SRV's domain name, and later treats `[` ... `]` as the host, will connect to
`attacker.example` when given `[attacker.example].mongodb.com`.

This test uses a local server that stands in for the attacker. Its host name is not under the SRV domain, so the driver
must not connect to it in any of the cases below.

**Setup:**

- A MongoDB server is listening on `localhost:27017`.
- Make sure `localhost.test.build.10gen.cc` resolves to `127.0.0.1` if using a stub DNS responder for A records.
- Stub the SRV lookup so the returned address is the one given for the case. The port in the SRV record is `27017`.
- Set `serverSelectionTimeoutMS=2000` and `tlsInsecure=true` for all test cases.
    - Host name verification must not be what stops the connection: this test is about how the returned address is
        interpreted, not about certificate validation.

**Control case.** The SRV `mongodb+srv://test1.test.build.10gen.cc` resolving to `localhost.test.build.10gen.cc`.
Connect and run a `ping`. Expect no errors.

**Attack cases.** Use connection string `mongodb+srv://blogs.mongodb.com`. Run the test with each of the following stub
SRV record configs. Connect to the specified SRV address with `serverSelectionTimeoutMS=2000` and `tlsInsecure=true` set
and run a `ping`.

- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `[localhost.test.build.10gen.cc].mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc/mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc/.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc#.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc?.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc\.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc:27017.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc,x.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `localhost.test.build.10gen.cc<NUL>.mongodb.com`, where `<NUL>`
    is the NUL byte (`U+0000`)

Assert that no `ServerHeartbeatSucceededEvent` events were recorded. Assert that the driver returns an error either
during connection or when running a `ping`.

> [!NOTE]
> We can't rely *only* on a command such as `ping`. When the server is a replica set, the driver discards a seed that is
> not in the server's member list immediately after the handshake, so a command can fail even though the driver did
> reach the attacker's server.
>
> Drivers that cannot observe handshakes SHOULD run this test against a standalone server, where a successful `ping` is
> sufficient.

Drivers that support `srvAllowedHostsSuffix` MUST also run each case with `srvAllowedHostsSuffix=.mongodb.com` set.

### 17. `srvHostValidator` bypasses the hostname label requirement

When `srvHostValidator` is configured, the validator callback is the complete verdict, so the
[hostname label requirement](../initial-dns-seedlist-discovery.md#hostname-label-requirement) is not applied. A returned
address with a label that the requirement would reject must be accepted if the validator returns `true`.

Configure an `srvHostValidator` that returns `true` for every host name, then run each of the following cases:

- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `cluster!.mongodb.com`, which has a label containing a
    character other than ASCII letters, digits, `-` and `_`, produces a seedlist containing `cluster!.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `cluster+1.mongodb.com` produces a seedlist containing
    `cluster+1.mongodb.com`
- the SRV `mongodb+srv://blogs.mongodb.com` resolving to `cluster!.evil.com`, which fails both the label requirement and
    the domain check, produces a seedlist containing `cluster!.evil.com`

Then configure a validator that returns `false` for every host name and assert that the SRV
`mongodb+srv://blogs.mongodb.com` resolving to `cluster!.mongodb.com` throws an error.

## Test Setup

The tests in the `replica-set` directory MUST be executed against a three-node replica set on localhost ports 27017,
27018, and 27019 with replica set name `repl0`.

The tests in the `load-balanced` directory MUST be executed against a load-balanced sharded cluster with the mongos
servers running on localhost ports 27017 and 27018 and `--loadBalancerPort` 27050 and 27051, respectively (corresponding
to the script in
[drivers-evergreen-tools](https://github.com/mongodb-labs/drivers-evergreen-tools/blob/master/.evergreen/run-load-balancer.sh)).
The load balancers, shard servers, and config servers may run on any open ports.

The tests in the `sharded` directory MUST be executed against a sharded cluster with the mongos servers running on
localhost ports 27017 and 27018. Shard servers and config servers may run on any open ports.

The tests in the `stub` directory do not require a running cluster.

In all cases that require running clusters, the clusters MUST be started with SSL enabled.

To run the tests that accompany this spec, you need to configure the SRV and TXT records with a real name server. The
following records are required for these tests:

```dns
Record                                    TTL    Class   Address
localhost.test.build.10gen.cc.            86400  IN A    127.0.0.1
localhost.sub.test.build.10gen.cc.        86400  IN A    127.0.0.1

Record                                      TTL    Class   Port   Target
_mongodb._tcp.test1.test.build.10gen.cc.    86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test1.test.build.10gen.cc.    86400  IN SRV  27018  localhost.test.build.10gen.cc.
_mongodb._tcp.test2.test.build.10gen.cc.    86400  IN SRV  27018  localhost.test.build.10gen.cc.
_mongodb._tcp.test2.test.build.10gen.cc.    86400  IN SRV  27019  localhost.test.build.10gen.cc.
_mongodb._tcp.test3.test.build.10gen.cc.    86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test5.test.build.10gen.cc.    86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test6.test.build.10gen.cc.    86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test7.test.build.10gen.cc.    86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test8.test.build.10gen.cc.    86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test10.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test11.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test12.test.build.10gen.cc.   86400  IN SRV  27017  localhost.build.10gen.cc.
_mongodb._tcp.test13.test.build.10gen.cc.   86400  IN SRV  27017  test.build.10gen.cc.
_mongodb._tcp.test14.test.build.10gen.cc.   86400  IN SRV  27017  localhost.not-test.build.10gen.cc.
_mongodb._tcp.test15.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.not-build.10gen.cc.
_mongodb._tcp.test16.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.not-10gen.cc.
_mongodb._tcp.test17.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.10gen.not-cc.
_mongodb._tcp.test18.test.build.10gen.cc.   86400  IN SRV  27017  localhost.sub.test.build.10gen.cc.
_mongodb._tcp.test19.test.build.10gen.cc.   86400  IN SRV  27017  localhost.evil.build.10gen.cc.
_mongodb._tcp.test19.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test20.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test21.test.build.10gen.cc.   86400  IN SRV  27017  localhost.test.build.10gen.cc.
_customname._tcp.test22.test.build.10gen.cc 86400  IN SRV  27017  localhost.test.build.10gen.cc.
_mongodb._tcp.test23.test.build.10gen.cc.   86400  IN SRV  8000   localhost.test.build.10gen.cc.
_mongodb._tcp.test24.test.build.10gen.cc.   86400  IN SRV  8000   localhost.test.build.10gen.cc.
_mongodb._tcp.build.10gen.cc.               86400  IN SRV  27017  build.10gen.cc.
_mongodb._tcp.test.build.10gen.cc.          86400  IN SRV  27017  test.build.10gen.cc.

Record                                    TTL    Class   Text
test5.test.build.10gen.cc.                86400  IN TXT  "replicaSet=repl0&authSource=thisDB"
test6.test.build.10gen.cc.                86400  IN TXT  "replicaSet=repl0"
test6.test.build.10gen.cc.                86400  IN TXT  "authSource=otherDB"
test7.test.build.10gen.cc.                86400  IN TXT  "ssl=false"
test8.test.build.10gen.cc.                86400  IN TXT  "authSource"
test10.test.build.10gen.cc.               86400  IN TXT  "socketTimeoutMS=500"
test11.test.build.10gen.cc.               86400  IN TXT  "replicaS" "et=rep" "l0"
test20.test.build.10gen.cc.               86400  IN TXT  "loadBalanced=true"
test21.test.build.10gen.cc.               86400  IN TXT  "loadBalanced=false"
test24.test.build.10gen.cc.               86400  IN TXT  "loadBalanced=true"
```

Notes:

- `test4` is omitted deliberately to test what happens with no SRV record.
- `test9` is missing because it was deleted during the development of the tests.
- The missing `test.` sub-domain in the SRV record target for `test12` is deliberate.
- `test22` is used to test a custom service name (`customname`).
- `test23` and `test24` point to port 8000 (HAProxy) and are used for load-balanced tests.
- The `build.10gen.cc` and `test.build.10gen.cc` SRV records resolve to hostnames identical to the SRV hostname and are
    used to verify that no error is thrown when the resolver and resolved hostnames are identical and the SRV hostname
    has three or more `.` separated parts.

In our tests we have used `localhost.test.build.10gen.cc` as the domain, and then configured
`localhost.test.build.10gen.cc` to resolve to 127.0.0.1.

You need to adapt the records shown above to replace `test.build.10gen.cc` with your own domain name, and update the
"uri" field in the YAML or JSON files in this directory with the actual domain.

## Test Format and Use

These YAML and JSON files contain the following fields:

- `uri`: a `mongodb+srv` connection string
- `srvRecords`: a list of SRV record objects with `target` (the returned host name, exactly as DNS returns it) and
    `port` (an integer). If `srvRecords` is specified, drivers MUST stub the SRV lookup so the returned addresses are
    the ones given by the test. The priority and weight for stubbed SRV records should always be 0. The stubbed resolver
    MUST NOT return TXT records, A records, or any SRV records other than the ones specified.
- `seeds`: the expected set of initial seeds discovered from the SRV record
- `numSeeds`: the expected number of initial seeds discovered from the SRV record. This is mainly used to test
    `srvMaxHosts`, since randomly selected hosts cannot be deterministically asserted.
- `hosts`: the discovered topology's list of hosts once SDAM completes a scan
- `numHosts`: the expected number of hosts discovered once SDAM completes a scan. This is mainly used to test
    `srvMaxHosts`, since randomly selected hosts cannot be deterministically asserted.
- `options`: the parsed [URI options](../../uri-options/uri-options.md) as discovered from the
    [Connection String](../../connection-string/connection-string-spec.md)'s "Connection Options" component and SRV
    resolution (e.g. TXT records, implicit `tls` default).
- `parsed_options`: additional, parsed options from other
    [Connection String](../../connection-string/connection-string-spec.md) components. This is mainly used for asserting
    `UserInfo` (as `user` and `password`) and `Auth database` (as `auth_database`).
- `error`: indicates that the parsing of the URI, or the resolving or contents of the SRV or TXT records included
    errors.
- `comment`: a comment to indicate why a test would fail.
- `ping`: if false, the test runner should not run a "ping" operation.

For each YAML file:

- Create a MongoClient initialized with the `mongodb+srv` connection string.
- Run a "ping" operation unless `ping` is false or `error` is true.

Assertions:

- If `seeds` is specified, drivers SHOULD verify that the set of hosts in the client's initial seedlist matches the list
    in `seeds`. If `numSeeds` is specified, drivers SHOULD verify that the size of that set matches `numSeeds`.

- If `hosts` is specified, drivers MUST verify that the set of ServerDescriptions in the client's TopologyDescription
    eventually matches the list in `hosts`. If `numHosts` is specified, drivers MUST verify that the size of that set
    matches `numHosts`.

- If `options` is specified, drivers MUST verify each of the values under `options` match the MongoClient's parsed value
    for that option. There may be other options parsed by the MongoClient as well, which a test does not verify.

- If `parsed_options` is specified, drivers MUST verify that each of the values under `parsed_options` match the
    MongoClient's parsed value for that option. Supported values include, but are not limited to, `user` and `password`
    (parsed from `UserInfo`) and `auth_database` (parsed from `Auth database`).

- If `error` is specified and `true`, drivers MUST verify that initializing the MongoClient throws an error. If `error`
    is not specified or is `false`, both initializing the MongoClient and running a ping operation must succeed without
    throwing any errors.

- If `ping` is not specified or `true`, drivers MUST verify that running a "ping" operation using the initialized
    MongoClient succeeds. If `ping` is `false`, drivers MUST NOT run a "ping" operation.

    > **Note:** These tests are expected to be run against MongoDB databases with and without authentication enabled. The
    > "ping" operation does not require authentication so should succeed with URIs that contain no userinfo (i.e. no
    > username and password). Tests with URIs that contain userinfo always set `ping` to `false` because some drivers will
    > fail handshake on a connection if userinfo is provided but incorrect.
