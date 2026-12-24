## ADDED Requirements

### Requirement: the managed base version is requested and compared by its major
Every `create`/`update-microvm-image` request of either SDK SHALL carry in
`baseImageVersion` only the major of a value shaped `N` or `N.M`, and SHALL
send any other value unchanged. Version reuse SHALL treat two values with the
same major as the same version.

#### Scenario: a base image echoes a minor version
- **WHEN** `Template.build()` composes on a base version that echoes
  `baseImageVersion: "4.3"`
- **THEN** the request carries `baseImageVersion: "4"`

#### Scenario: an identical rebuild over a minor version
- **WHEN** the built version echoes `4.3` and the same template is built again
- **THEN** neither `create-microvm-image` nor `update-microvm-image` is called

#### Scenario: a new managed major
- **WHEN** the base version now echoes `5.0` and the built one echoes `4.3`
- **THEN** a new version is built
