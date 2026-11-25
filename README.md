# Dr. Chukwuebuka William Okafornta: CV website

Personal CV site for a **cloud data engineer and computational biologist**. It is a fast, static, dependency-free page, hosted on **Amazon S3 + CloudFront** and defined as infrastructure as code.

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

## Highlights

- **Recruiter-first layout.** Headline, key results, an "At a glance" panel (target roles, location, experience, education, languages) and the core stack all sit above the fold. A sticky navigation bar links to every section.
- **Interactive illustrations.**
  - *Dividing cell*: drag the slider to shrink the cell and watch the mitotic spindle scale, the subject of the Nature Communications paper.
  - *From cell to cloud*: an animated pipeline from microscope to Amazon S3, AWS Lambda, parallel Docker workers in a private VPC, and dashboards. Changing the number of workers shows the queue fill up or drain.
- **Verifiable content.** Every publication links to its DOI, and every project links to its source code.
- **Prints as a clean CV.** *Save CV as PDF* produces a compact A4 document with all details expanded.
- **Secure by default.**
  - A strict Content Security Policy: no inline code and no third-party requests.
  - Fonts are self-hosted, which avoids the GDPR issue with Google Fonts.
  - No cookies, analytics or tracking.
  - The S3 bucket is private and only CloudFront can read it, over HTTPS.
- **Accessible.** The target is WCAG 2.2 AA:
  - Keyboard navigation, a skip link and visible focus.
  - Screen-reader labels.
  - `prefers-reduced-motion` support and a pause control for the animation.
  - A complete no-JavaScript fallback.

## Repository layout

```
index.html                   the website (current version)
404.html                     error page served by CloudFront
robots.txt
assets/
  css/site.css               all styles, including print
  css/noscript.css           fallback when JavaScript is off
  js/site.js                 interactions and illustrations (vanilla JS, no libraries)
  img/                       portrait (metadata stripped), favicon, touch icon
  fonts/                     Literata + Public Sans (woff2) with their OFL licences
infra/cloudfront-s3-site.yaml  CloudFormation: S3 + CloudFront + security headers
scripts/deploy.sh            upload with correct content types and caching, then invalidate
tests/                       pytest suite (static checks + Playwright browser tests)
.github/workflows/tests.yml  runs the tests on every push and pull request
LICENSE                      MIT licence for the code (see Licences below)
```

## Run locally

No build step. Open `index.html` in a browser, or serve the folder so that it behaves like the hosted site:

```bash
python3 -m http.server 8000
# then open http://localhost:8000/
```

## Tests

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m playwright install --with-deps chromium   # one-off browser download
python -m pytest
```

The suite has about 80 checks in two groups.

**Static checks** (`tests/test_static.py`):
- HTML well-formedness, unique IDs, and working anchors and ARIA references.
- Heading order, alt text, and form labels.
- No inline scripts, styles or event handlers.
- The page's CSP matches the CloudFront policy.
- Hardening of the CloudFormation template, linted with `cfn-lint`.
- No third-party resources and no dangerous JavaScript sinks.
- DOI format, consistent email and LinkedIn URLs.
- No EXIF or other metadata in the portrait.
- No leftover placeholders, AI or prompt text, or hidden Unicode characters.

**Browser tests** (`tests/test_e2e.py`, headless Chromium):
- The page loads with zero console errors, failed requests or CSP violations, under the production CSP.
- No horizontal scrolling from 320 to 1920 px.
- Navigation, scrollspy, skip link and back-to-top work.
- Mobile menu: Escape and outside-click close it, focus returns to the button, the header stays sticky, and headings are not hidden behind it.
- Role details, skill filters, publication search and copy-email work.
- Print layout.
- Both illustrations, including pausing and reduced motion.
- An axe-core accessibility audit at desktop and phone sizes.
- Every control is reachable with the keyboard.
- The page is complete without JavaScript.
- The 404 page.

## Deploy to AWS (S3 + CloudFront)

Requirements: AWS CLI v2 and credentials that can manage S3, CloudFront and CloudFormation.

**1. Create the infrastructure** (once):

```bash
aws cloudformation deploy \
  --stack-name cv-site \
  --region eu-central-1 \
  --template-file infra/cloudfront-s3-site.yaml
