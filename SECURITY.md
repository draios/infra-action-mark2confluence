# Security Policy

## Reporting a vulnerability

Please don't open a public issue or pull request for a security problem.
Report it privately to [opensource+security@sysdig.com](mailto:opensource+security@sysdig.com)
(the same contact as [draios/sysdig](https://github.com/draios/sysdig/blob/dev/SECURITY.md)).

Please include:

- the affected version (release tag or commit SHA)
- a description of the issue and the steps to reproduce it
- the impact you expect (for example, credential exposure or code execution in the workflow)

## Supported versions

Only the latest release (the newest `vX.Y.Z` tag) gets security fixes.
Pin the action by commit SHA, with the tag as a comment, and update to the latest release:

```yaml
uses: draios/infra-action-mark2confluence@<commit sha> # vX.Y.Z
```
