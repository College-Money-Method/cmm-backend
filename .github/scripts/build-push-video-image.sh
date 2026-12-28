#!/usr/bin/env bash
set -euo pipefail

# The video pipeline image is built from the same source tree as the API image
# but with ffmpeg baked in. The ECS task definition points at the mutable
# "$ENV-latest" tag, so pushing it is the whole deploy — RunTask pulls the image
# fresh on every launch and there is no service to roll.

# The "$ENV-" prefix and --provenance=false match build-push-image.sh; see the
# note there on the ECR lifecycle policy.
docker build \
  --provenance=false \
  -f Dockerfile.video \
  -t "$ECR_REGISTRY/$VIDEO_ECR_REPOSITORY:$ENV-$IMAGE_TAG" \
  -t "$ECR_REGISTRY/$VIDEO_ECR_REPOSITORY:$ENV-latest" \
  .

docker push "$ECR_REGISTRY/$VIDEO_ECR_REPOSITORY:$ENV-$IMAGE_TAG"
docker push "$ECR_REGISTRY/$VIDEO_ECR_REPOSITORY:$ENV-latest"