```

This creates:
- a private, encrypted, versioned S3 bucket that only CloudFront can read (Origin Access Control);
- a CloudFront distribution with HTTP→HTTPS redirect, HTTP/2 and HTTP/3, compression and a custom 404 page;
- a response headers policy with CSP, HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP and CORP.

**2. Publish the site** (every time it changes):

```bash
STACK_NAME=cv-site AWS_REGION=eu-central-1 scripts/deploy.sh --dry-run   # preview
STACK_NAME=cv-site AWS_REGION=eu-central-1 scripts/deploy.sh
```

The script uploads only the public files, with the right `Content-Type` and cache lifetime for each type:
- HTML: 5 minutes.
- CSS and JS: 1 year. The uploaded pages reference them as `site.css?v=<content hash>`, so a new deploy is picked up immediately.
- Fonts: 1 year.
- Images: 1 day.

It also removes files that no longer exist locally, then invalidates the CloudFront cache.

**3. Find the address**:

```bash
aws cloudformation describe-stacks --stack-name cv-site --region eu-central-1 \
  --query "Stacks[0].Outputs[?OutputKey=='SiteUrl'].OutputValue" --output text
```

**Custom domain (optional).**
1. Request an ACM certificate for the domain in **us-east-1**. CloudFront only accepts certificates from that region.
2. Redeploy the stack with the domain and certificate:

   ```bash
   aws cloudformation deploy --stack-name cv-site --region eu-central-1 \
     --template-file infra/cloudfront-s3-site.yaml \
     --parameter-overrides DomainName=cv.your-domain.de AcmCertificateArn=arn:aws:acm:us-east-1:...
   ```

3. Point the domain's DNS at the `DistributionDomainName` output: a Route 53 alias record, or a CNAME with any other DNS provider.

**Check the result.**
- `curl -sI <SiteUrl>` should show the security headers.
- [Mozilla HTTP Observatory](https://developer.mozilla.org/en-US/observatory) or [securityheaders.com](https://securityheaders.com) should grade it A or better.

**Cost.** A personal site of this size normally stays within the AWS Free Tier for CloudFront and S3.

**Teardown.** `aws cloudformation delete-stack --stack-name cv-site` removes the distribution. The bucket is retained on purpose, so that a stack deletion can never delete the content. Empty and delete it manually if it is no longer needed.

## Updating content

- All text lives in `index.html`. Each section is marked with a short comment, for example `<!-- Experience -->`.
- When you add a publication or skill group, also update the counters, for example "Showing all 5 peer-reviewed papers". `test_static_counters_match_content` fails if they drift.
- First-author and co-first-author papers carry `data-first="1"`.
- If the CSP ever needs to change, change it in `infra/cloudfront-s3-site.yaml` **and** in the `<meta http-equiv="Content-Security-Policy">` tag of both HTML pages. A test enforces that they match.
- Update "Last updated" in the footer when the content changes.
- Run `python -m pytest`, then `scripts/deploy.sh`.

## Legal note for Germany

A publicly reachable site with a professional purpose may need an *Impressum* (§ 5 DDG) and a short privacy notice. The site itself sets no cookies and loads nothing from third parties. CloudFront access logging is off by default. If you turn it on, mention it in the privacy notice. Please check the requirements for your situation; this is not legal advice.

## Licences

- **Code:** the HTML structure, CSS, JavaScript, tests, CloudFormation template and deploy script are released under the [MIT licence](LICENSE). You are welcome to reuse them for your own site.
- **Personal content:** the CV text, career history and other personal details in `index.html` are © Chukwuebuka William Okafornta, all rights reserved. They are not covered by the MIT licence.
- **Portrait:** `assets/img/portrait.jpg` is not covered by the MIT licence and may not be reused.
- **Fonts:** [Literata](https://github.com/googlefonts/literata) and [Public Sans](https://github.com/uswds/public-sans), SIL Open Font License 1.1. The licence texts are in `assets/fonts/`.
