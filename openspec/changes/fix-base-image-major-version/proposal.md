## Why

Lambda MicroVMs now echoes `baseImageVersion` as `major.minor` (measured
`4.3` on 2026-12-24, `AWS_API_NOTES.md` Q195) while
`create`/`update-microvm-image` accept only the major. Both SDKs dropped a
minor only when it was zero, so every build composed on a base image published
on managed version 4 failed with `ValidationException: Invalid
baseMicroVMImageVersion: 4.3`, including the agent templates.

## What Changes

- The `baseImageVersion` sent by templates, `rayito image publish`, `rayito
  setup` and `RayitoMicrovmImage` is the major of the value at hand.
- Version reuse compares majors, so an echoed `4.3` satisfies a request for
  `4` and an unchanged template is not rebuilt. A new major still rebuilds.
- Shared vectors in `testdata/images/base-version-vectors.json`.

## Capabilities

### Modified Capabilities

- `declarative-templates`: the inherited `baseImageVersion` is the major, and
  reuse compares majors.

## Impact

`clients/python` and `clients/typescript`; no change to `rayd`, the images,
`proto/`, `infra/` or any public signature. A newer minor of the same managed
major no longer counts as a configuration change: `force`/`skip_cache()`
rebuilds.
