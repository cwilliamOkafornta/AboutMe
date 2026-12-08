#!/usr/bin/env bash
# Build the site and publish it to the S3 bucket created by
# infra/cloudfront-s3-site.yaml, then refresh the CloudFront cache.
#
# Usage:
#   STACK_NAME=cv-site AWS_REGION=eu-central-1 scripts/deploy.sh [--dry-run]
#   BUCKET=my-bucket DISTRIBUTION_ID=E123ABC SITE_URL=https://cv.example.org/ scripts/deploy.sh
#
# Only the built site is uploaded. Sources, tests, infrastructure and docs stay
# in the repository. Files that are no longer part of the site are removed from
# the bucket only when it is the stack's own bucket; for any other bucket set
# CONFIRM_PRUNE=<bucket name> to allow that.
set -euo pipefail

STACK_NAME="${STACK_NAME:-cv-site}"
REGION="${AWS_REGION:-${AWS_DEFAULT_REGION:-eu-central-1}}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
DRY_RUN=()
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=(--dryrun)
elif [[ $# -gt 0 ]]; then
  echo "Unknown argument: $1 (only --dry-run is supported)" >&2
  exit 2
fi

command -v aws >/dev/null 2>&1 || { echo "The AWS CLI v2 is required: https://aws.amazon.com/cli/" >&2; exit 1; }
command -v "$PYTHON" >/dev/null 2>&1 || { echo "Python 3 is required to build the site." >&2; exit 1; }

stack_output() {
  aws cloudformation describe-stacks --region "$REGION" --stack-name "$STACK_NAME" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text 2>/dev/null || true
}

STACK_BUCKET="$(stack_output BucketName)"
BUCKET="${BUCKET:-$STACK_BUCKET}"
DISTRIBUTION_ID="${DISTRIBUTION_ID:-$(stack_output DistributionId)}"
SITE_URL="${SITE_URL:-$(stack_output SiteUrl)}"
for value in "$BUCKET" "$DISTRIBUTION_ID" "$SITE_URL"; do
  if [[ -z "$value" || "$value" == "None" ]]; then
    echo "Could not resolve the bucket, distribution or site URL from stack '$STACK_NAME' in $REGION." >&2
    exit 1
  fi
done

cd "$ROOT"
DIST="$(mktemp -d)"
trap 'rm -rf "$DIST"' EXIT
echo "Building the site for $SITE_URL ..."
"$PYTHON" scripts/build.py --out "$DIST/site" --site-url "$SITE_URL"
cd "$DIST/site"
rm -f .cv-site-build   # build bookkeeping, never published
for required in index.html de/index.html 404.html robots.txt sitemap.xml assets/css/site.css assets/js/theme.js assets/js/site.js; do
  [[ -f "$required" ]] || { echo "Build output is missing $required." >&2; exit 1; }
done
# Publish only the file types below. Anything else in the build is a mistake.
unexpected="$(find . -type f \
  ! -path './assets/fonts/*.woff2' ! -path './assets/fonts/*.txt' \
  ! -path './assets/img/*.svg' ! -path './assets/img/*.png' ! -path './assets/img/*.jpg' \
  ! -path './assets/css/*.css' ! -path './assets/js/*.js' \
  ! \( -name '*.html' ! -path './assets/*' \) ! -path ./robots.txt ! -path ./sitemap.xml)"
if [[ -n "$unexpected" ]]; then
  printf 'Refusing to publish unexpected files:\n%s\n' "$unexpected" >&2
  exit 1
fi

# upload <local dir> <pattern> <content type> <cache control>
# Always re-uploads (cp, not sync) so metadata changes are applied too.
upload() {
  local dest="s3://$BUCKET/$1"
  [[ "$1" == "." ]] && dest="s3://$BUCKET/"
  aws s3 cp "$1" "$dest" --recursive --region "$REGION" --only-show-errors \
    --exclude "*" --include "$2" --content-type "$3" --cache-control "$4" ${DRY_RUN[@]+"${DRY_RUN[@]}"}
}

# Pages reference CSS and JS as file.css?v=<content hash> (added by the build),
# so assets can be cached for a year and still update on the next deploy.
LONG="public, max-age=31536000, immutable"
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

echo "Uploading pages ..."
upload . "*.html" "text/html; charset=utf-8" "$FIVE_MIN"
upload . "robots.txt" "text/plain; charset=utf-8" "$DAY"
upload . "sitemap.xml" "application/xml; charset=utf-8" "$DAY"

# --delete acts on the whole bucket, so only run it on a bucket that is known
# to hold nothing but this site.
if [[ "$BUCKET" == "$STACK_BUCKET" || "${CONFIRM_PRUNE:-}" == "$BUCKET" ]]; then
  echo "Removing files that no longer exist in the build ..."
  aws s3 sync . "s3://$BUCKET" --region "$REGION" --only-show-errors --delete --size-only \
    ${DRY_RUN[@]+"${DRY_RUN[@]}"}
else
  echo "Skipped removing old files: s3://$BUCKET is not the bucket of stack '$STACK_NAME'." >&2
  echo "If it holds only this site, run again with CONFIRM_PRUNE=$BUCKET." >&2
fi

if [[ ${#DRY_RUN[@]} -eq 0 ]]; then
  echo "Invalidating CloudFront distribution $DISTRIBUTION_ID ..."
  aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" --paths "/*" \
    --query "Invalidation.Id" --output text
else
  echo "Dry run: skipped the CloudFront invalidation."
fi
echo "Done: $SITE_URL"
