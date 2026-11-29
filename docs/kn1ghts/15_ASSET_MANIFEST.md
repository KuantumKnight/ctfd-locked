# Asset manifest

## Manifest fields

| Field                  | Meaning                                             |
| ---------------------- | --------------------------------------------------- |
| asset_id               | Stable content reference                            |
| version and digest     | Immutable byte identity and integrity record        |
| content_type and bytes | Validated media metadata                            |
| visibility             | Public shell, authorized participant, or staff only |
| release_scope          | Mission, stage or wave requirement where applicable |
| alt or transcript      | Accessible equivalent for meaningful media          |
| source and license     | Origin, attribution, and redistribution permission  |
| fallback_id            | Approved replacement when media is unavailable      |

## Delivery and build rules

Public art may be shipped as cacheable shell assets. Protected files live in private storage and are served after entitlement evaluation. If delegated download links are used, set a short lifetime consistent with withdrawal expectations and verify they cannot reveal storage layout or other assets. Keep private paths, filenames and manifests out of public builds.

## Review and acceptance

Check digest, safe content type, dimensions or runtime, rights, metadata stripping, private storage policy and fallback. Reject unresolved references. Test before-release, after-release, withdrawal and cross-team isolation for synthetic files. Validate cache directives end to end.
