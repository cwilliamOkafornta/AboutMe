# Dr. Chukwuebuka William Okafornta: CV website

Personal CV site for a **cloud data engineer and computational biologist**, in **English and German**. It is a fast, static, dependency-free website, hosted on **Amazon S3 + CloudFront** and defined as infrastructure as code.

[![tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)

## Architecture

![Architecture diagram. Visitors find the site through Cloudflare DNS and reach Amazon CloudFront, which serves it over HTTPS from a private Amazon S3 bucket. GitHub Actions tests every change to main and publishes it through a temporary IAM role.](docs/architecture.svg)

**A visitor opens the site (1–3).**
1. Cloudflare DNS answers `chukwuebukaokafornta.com` with the CloudFront address. It is set to *DNS only*, so visitors connect straight to AWS.
2. CloudFront serves the site over HTTPS with a certificate from AWS Certificate Manager.
   - A CloudFront Function sends `www.` to the main domain and handles folder and clean page addresses.
   - Every response carries the security headers.
3. When a file is not in the edge cache yet, CloudFront fetches it from the private, encrypted S3 bucket in Frankfurt. The request is signed with Origin Access Control; nothing else can read the bucket.

**A change is published (A–F).**
- **A.** The change is pushed to `main` on GitHub.
- **B.** GitHub Actions builds the site and runs the full test suite.
- **C.** The workflow signs in to AWS with a short-lived GitHub OpenID Connect token. AWS STS returns 15-minute keys for an IAM role that can do nothing but publish.
- **D.** `scripts/deploy.sh` uploads the files to S3.
- **E.** It refreshes the CloudFront cache.
- **F.** `scripts/check_live.py` checks the live site.

**Access logs (not in the diagram).** CloudFront also writes one line per request to a second private bucket in Frankfurt, which deletes it after 30 days. The logs feed the private [traffic report](#traffic-report) and nothing else.

The buckets, the CloudFront distribution and function, their policies, the log delivery and the deploy role are defined in CloudFormation (`infra/`). Changes to them are applied by hand with `aws cloudformation deploy`.

## Highlights

- **Recruiter-first pages.** Home, Experience, Projects, Cell to cloud, Skills, Publications and a printable CV, each one click away in the menu.
  - The home page puts the headline, key results, an "At a glance" panel and the core stack above the fold.
  - Every skill group says where the skill was used.
- **Light and dark mode.** A soft dark palette in the site's own hues.
  - It follows the visitor's system setting until they choose with the moon or sun button in the header, then remembers that choice on their device.
  - The theme is applied before the page is drawn, so there is no white flash, and a choice made in one tab applies to the others.
  - Without JavaScript the site shows the light theme.
  - Every text meets WCAG AA contrast in both themes, and printing always uses the light palette.
- **English and German.** An `EN | DE` switch on every page leads to the same page in the other language (`/skills.html` ↔ `/de/skills.html`). Both are real pages, so search engines index them and they work without JavaScript.
- **Interactive illustrations.**
  - *Dividing cell* (home): drag the slider to shrink the cell and watch the mitotic spindle scale, the subject of the Nature Communications paper.
  - *From cell to cloud*: an animated, **proposed** AWS design (not a deployed system) for processing bioimage data in parallel.
    - **The flow:** microscope → OME-Zarr → Amazon S3 → AWS Lambda → Amazon SQS → auto-scaling Docker workers in a private VPC → feature table → Amazon DynamoDB → dashboards, ML training and prediction, automated alerts and 3D rendering.
    - **Controls:** visitors can switch between a daily run and a large screening burst, turn auto-scaling on or off, and watch the results table fill.
- **Verifiable content.** Every publication links to its DOI and every software project to its source code.
- **Prints as a clean CV.** The CV page shows everything on one page; *Print or save as PDF* produces a compact A4 document.
- **Secure by default.**
  - A strict Content Security Policy: no inline code and no third-party requests.
  - Self-hosted fonts, which avoid the GDPR issue with Google Fonts.
  - No cookies, analytics scripts or tracking. The only thing stored in the browser is the visitor's own theme choice (`localStorage`, key `theme`, value `light` or `dark`), and only after they press the theme button.
  - A privacy notice in both languages, linked from every footer.
  - The S3 bucket is private and only CloudFront can read it, over HTTPS.
- **Private traffic report.** A local tool turns CloudFront's access logs into a report of visitors, search engines, AI crawlers, scrapers and vulnerability probes: an offline HTML dashboard with spreadsheet and PDF export. The logs never leave AWS and your computer, and are deleted after 30 days.
- **Continuous delivery.** Every push to `main` that passes all tests is published to AWS automatically and then checked live. GitHub signs in to AWS with short-lived OpenID Connect tokens, so no AWS keys are stored anywhere.
- **Accessible.** The target is WCAG 2.2 AA:
  - Keyboard navigation, a skip link and visible focus.
  - Screen-reader labels in both languages.
  - `prefers-reduced-motion` support and a pause control for animations.
  - A complete no-JavaScript fallback.

## Repository layout

```
src/
  base.html                  shared layout: head, header, menu, language switch, footer
  strings.json               interface text in both languages (menu, page titles, buttons, animation labels)
  en/  de/                   page content; files starting with "_" are parts used on several pages
  404.html  sitemap.xml      templates for the error page and the sitemap
assets/
  css/site.css               all styles, including print
  css/noscript.css           fallback when JavaScript is off
  js/theme.js                applies the saved or system colour theme before the page is drawn
  js/site.js                 interactions and illustrations (vanilla JS, no libraries)
  img/                       portrait (metadata stripped), favicon, touch icon, and the
                             architecture diagrams for the Projects page (wide and phone layout,
                             light and dark, English and German)
  fonts/                     Literata + Public Sans (woff2) with their OFL licences
scripts/build.py             builds the site into dist/ (Jinja2)
scripts/deploy.sh            builds for the live address, uploads with the right content types and caching, invalidates
scripts/check_live.py        checks the published site: HTTPS, redirects, every security header exactly as in the
                             template, pages, assets, no private files
scripts/traffic_report.py    makes the private traffic report from the CloudFront access logs (HTML, Excel, PDF)
scripts/traffic/             reads, sorts and charts the logs for that report (standard library; Playwright only for the PDF)
infra/cloudfront-s3-site.yaml  CloudFormation: S3 + CloudFront + security headers + folder and clean page URLs,
                             and the private bucket for access logs
infra/cloudfront-access-logs.yaml  CloudFormation (us-east-1): sends CloudFront's access logs to that bucket
infra/github-deploy-role.yaml  CloudFormation: the IAM role GitHub Actions uses to publish (OpenID Connect, main branch only)
docs/architecture.svg        the architecture diagram above (official AWS Architecture Icons)
tests/                       pytest suite (static checks, traffic report, Playwright browser tests)
.github/workflows/tests.yml  builds and tests every push and pull request; publishes main to AWS
.github/dependabot.yml       proposes updates of the pinned GitHub Actions every week
requirements*.txt            the Python packages the project uses (top level)
requirements*.lock           every package and dependency, pinned with SHA-256 hashes (what CI installs)
LICENSE                      MIT licence for the code (see Licences below)
```

`dist/` is the build output and `reports/` holds traffic reports and downloaded logs. Neither is committed.
- The build only ever replaces `dist/`, a new or empty folder, or a folder that holds its marker file `.cv-site-build`, which every build writes and the deploy never publishes. It refuses any other folder, so a mistyped `--out` cannot delete your work.
- Only fonts, images, CSS, JavaScript and the font licences are copied from `assets/`. Anything else you keep there (notes, an original photo, `.DS_Store`) is never published.

## Build and preview locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/build.py
python -m http.server --directory dist 8000
# then open http://localhost:8000/ (English) or http://localhost:8000/de/ (German)
```

You can also open `dist/index.html` straight from disk: every link names its page file, so the menu, the language switch and the theme button work there too. The local server is closer to the live site, though. On the live site the CloudFront Function shows `/index.html` as the clean `/`.

## Updating content

- **Page text:**
  - English pages live in `src/en/`, German pages in `src/de/`, under the same file names.
  - Roles, education, skills, projects and publications are written once per language in the `_*.html` files. Each appears both on its own page and on the CV page.
- **Interface text** (menu, page titles and descriptions, buttons, messages, animation labels) is in `src/strings.json`.
- **Keep both languages in step.** When you add or remove an item in English, do the same in German. The tests compare the two versions element by element and fail if they drift.
- **Counters:**
  - When you add a publication or skill group, update the counter text, for example "Showing all 5 peer-reviewed papers" and "Alle 5 begutachteten Fachartikel".
  - When you add a hidden detail to a role, update "Show all details (8 more)".
  - The tests check that each counter matches the content.
- **First-author papers:** first-author and co-first-author papers carry `data-first="1"`.
- **Content Security Policy:** if it ever needs to change, change it in `infra/cloudfront-s3-site.yaml` **and** in the `<meta http-equiv="Content-Security-Policy">` tag of `src/base.html` and `src/404.html`. A test enforces that they match.
- **"Last updated":** update the date in `src/strings.json` when the content changes.
- **Dependencies:** change a version in `requirements.txt` or `requirements-dev.txt`, then refresh the lock files with [uv](https://docs.astral.sh/uv/):

  ```bash
  uv pip compile requirements.txt --universal --generate-hashes --no-header --python-version 3.12 -o requirements.lock
  uv pip compile requirements-dev.txt --universal --generate-hashes --no-header --python-version 3.12 -o requirements-dev.lock
  ```

- **Publishing:** push to `main`. GitHub Actions runs every test, publishes the site and checks it live (see *Automatic deploy* below). To publish by hand instead, run `python scripts/build.py && python -m pytest`, then `scripts/deploy.sh`.

## Tests

```bash
pip install -r requirements-dev.txt
python -m playwright install --with-deps chromium   # one-off browser download
python -m pytest
```

The suite builds the site into a temporary folder and serves it through a local server that sends the same security headers as CloudFront and handles folder URLs like the CloudFront Function.

**Static checks** (`tests/test_static.py`), on all 16 pages (8 per language) and the 404 page:
- HTML well-formedness, unique IDs, working links, anchors and ARIA references.
- Heading order, landmarks, alt text and form labels; the current page is marked in the menu.
- **Language twins:**
  - Every English page and its German twin have the same structure.
  - The language switch leads to the twin page, and links never switch language by accident.
  - No English interface text is left on German pages.
- **Security:**
  - No inline scripts, styles or event handlers; the page CSP matches the CloudFront policy.
  - Browser storage holds nothing but the visitor's validated theme choice; no cookies, `sessionStorage` or network calls from scripts.
  - Template hardening and `cfn-lint`.
  - No third-party resources and no dangerous JavaScript.
  - Interface text is escaped by the build.
- **Colour theme:** both palettes meet WCAG AA contrast for every text colour on every background, and the dark palette is soft (no pure black or white).
- **Content and privacy:**
  - Consistent email and LinkedIn URLs, well-formed DOIs, counters that match the content.
  - No EXIF data in the portrait.
  - No leftover placeholders, hidden Unicode characters or private details such as the postcode.
- **Tooling:**
  - The build refuses unsafe site addresses, publishes only known asset types and never deletes anything but an earlier build.
  - A dry run of `deploy.sh` with a stand-in for the `aws` command, including the rule that files are only removed from the stack's own bucket.
  - GitHub Actions are pinned to commit SHAs (Dependabot proposes updates weekly), and no workflow uses triggers that would run outside input with the main branch's AWS access.
  - Every Python package, including dependencies of dependencies, is pinned with its SHA-256 hash in `requirements.lock` and `requirements-dev.lock`, and CI installs only with `--require-hashes`.
  - The deploy job only runs on `main` after every test has passed, uses no stored keys, and its AWS role can do nothing but publish.
  - The live-site check accepts a correctly hosted copy and reports a misconfigured one.

**Traffic report** (`tests/test_traffic.py`):
- The log bucket is private, encrypted, unversioned and deletes logs after 30 days, and only this account's CloudFront log delivery may write to it. The log delivery logs no query strings, cookies or forwarded addresses.
- The 30 days are the same in the bucket, the script, the footer and the privacy notice, in both languages.
- Every kind of client gets the right source, including fake search engine crawlers and browsers that behave like programs.
- Hostile log values (markup, formulas, control and direction characters) are escaped in the page and stay plain text in the spreadsheet; no report ever holds a full IP address.
- The page runs no scripts, loads nothing and allows only its own stylesheet; it loads cleanly from disk in light and dark mode at desktop and phone width and passes an axe-core audit.
- The spreadsheet is a valid workbook with real numbers and dates, and the PDF prints on A4 without network access.
- The script refuses to sync logs into a folder it did not create, deletes only its own logs older than 30 days, downloads only the log folder of the stack's bucket, and can download without making a report.

**Browser tests** (`tests/test_e2e.py`, headless Chromium):
- **Clean loading:** every page loads with zero console errors, failed requests, CSP violations or third-party requests, on desktop and phone.
- **Layout:**
  - No horizontal scrolling at 11 widths from 320 to 1920 px on every page.
  - Diagram labels never overlap each other, icons or zone borders, in either language or layout, and stay readable on laptops.
  - On tablets and small laptops the diagram's controls stay in view beside it.
  - The sticky phone header stays on one line at every width from 320 to 900 px, and names are never broken mid-word.
  - The floating back-to-top button never covers the focused control.
- **Navigation:**
  - The menu reaches every page, and the language switch round trip works.
  - Folder URLs, the `/de` redirect and clean page URLs such as `/cv` work.
  - The CloudFront Function's own code is tested, including protection against open redirects.
  - Mobile menu: Escape, focus and outside click.
  - The sticky header never hides headings.
- **Interactive features:** role details, skill filters, publication search, copy email and the printable CV, in both languages.
- **Cell to cloud:**
  - The diagram structure.
  - The phone layout.
  - Pause and play.
  - Auto-scaling under a large-screen burst.
  - Results reaching DynamoDB and all four outputs.
  - Manual workers, also when switching from auto-scaling mid-burst.
  - Reduced motion.
  - The animation keeps running while its controls or results table are on screen.
  - Resizing never changes the counters.
- **Colour theme:**
  - It follows the system setting, and the button switches it in both languages.
  - The choice carries across pages and reloads and is set before the page is drawn.
  - A tampered stored value is ignored, and the button still works when storage is blocked.
  - Printing uses the light palette, and the illustrations follow the theme.
- **Architecture diagram:** the Projects page loads the right variant for the theme and screen, and the full-size diagram opens under the Content Security Policy without violations.
- **Accessibility:** an axe-core audit of every page in light and dark mode (including colour contrast), plus checks that every control is reachable with the keyboard.
- **Without JavaScript:** the pages are complete.

## Deploy to AWS (S3 + CloudFront)

Requirements: AWS CLI v2, Python 3 with `pip install -r requirements.txt`, and credentials that can manage S3, CloudFront and CloudFormation.

**1. Create or update the infrastructure:**

```bash
aws cloudformation deploy \
  --stack-name cv-site \
  --region eu-central-1 \
  --template-file infra/cloudfront-s3-site.yaml
```

This creates:
- a private, encrypted, versioned S3 bucket that only CloudFront can read (Origin Access Control);
- a CloudFront distribution with HTTP→HTTPS redirect, HTTP/2 and HTTP/3, compression and a custom 404 page;
- a CloudFront Function that serves `/de/` from `/de/index.html`, redirects `/de` to `/de/`, clean page addresses such as `/cv` to `/cv.html`, and (with a custom domain) `www.` to the main domain;
- a cache policy that keeps the `?v=` asset version in the cache key, so a new deploy is never answered with an old stylesheet or script;
- a response headers policy with CSP, HSTS, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP and CORP;
- a second private, encrypted bucket for the access logs of the [traffic report](#traffic-report), which deletes every log after 30 days. It has no versioning, so a deleted log is really gone.

**2. Publish the site** (every time it changes):

```bash
STACK_NAME=cv-site AWS_REGION=eu-central-1 scripts/deploy.sh --dry-run   # preview
STACK_NAME=cv-site AWS_REGION=eu-central-1 scripts/deploy.sh
```

The script:
1. builds the site for the stack's public address, which adds canonical links, `hreflang` language links and `sitemap.xml`;
2. uploads each file type with the right `Content-Type` and cache lifetime, and stops if the build contains any other kind of file:
   - HTML: 5 minutes.
   - CSS and JS: 1 year. Pages reference them as `site.css?v=<content hash>`, so a new deploy is picked up immediately.
   - Fonts: 1 year.
   - Images, `robots.txt` and the sitemap: 1 day.
3. removes files that are no longer part of the site. It does this only in the stack's own bucket: if you pass a different `BUCKET`, it uploads but deletes nothing, unless you also set `CONFIRM_PRUNE=<that bucket>`;
4. invalidates the CloudFront cache.

**3. Find the address:**

```bash
aws cloudformation describe-stacks --stack-name cv-site --region eu-central-1 \
  --query "Stacks[0].Outputs[?OutputKey=='SiteUrl'].OutputValue" --output text
```

**Custom domain (optional).** The steps below use a domain registered with Cloudflare and keep Cloudflare as the DNS provider only. Visitors still connect straight to CloudFront; Cloudflare only answers the DNS lookups. Replace `your-domain.com` with your domain.

1. **Certificate.** Request one in **us-east-1**, because CloudFront only accepts certificates from that region. It covers the domain and its `www` name:

   ```bash
   CERT_ARN="$(aws acm request-certificate --region us-east-1 --validation-method DNS \
     --domain-name your-domain.com --subject-alternative-names www.your-domain.com \
     --query CertificateArn --output text)"
   aws acm describe-certificate --region us-east-1 --certificate-arn "$CERT_ARN" \
     --query "Certificate.DomainValidationOptions[].ResourceRecord.[Name,Value]" --output table
   ```

   Add each line of that table to Cloudflare as a **CNAME** record (*DNS → Records → Add record*), with **Proxy status: DNS only** (grey cloud). Then wait until ACM confirms the domain, usually a few minutes:

   ```bash
   aws acm wait certificate-validated --region us-east-1 --certificate-arn "$CERT_ARN"
   ```

2. **Attach the domain to CloudFront.** `IncludeWww=true` also serves `www.your-domain.com` and redirects it permanently to `your-domain.com`:

   ```bash
   aws cloudformation deploy --stack-name cv-site --region eu-central-1 \
     --template-file infra/cloudfront-s3-site.yaml \
     --parameter-overrides DomainName=your-domain.com IncludeWww=true AcmCertificateArn="$CERT_ARN"
   ```

3. **Point the domain at CloudFront.** In Cloudflare, add two **CNAME** records, both with **Proxy status: DNS only**:

   | Name | Target |
   |---|---|
   | `@` (the domain itself; Cloudflare allows this through "CNAME flattening") | the stack's `DistributionDomainName` output, e.g. `d1234abcd.cloudfront.net` |
   | `www` | the same `DistributionDomainName` |

   Cloudflare turns the proxy on by default for new records. Switch it off. CloudFront is already the CDN, and a second proxy in front of it would put Cloudflare in the path of every visit. With DNS only, the privacy notice needs no extra processor.
   If you ever add CAA records in Cloudflare, include `amazon.com`, or ACM cannot renew the certificate.

4. **Publish again** so the canonical links, the sitemap and the live check use the new address: push to `main`, run the workflow by hand, or run `scripts/deploy.sh`. The stack's `SiteUrl` output is now `https://your-domain.com/`.

ACM renews the certificate automatically as long as the validation records stay in Cloudflare.

**Check the result.**
- `curl -sI <SiteUrl>` should show the security headers.
- `curl -sI <SiteUrl>de` should answer `301` with `location: /de/`, `curl -sI <SiteUrl>cv` with `location: /cv.html`, and `curl -sI <SiteUrl>index.html` with `location: /`.
- [Mozilla HTTP Observatory](https://developer.mozilla.org/en-US/observatory) or [securityheaders.com](https://securityheaders.com) should grade the site A or better.

**Cost.** A personal site of this size normally stays within the AWS Free Tier for CloudFront, CloudFront Functions and S3.

**Teardown.** First stop the logging with `aws cloudformation delete-stack --stack-name cv-site-access-logs --region us-east-1`. Then `aws cloudformation delete-stack --stack-name cv-site --region eu-central-1` removes the distribution, and `aws cloudformation delete-stack --stack-name cv-site-github-deploy --region eu-central-1` removes the deploy role. Both buckets, the site and the logs, are retained on purpose, so that deleting a stack can never delete content. Empty and delete them by hand if they are no longer needed.

## Automatic deploy (GitHub Actions)

After the tests pass on a push to `main`, the `deploy` job in `.github/workflows/tests.yml`:
1. signs in to AWS with a short-lived token from GitHub's OpenID Connect provider (no AWS keys are stored in GitHub);
2. runs `scripts/deploy.sh`;
3. runs `scripts/check_live.py` against the live address. The run fails if anything is wrong.

Pull requests and other branches are tested but never published. Two deploys never run at the same time.

**One-time setup:**

1. Create the deploy role:

   ```bash
   out() { aws cloudformation describe-stacks --stack-name cv-site --region eu-central-1 \
     --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
   aws cloudformation deploy --stack-name cv-site-github-deploy --region eu-central-1 \
     --template-file infra/github-deploy-role.yaml --capabilities CAPABILITY_IAM \
     --parameter-overrides BucketName="$(out BucketName)" DistributionId="$(out DistributionId)"
   ```

   The role trusts only the `main` branch of this repository. It can only list, upload and delete files in the site bucket, refresh the CloudFront cache and read the site stack's outputs. If the account already has GitHub's OpenID Connect provider, add `ExistingOidcProviderArn=<its ARN>`.

   GitHub identifies the workflow as `repo:OWNER@OWNER-ID/NAME@REPO-ID:ref:refs/heads/main`. This "immutable subject" is the default for repositories created since mid-2026. The numeric IDs are never reused, so a new account or repository that takes over the same names cannot sign in. The template's defaults are this repository's IDs. For a fork or a copy, set `GitHubRepository`, `GitHubOwnerId` and `GitHubRepositoryId`. The IDs are `owner.id` and `id` in `https://api.github.com/repos/OWNER/NAME`.
2. Copy the role's address:

   ```bash
   aws cloudformation describe-stacks --stack-name cv-site-github-deploy --region eu-central-1 \
     --query "Stacks[0].Outputs[?OutputKey=='RoleArn'].OutputValue" --output text
   ```

3. Save it in GitHub as a repository **variable** (not a secret) called `AWS_DEPLOY_ROLE_ARN`: *Settings → Secrets and variables → Actions → Variables*, or `gh variable set AWS_DEPLOY_ROLE_ARN --body "<role ARN>"`. Until the variable exists, the deploy job is skipped.
   - Optional variables: `AWS_STACK_NAME` (default `cv-site`) and `AWS_REGION` (default `eu-central-1`).
4. Push to `main`, or start the workflow by hand under *Actions → tests → Run workflow*.

**If sign-in fails** with `Not authorized to perform sts:AssumeRoleWithWebIdentity`, compare the identity GitHub sent with the one the role trusts. AWS records each attempt:

```bash
aws cloudtrail lookup-events --region eu-central-1 \
  --lookup-attributes AttributeKey=EventName,AttributeValue=AssumeRoleWithWebIdentity \
  --max-results 5 --query "Events[].CloudTrailEvent" --output text | grep -o '"userName":"[^"]*"'
```

**Infrastructure changes** (the files in `infra/`) are not deployed automatically. The deploy role cannot change them, on purpose; run the `aws cloudformation deploy` commands above yourself.

## Traffic report

A private report of who visits the site and which crawlers, scrapers and vulnerability scans come by. It is made on your own computer from CloudFront's access logs. The site itself gets no cookies, no scripts and no extra services, and nothing is published.

The report is one HTML page that works offline, in light and dark mode, with a spreadsheet (`.xlsx`) and an A4 PDF to download. It shows:
- page views, visitors and how much of the traffic is automated, per day and by source;
- when people read (weekday and hour), the most-read pages, the sites that link here, countries, languages, devices and browsers;
- named crawlers (search engines, AI crawlers, link previews, monitors), whether they read `robots.txt`, and when they were last seen;
- scrapers and scripts, each with the reason it was flagged;
- vulnerability probes (requests for `/.env`, `/wp-login.php` and similar), the networks they come from, and missing pages that people asked for;
- delivery: cache hit rate, response times, data served and errors.

**How sources are decided.** Requests for files the site never had, and methods other than GET and HEAD, are vulnerability scans. Known crawlers are recognised by their user agent; Google, Bing and Apple are also checked against their own networks, so a scraper that claims to be Googlebot is caught. HTTP libraries, headless browsers and empty user agents are scripts. A browser that behaves like a program (20 pages within a minute, pages without the page design, a cloud network, reading `robots.txt`) also counts as a scraper. Everything else that uses a normal browser is a person.

**One-time setup:**

1. Update the site stack. This adds the log bucket; parameters you set earlier, such as the domain, are kept:

   ```bash
   aws cloudformation deploy --stack-name cv-site --region eu-central-1 \
     --template-file infra/cloudfront-s3-site.yaml
   ```

2. Turn on log delivery. CloudFront requires this stack in **us-east-1**; the logs still go to the bucket in Frankfurt:

   ```bash
   out() { aws cloudformation describe-stacks --stack-name cv-site --region eu-central-1 \
     --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }
   aws cloudformation deploy --stack-name cv-site-access-logs --region us-east-1 \
     --template-file infra/cloudfront-access-logs.yaml \
     --parameter-overrides DistributionId="$(out DistributionId)" LogBucketName="$(out LogBucketName)"
   ```

   Logs arrive a few minutes after each visit. Only the fields the report needs are logged: time, address, country, network, method, host, page (without query string), status, content type, size, time taken, cache result, referrer and browser.

**Make a report:**

```bash
python3 scripts/traffic_report.py                  # the last 30 days
python3 scripts/traffic_report.py --days 7 --open  # the last week, opened in the browser
python3 scripts/traffic_report.py --no-download    # use the logs downloaded last time
python3 scripts/traffic_report.py --download-only  # only download the logs, for a report made later
python3 scripts/traffic_report.py --demo           # sample data, to see the report without AWS
```

The files go to `reports/`, named by date, for example `reports/traffic-report-2026-12-08.html` with the `.xlsx` and `.pdf` beside it. Like `deploy.sh`, the script reads `STACK_NAME` (default `cv-site`) and `AWS_REGION` (default `eu-central-1`).
- It needs Python 3.10 or later and the AWS CLI v2. The credentials only need to read the site stack's outputs and the log bucket. The GitHub deploy role cannot read the logs, on purpose.
- The PDF is printed with Playwright's Chromium (`pip install -r requirements-dev.txt`, then `python -m playwright install chromium`) or a Chrome, Chromium or Edge on the `PATH`. Without one, the script makes the page and the spreadsheet and says so; the page also prints to the same A4 layout from any browser.

**Privacy and security.**
- The logs hold full IP addresses. They stay in the private, encrypted bucket and in `reports/logs/` on your computer. The bucket deletes them after 30 days, each download deletes the local copies the bucket no longer has, and the script also deletes downloaded logs older than 30 days.
- Reports show addresses only shortened to their network (203.0.113.x). They still describe visitors, so keep them private. `reports/` is ignored by git.
- The report page runs no scripts and loads nothing. Its Content-Security-Policy allows only its own stylesheet, every log value is escaped, and the spreadsheet stores log values as text, never as formulas.
- The report is never made in GitHub Actions: the repository is public, and the logs must not pass through it.

**Cost.** Delivering the logs to S3 is free. A month of logs for a personal site takes a few megabytes, so storage and downloads cost at most a few cents a month.

**Turn it off.** `aws cloudformation delete-stack --stack-name cv-site-access-logs --region us-east-1` stops the logging. The bucket goes on deleting old logs; it is empty after 30 days.

## Legal note for Germany

A publicly reachable site with a professional purpose may need an *Impressum* (§ 5 DDG) and needs a privacy notice (*Datenschutzerklärung*). This site has the privacy notice (`src/en/privacy.html` and `src/de/privacy.html`, linked from every footer), but no Impressum yet.
- The site itself sets no cookies and loads nothing from third parties.
- When a visitor presses the theme button, their choice is kept in the browser's `localStorage`. This only serves a function the visitor asked for, so it is generally treated as strictly necessary (§ 25 (2) TDDDG). The privacy notice mentions it.
- With the [traffic report](#traffic-report) set up, CloudFront logs every request, including the IP address, for security and visitor statistics. The privacy notice explains this, the legal basis (Art. 6 (1) (f) GDPR), the transfer safeguards and the deletion after 30 days. If you change what is logged or for how long, update it.

Please check the requirements for your situation; this is not legal advice.

## Licences

- **Code:** the HTML structure, CSS, JavaScript, build, deploy and report scripts, tests and CloudFormation templates are released under the [MIT licence](LICENSE). You are welcome to reuse them for your own site.
- **Personal content:** the CV text, career history and other personal details in `src/en/` and `src/de/` are © Chukwuebuka William Okafornta, all rights reserved. They are not covered by the MIT licence.
- **Portrait:** `assets/img/portrait.jpg` is not covered by the MIT licence and may not be reused.
- **Architecture diagrams:** `docs/architecture.svg` and `assets/img/architecture-*.svg` use the official [AWS Architecture Icons](https://aws.amazon.com/architecture/icons/), © Amazon Web Services, as AWS permits for architecture diagrams. The icons are not covered by the MIT licence.
- **Fonts:** [Literata](https://github.com/googlefonts/literata) and [Public Sans](https://github.com/uswds/public-sans), SIL Open Font License 1.1. The licence texts are in `assets/fonts/`.
