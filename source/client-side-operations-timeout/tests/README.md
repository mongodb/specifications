# Client Side Operations Timeouts Tests

______________________________________________________________________

## Deprecation Notice

The Client Side Operations Timeout (CSOT) specification is deprecated, and so are its tests. They will be removed once
all drivers complete the CSOT removal. Drivers MUST NOT add new tests for the `timeoutMS` option.

## Spec Tests

This directory contains a set of YAML and JSON spec tests. Drivers that have not yet removed the functionality MUST
continue to run these as described in the "Unified Test Runner" specification until their CSOT removal is complete.
Because the tests introduced in this specification are timing-based, there is a risk that some of them may
intermittently fail without any bugs being present in the driver. As a mitigation, drivers MAY execute these tests in
two new Evergreen tasks that use single-node replica sets: one with only authentication enabled and another with both
authentication and TLS enabled. Drivers that choose to do so SHOULD use the `single-node-auth.json` and
`single-node-auth-ssl.json` files in the `drivers-evergreen-tools` repository to create these clusters.
