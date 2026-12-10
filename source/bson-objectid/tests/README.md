# BSON ObjectID Tests

## Introduction

This document describes the prose tests for the timestamp-based factory method of the ObjectID class defined in the
[BSON ObjectID specification](../objectid.md). These tests do not require a MongoDB deployment and have no topological
requirements.

### 1. Boundary for second zero

Call the factory with the seconds value `0` and verify that the resulting ObjectID equals `000000000000000000000000`.

### 2. Boundary for a known timestamp

Call the factory with the seconds value `1704067200` and verify that the resulting ObjectID equals
`659200800000000000000000`.

### 3. Boundary for the maximum timestamp

Call the factory with the seconds value `4294967295` and verify that the resulting ObjectID equals
`ffffffff0000000000000000`.

### 4. Ordering against generated ObjectIDs

Generate an ObjectID with the driver's standard generation behavior and read its timestamp `s` with the timestamp
accessor or, if the driver does not provide one, by decoding the first four bytes as an unsigned big-endian integer.
Verify that the boundary created for `s` compares lower than or equal to the generated ObjectID, and that the boundary
created for `s + 1` compares greater than it.

### 5. Rejection of negative seconds

If the factory's input type can represent the value, call the factory with the seconds value `-1` and verify that the
factory raises an error.

### 6. Rejection of seconds above the maximum

If the factory's input type can represent the value, call the factory with the seconds value `4294967296` and verify
that the factory raises an error.

### 7. Truncation of sub-second precision

If the factory accepts date and time inputs, call it with a date and time input that includes sub-second precision and
verify that the resulting ObjectID equals the boundary value of the same second without sub-second precision.

### 8. Rejection of dates before the epoch

If the factory accepts date and time inputs, call it with the date and time `1969-12-31T23:59:59Z` and verify that the
factory raises an error.

### 9. Rejection of pre-epoch inputs that round to a negative value

If the factory accepts date and time inputs, call it with the date and time `1969-12-31T23:59:59.500Z` and verify that
the factory raises an error; rounding down of the input to whole seconds produces `-1`.

### 10. Rejection of unsupported input types

Drivers whose factory signature permits unsupported input types MUST run this test; other drivers MUST skip it. Call the
factory with an input whose type is not supported and verify that the factory raises an error.

### 11. Rejection of non-finite numeric values

If the factory's input type can represent the values, call the factory with `NaN`, positive infinity and negative
infinity and verify that each call raises an error.

### 12. Interpreting naive date and time inputs as UTC

If the factory accepts a date and time type that does not include time zone information, call it with the value
corresponding to `2024-01-01T00:00:00` without time zone information and verify that the resulting ObjectID equals
`659200800000000000000000`.
