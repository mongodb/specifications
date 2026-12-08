# BSON ObjectID

- Status: Accepted
- Minimum Server Version: N/A

______________________________________________________________________

## Abstract

This specification documents the format and data contents of ObjectID BSON values that the drivers and the server
generate when no field values have been specified (e.g. creating an ObjectID BSON value when no `_id` field is present
in a document). It is primarily aimed to provide an alternative to the historical use of the MD5 hashing algorithm for
the machine information field of the ObjectID, which is problematic when providing a FIPS compliant implementation. It
also documents existing best practices for the timestamp and counter fields, and defines a factory method for creating
ObjectID values used as boundaries in range queries.

## META

The keywords "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "MAY", and
"OPTIONAL" in this document are to be interpreted as described in [RFC 2119](https://www.ietf.org/rfc/rfc2119.txt).

## Specification

The [ObjectID](https://www.mongodb.com/docs/manual/reference/method/ObjectId/) BSON type is a 12-byte value consisting
of three different portions (fields):

- a 4-byte value representing the seconds since the Unix epoch in the highest order bytes,
- a 5-byte random number unique to a machine and process,
- a 3-byte counter, starting with a random value.

```text
4 byte timestamp    5 byte process unique   3 byte counter
|<----------------->|<---------------------->|<------------>|
[----|----|----|----|----|----|----|----|----|----|----|----]
0                   4                   8                   12
```

### Timestamp Field

This 4-byte big endian field represents the seconds since the Unix epoch (Jan 1st, 1970, midnight UTC). It is an ever
increasing value that will have a range until about Jan 7th, 2106.

Drivers MUST create ObjectIDs with this value representing the number of seconds since the Unix epoch.

Drivers MUST interpret this value as an **unsigned 32-bit integer** when conversions to language specific date/time
values are created, and when converting this to a timestamp.

Drivers SHOULD have an accessor method on an ObjectID class for obtaining the timestamp value.

### Random Value

A 5-byte field consisting of a random value generated once per process. This random value is unique to the machine and
process.

Drivers MUST NOT have an accessor method on an ObjectID class for obtaining this value.

The random number does not have to be cryptographic. If possible, use a PRNG with OS supplied entropy that SHOULD NOT
block to wait for more entropy to become available. Otherwise, seed a deterministic PRNG to ensure uniqueness of process
and machine by combining time, process ID, and hostname.

### Counter

A 3-byte big endian counter.

This counter MUST be initialised to a random value when the driver is first activated. After initialisation, the counter
MUST be increased by 1 for every ObjectID creation.

When the counter overflows (i.e., hits 16777215+1), the counter MUST be reset to 0.

Drivers MUST NOT have an accessor method on an ObjectID class for obtaining this value.

The random number does not have to be cryptographic. If possible, use a PRNG with OS supplied entropy that SHOULD NOT
block to wait for more entropy to become available. Otherwise, seed a deterministic PRNG to ensure uniqueness of process
and machine by combining time, process ID, and hostname.

### Timestamp-Based Factory

Drivers SHOULD provide a factory method on the ObjectID class that creates a boundary from a given point in time, for
use in range queries on ObjectID fields. A boundary is an ObjectID value whose bytes after the timestamp field are zero.
Drivers MAY name this method idiomatically for their language, for example `createFromTime`.

The factory MUST accept the number of seconds since the Unix epoch as input. Drivers MAY additionally accept
language-specific date and time types. If a driver accepts a date and time type that does not include time zone
information, it MUST interpret the value as UTC. The factory MUST raise an error when the seconds value is not
representable as an unsigned 32-bit integer. Numeric inputs with a fractional part and language-specific date and time
types MUST be converted to whole seconds by rounding toward negative infinity. If the factory accepts input whose type
is not checked at compile time, it MUST raise an error for an unsupported input type.

A boundary ObjectID created for second `s` MUST be a 12-byte value composed of a 4-byte timestamp field containing `s`
followed by 8 zero bytes. Drivers MUST document that values created by this method do not provide the uniqueness
guarantees of generated ObjectIDs and are not intended to be inserted into documents.

The factory MUST behave as if it performed the following steps:

1. If the input type is not supported, raise an error.
2. Convert the input to a seconds value: numeric inputs with a fractional part and language-specific date and time types
    are rounded toward negative infinity.
3. If the seconds value is not representable as an unsigned 32-bit integer, raise an error.
4. Create a 12-byte value: encode the seconds in big endian order in the first four bytes and set the remaining 8 bytes
    to zero.
5. Return an ObjectID with this value.

## Test Plan

Drivers MUST:

- Ensure that the Timestamp field is represented as an unsigned 32-bit representing the number of seconds since the
    Epoch for the Timestamp values:
    - `0x00000000`: To match `"Jan 1st, 1970 00:00:00 UTC"`
    - `0x7FFFFFFF`: To match `"Jan 19th, 2038 03:14:07 UTC"`
    - `0x80000000`: To match `"Jan 19th, 2038 03:14:08 UTC"`
    - `0xFFFFFFFF`: To match `"Feb 7th, 2106 06:28:15 UTC"`
- Ensure that the Counter field successfully overflows its sequence from `0xFFFFFF` to `0x000000`.
- Ensure that after a new process is created through a fork() or similar process creation operation, the "random number
    unique to a machine and process" is no longer the same as the parent process that created the new process.

Prose tests for the [timestamp-based factory](#timestamp-based-factory) are in [tests/README.md](tests/README.md).

## Motivation for Change

Besides the specific exclusion of MD5 as an allowed hashing algorithm, the information in this specification is meant to
align the ObjectID generation algorithm of both drivers and the server.

## Design Rationale

**Timestamp:** The timestamp is a 32-bit **unsigned** integer, as it allows us to extend the furthest date that the
timestamp can represent from the year 2038 to 2106. There is no reason why MongoDB would generate a timestamp to mean a
date before 1970, as MongoDB did not exist back then.

**Random Value:** Originally, this field consisted of the Machine ID and Process ID fields. There were numerous
divergences between drivers due to implementation choices, and the Machine ID field traditionally used the MD5 hashing
algorithm which can't be used on FIPS compliant machines. In order to allow for a similar behaviour among all drivers
**and** the MongoDB Server, these two fields have been collated together into a single 5-byte random value, unique to a
machine and process.

**Counter:** The counter makes it possible to have multiple ObjectIDs per second, per server, and per process. As the
counter can overflow, there is a possibility of having duplicate ObjectIDs if you create more than 16 million ObjectIDs
per second in the same process on a single machine.

**Endianness:** The *Timestamp* and *Counter* are big endian because we can then use `memcmp` to order ObjectIDs, and we
want to ensure an increasing order.

**Timestamp-based factory:** Range queries on ObjectID fields require a boundary derived from a point in time.
Zero-filling the bytes after the timestamp makes the boundary compare lower than or equal to every ObjectID generated in
the same second and greater than every ObjectID generated in previous seconds, so range operators applied to the
boundary select exactly the documents generated from that second onward, and an exclusive upper bound for second `t` is
created from the boundary of second `t + 1`, so that documents generated during second `t` are included. Rounding toward
negative infinity maps every instant before the Unix epoch to a negative seconds value, which the range check rejects;
truncation toward zero would map instants within one second before the epoch to 0 and silently produce a boundary for
the epoch. Date and time types without time zone information are interpreted as UTC so that drivers given the same value
produce the same boundary. The factory is specified as a SHOULD because drivers whose existing public API already
provides an equivalent range-query helper can adopt this section by designating or wrapping that API.

## Backwards Compatibility

This specification requires that the existing *Machine ID* and *Process ID* fields are merged into a single 5-byte
value. This will change the behaviour of ObjectID generation, as well as the behaviour of drivers that currently have
getters and setters for the original *Machine ID* and *Process ID* fields.

Drivers that already provide a method that creates an ObjectID from a date or time MAY keep it. Such methods are not
required to conform to the timestamp-based factory section unless the driver designates them as the factory.

## Reference Implementation

Currently there is no full reference implementation yet.

## Changelog

- 2026-12-08: Add a timestamp-based factory method for creating range query boundary values.

- 2024-07-30: Migrated from reStructuredText to Markdown.

- 2022-10-05: Remove spec front matter and reformat changelog.

- 2019-01-14: Clarify that the random numbers don't need to be cryptographically secure. Add a test to test that the
    unique value is different in forked processes.

- 2018-10-11: Clarify that the *Timestamp* and *Counter* fields are big endian, and add the reason why.

- 2018-07-02: Replaced Machine ID and Process ID fields with a single 5-byte unique value

- 2018-05-22: Initial Release
