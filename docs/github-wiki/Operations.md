# Operations and recovery

[Home](Home) · [Getting started](Getting-Started) · [Architecture](Architecture)

## Everyday operations

| Need | Guide |
| --- | --- |
| Install, start and check the service | [Release operations](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/operations.md#install-and-start) |
| Verify, back up and restore | [Backup and restore](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/operations.md#backup-and-restore) |
| Plan upgrades, check catalog state and maintain storage | [Managed dataset operations](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/operations.md#managed-datasets) |
| Run a single-node container evaluation | [Container preview](https://github.com/oeljeklaus-you/TripleBit/blob/v0.14.0/docs/container.md) |

## Verified backup workflow

From the [Getting started](Getting-Started) example, stop the demo service
and verify into fresh backup/restore directories:

```sh
bin/triplebit dataset-verify "$db"
bin/triplebit dataset-backup "$db" "$demo_dir/backup"
bin/triplebit dataset-backup-verify "$demo_dir/backup"
bin/triplebit dataset-restore "$demo_dir/backup" "$demo_dir/restored"
bin/triplebit dataset-verify "$demo_dir/restored"
```

Confirm application query results after restoring. Retain the original store
until the new deployment has been checked. Backup recovery is not replication.

## Deployment boundaries

Use a dedicated OS account and durable storage; keep backups independent.
The service is intended for trusted-loopback deployment. It does not
provide a production shared-access security or automatic failover promise.
Use the [release acceptance checklist](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/single-node-readiness.md)
for exact Mac/Linux qualification and remaining application gates.
Review [security guidance](https://github.com/oeljeklaus-you/TripleBit/blob/main/SECURITY.md)
and [verified scope](https://github.com/oeljeklaus-you/TripleBit/blob/main/docs/capability-evidence.md)
before deployment.
