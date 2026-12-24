## Decisions

- D1. The request carries the major only, normalised where the desired
  configuration is composed (`inherited_configuration` and
  `desired_configuration`, and their TypeScript twins), which covers every
  sender. A value that is not `N` or `N.M` passes through for AWS to reject.
- D2. Reuse compares the normalised form of both sides. The minor is chosen by
  the platform and cannot be requested, so comparing it would rebuild on every
  call. Trimming only the request (the lab workaround) has that defect.
- D3. No rebuild is triggered by a new minor alone. Detecting it would need a
  `list-managed-microvm-image-versions` call per build, and that call lists
  majors only.
