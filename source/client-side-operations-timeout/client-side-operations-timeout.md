# Client Side Operations Timeout

- Status: Deprecated

______________________________________________________________________

## Deprecation Notice

This specification is **deprecated** and will be removed once all drivers complete the CSOT removal. Its content has
been removed.

The `timeoutMS` option and the behavior this specification once defined are no longer covered by any specification.
Drivers MUST NOT implement them, with the exception of the Go driver, which keeps operation-level timeouts as a
Go-specific feature. Other drivers that implement it SHOULD remove it from their codebase. No efforts related to this
specification are allowed other than its removal.

Other specifications do not depend on this feature. Where a requirement concerns retries, server selection, connection
checkout, `withTransaction` or callback timeouts, those specifications permit drivers that provide a per-operation
timeout option to time out earlier; all other requirements are unchanged.

The specification, along with its tests in the [tests](tests/README.md) directory, is kept only until drivers have
removed the functionality. This ensures that no test coverage is lost while the removal is in progress.

## Changelog

- 2026-11-26: Deprecate the specification and remove its content. The specification will be removed once all drivers
    complete the CSOT removal.
