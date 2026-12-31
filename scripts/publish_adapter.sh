#!/usr/bin/env bash
set -euo pipefail
[[ "$GITHUB_REF_NAME" =~ ^adapter-v([0-9]+\.[0-9]+\.[0-9]+)$ ]] || exit 1
version=${BASH_REMATCH[1]}
package="$(printf '%s' "$GITHUB_REPOSITORY_OWNER" | tr '[:upper:]' '[:lower:]')/georelay-adapter"
image="ghcr.io/$package"
printf '%s' "$GHCR_TOKEN" | docker login ghcr.io -u "$GITHUB_ACTOR" --password-stdin
unset GHCR_TOKEN
trap 'docker logout ghcr.io >/dev/null' EXIT
# Never move a published version. An inaccessible registry is not an absent tag.
if error=$(docker buildx imagetools inspect "$image:$version" 2>&1); then
  echo 'Adapter version already published' >&2
  exit 1
fi
[[ "$error" == *"$image:$version: not found" ]] || { echo "Unable to verify registry version" >&2; exit 1; }
members=()
for arch in amd64 arm64; do
  docker load -i "$RUNNER_TEMP/images/$arch.tar"
  meta=$(docker image inspect -f '{{.Os}}/{{.Architecture}} {{index .Config.Labels "org.opencontainers.image.revision"}}' "tested:$arch")
  [[ "$meta" == "linux/$arch $GITHUB_SHA" ]]
  tag="$image:$version-$arch"
  docker tag "tested:$arch" "$tag"
  docker push "$tag" | tee "$RUNNER_TEMP/push-$arch"
  digest=$(sed -nE 's/^.*digest: (sha256:[0-9a-f]{64}) .*/\1/p' "$RUNNER_TEMP/push-$arch")
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]]
  members+=("$image@$digest")
done
docker buildx imagetools create -t "$image:$version" "${members[@]}"
docker buildx imagetools inspect "$image:$version" --raw > "$RUNNER_TEMP/index.json"
python3 - "$RUNNER_TEMP/index.json" "${members[@]}" <<'PY'
import json, sys
items = json.load(open(sys.argv[1]))["manifests"]
actual = {(m["platform"]["os"], m["platform"]["architecture"]): m["digest"] for m in items}
expected = {("linux", arch): ref.split("@")[1] for arch, ref in zip(("amd64", "arm64"), sys.argv[2:])}
if len(items) != 2 or actual != expected:
    raise SystemExit("Registry index does not match the verified images")
PY
