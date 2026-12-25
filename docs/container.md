# Single-node container from source (preview)

Build from a clean, exact checkout. This uses Docker Engine and Buildx with the
Docker driver; the CI smoke targets Linux amd64. The image is built locally,
not published to a registry. It packages the native CLI and the bare Python
service/SDK wheel, not the optional RDF conversion extras or resident helper.

```sh
sha="$(git rev-parse HEAD)"
image="triplebit-source:$sha"
docker buildx build --load --platform linux/amd64 \
  --build-arg "SOURCE_DATE_EPOCH=$(git show -s --format=%ct HEAD)" \
  --tag "$image" .
```

Both official Python base images are pinned by digest. The build downloads
the two Python build-tool wheels with pinned SHA256 hashes; the native build,
wheel build, and runtime wheel install run without network access. This
pins the inputs; identical OCI image bytes across Docker versions are not
asserted. Update the two base images together and rerun the smoke when
refreshing dependencies.

## Start a local, read-only service

Set aside two fresh named volumes. The paths in the image are owned by
UID/GID 10001. Keep these volumes on durable storage; only `/tmp` is
disposable. Custom bind mounts must already be writable by the mapped
container account. Do not solve permission errors by running the app as root.

```sh
docker volume create triplebit-local-data
docker volume create triplebit-local-backups

tb() {
  docker run --rm --interactive --network none --read-only \
    --cap-drop ALL --security-opt no-new-privileges \
    --tmpfs /tmp:rw,nosuid,nodev,mode=1777 \
    --mount type=volume,src=triplebit-local-data,dst=/var/lib/triplebit \
    --mount type=volume,src=triplebit-local-backups,dst=/backup \
    "$image" "$@"
}

tb triplebit dataset-create live
printf '%s\n' 'INSERT DATA { <urn:demo> <urn:status> <urn:ready> }' |
  tb triplebit dataset-update live -

docker run -d --init --name triplebit-local --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp:rw,nosuid,nodev,mode=1777 \
  --mount type=volume,src=triplebit-local-data,dst=/var/lib/triplebit \
  "$image"
docker logs triplebit-local
docker exec triplebit-local python -I -c \
  'from triplebit_http import Client; print(Client("http://127.0.0.1:7878").query("ASK { <urn:demo> <urn:status> <urn:ready> }"))'
```

Wait until the loopback address appears in the logs before querying. The HTTP
service binds only to container loopback, and `--network none` leaves it
accessible through `docker exec` only, not to the host browser or other
containers. Docker control access remains a trusted operator privilege. The
default command denies HTTP writes. To opt in for a trusted local workflow,
replace the image command with
`triplebit-serve live --dataset --allow-update --auth-config /var/lib/triplebit/roles.json`
after provisioning an owner-only role digest file as described in the
[HTTP guide](http.md). Never bake plaintext tokens or real data into an image.
Do not publish ports or treat this as a shared service with TLS, graph-level
permissions, auditing, replication, or high availability.

## Reopen and restore

Stopping and removing the container does not remove its named volumes. Before
maintenance, stop the server; restore to a fresh path, not over the live data.
After the ready URL is printed, the CLI handles SIGTERM by closing its listener
and draining admitted requests, owned workers and maintenance. Configure the
container stop grace to cover admitted request/header and maintenance budgets
(including queued work); the default Docker grace may be insufficient. A forced
kill is crash recovery, not transaction rollback. Reconcile an unknown recorded
write using its original request ID before retrying.

```sh
docker stop triplebit-local
docker rm triplebit-local
tb triplebit dataset-checkpoint live --no-locked-rebuild
tb triplebit dataset-backup live /backup/backup-001
tb triplebit dataset-backup-verify /backup/backup-001
tb triplebit dataset-restore /backup/backup-001 restored
tb triplebit dataset-verify restored --with-version
```

Start a **read-only** service on that particular directory. Reusing the
original default image command would reopen `live`, not `restored`, even
though both directories are on the same volume.

```sh
docker run -d --init --name triplebit-restore-check --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges \
  --tmpfs /tmp:rw,nosuid,nodev,mode=1777 \
  --mount type=volume,src=triplebit-local-data,dst=/var/lib/triplebit \
  "$image" triplebit-serve /var/lib/triplebit/restored --dataset
docker logs triplebit-restore-check
docker exec triplebit-restore-check python -I -c \
  'from triplebit_http import Client; assert Client("http://127.0.0.1:7878").query("ASK { <urn:demo> <urn:status> <urn:ready> }") is True'
docker stop triplebit-restore-check
docker rm triplebit-restore-check
```

Wait for the listener in the logs before the query. The ASK uses the
disposable demo data above; for real recovery, check a fact or digest for
the backup's recovery point, preferably one that distinguishes it from
the current `live`. Finding a fact common to both is not enough to identify
the restored data. The container smoke checks the selector with a source-only
marker added after backup in its disposable fixture. Do not edit your
original dataset just to create such a marker.

If instead restoring into a fresh data volume, you may restore to `live`
**in that new volume** and reuse the image default with the new volume
mounted. Keep the original volume and verified backup. Switching back
after accepting new writes requires reconciling those writes first.

This verifies application-level recovery, not host or disk loss. Copy verified
backups to independent durable storage to protect against losing the host.
The CI smoke checks default write denial, credential-based authorization,
exact RDF after container replacement, and checkpoint, backup and restore.
