#!/usr/bin/env bash
# Publish the CV site to the S3 bucket created by infra/cloudfront-s3-site.yaml
# and refresh the CloudFront cache.
#
# Usage:
#   STACK_NAME=cv-site AWS_REGION=eu-central-1 scripts/deploy.sh [--dry-run]
#   BUCKET=my-bucket DISTRIBUTION_ID=E123ABC scripts/deploy.sh   # skip the stack lookup
#
# Only public site files are uploaded. Tests, infrastructure, docs and the
# legacy main.html stay in the repository.
set -euo pipefail

STACK_NAME="${STACK_NAME:-cv-site}"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-eu-central-1}}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DRY_RUN=()
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=(--dryrun)
elif [[ $# -gt 0 ]]; then
  echo "Unknown argument: $1 (only --dry-run is supported)" >&2
  exit 2
fi

command -v aws >/dev/null 2>&1 || { echo "The AWS CLI v2 is required: https://aws.amazon.com/cli/" >&2; exit 1; }

stack_output() {
  aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

BUCKET="${BUCKET:-$(stack_output BucketName)}"
DISTRIBUTION_ID="${DISTRIBUTION_ID:-$(stack_output DistributionId)}"
if [[ -z "$BUCKET" || "$BUCKET" == "None" || -z "$DISTRIBUTION_ID" || "$DISTRIBUTION_ID" == "None" ]]; then
  echo "Could not resolve the bucket or distribution from stack '$STACK_NAME' in $REGION." >&2
  exit 1
fi

cd "$ROOT"
for required in index.html 404.html robots.txt assets/css/site.css assets/js/site.js; do
  [[ -f "$required" ]] || { echo "Missing $required; run from a complete checkout." >&2; exit 1; }
done

# Cache busting: pages reference CSS/JS as file.css?v=<content hash>, so browsers
# fetch new styles and scripts as soon as a new page is deployed, while unchanged
# assets can be cached for a long time. The repository copies keep plain URLs.
content_hash() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -c1-12
  else shasum -a 256 "$1" | cut -c1-12
  fi
}
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
CSS_V="$(content_hash assets/css/site.css)"
NOSCRIPT_V="$(content_hash assets/css/noscript.css)"
JS_V="$(content_hash assets/js/site.js)"
for page in index.html 404.html; do
  sed -e "s#assets/css/site\.css\"#assets/css/site.css?v=$CSS_V\"#g" \
      -e "s#assets/css/noscript\.css\"#assets/css/noscript.css?v=$NOSCRIPT_V\"#g" \
      -e "s#assets/js/site\.js\"#assets/js/site.js?v=$JS_V\"#g" \
      "$page" > "$STAGE/$page"
done

# upload <local dir> <pattern> <content type> <cache control>
# Always re-uploads (cp, not sync) so metadata changes are applied too.
upload() {
  aws s3 cp "$1" "s3://$BUCKET/$1" --recursive --region "$REGION" --only-show-errors \
    --exclude "*" --include "$2" --content-type "$3" --cache-control "$4" ${DRY_RUN[@]+"${DRY_RUN[@]}"}
}

LONG="public, max-age=31536000, immutable"   # fonts never change; CSS/JS URLs change with their content
DAY="public, max-age=86400"
FIVE_MIN="public, max-age=300"

echo "Uploading assets to s3://$BUCKET ..."
upload assets/fonts "*.woff2" "font/woff2" "$LONG"
upload assets/fonts "*.txt" "text/plain; charset=utf-8" "$DAY"
upload assets/img "*.svg" "image/svg+xml" "$DAY"
upload assets/img "*.png" "image/png" "$DAY"
upload assets/img "*.jpg" "image/jpeg" "$DAY"
upload assets/css "*.css" "text/css; charset=utf-8" "$LONG"
upload assets/js "*.js" "text/javascript; charset=utf-8" "$LONG"

echo "Removing files that no longer exist locally ..."
aws s3 sync assets "s3://$BUCKET/assets" --region "$REGION" --only-show-errors --delete --size-only \
  ${DRY_RUN[@]+"${DRY_RUN[@]}"}

echo "Uploading pages ..."
for page in index.html 404.html; do
  aws s3 cp "$STAGE/$page" "s3://$BUCKET/$page" --region "$REGION" --only-show-errors \
    --content-type "text/html; charset=utf-8" --cache-control "$FIVE_MIN" ${DRY_RUN[@]+"${DRY_RUN[@]}"}
done
aws s3 cp robots.txt "s3://$BUCKET/robots.txt" --region "$REGION" --only-show-errors \
  --content-type "text/plain; charset=utf-8" --cache-control "$DAY" ${DRY_RUN[@]+"${DRY_RUN[@]}"}

if [[ ${#DRY_RUN[@]} -eq 0 ]]; then
  echo "Invalidating CloudFront distribution $DISTRIBUTION_ID ..."
  aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" --paths "/*" \
    --query "Invalidation.Id" --output text
else
  echo "Dry run: skipped the CloudFront invalidation."
fi
echo "Done."
