#!/usr/bin/env bash
set -euo pipefail

# Tags carry the environment ("prod-<sha>", "dev-<sha>") because dev and prod
# share one ECR repository and its lifecycle policy expires images per prefix.
# A bare "<sha>" tag matches no rule, so a prod image could not be protected.
# --provenance=false pushes one manifest instead of an index with untagged
# attestation children.
TAG="$ENV-$IMAGE_TAG"

docker build \
  --provenance=false \
  -t "$ECR_REGISTRY/$ECR_REPOSITORY:$TAG" \
  -t "$ECR_REGISTRY/$ECR_REPOSITORY:$ENV-latest" \
  .

docker push "$ECR_REGISTRY/$ECR_REPOSITORY:$TAG"
docker push "$ECR_REGISTRY/$ECR_REPOSITORY:$ENV-latest"

echo "image=$ECR_REGISTRY/$ECR_REPOSITORY:$TAG" >> "$GITHUB_OUTPUT"
