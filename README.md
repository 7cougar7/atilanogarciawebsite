# Personal Website

Welcome to my personal website repository! 🚀 This is where I showcase my projects, share my thoughts, and provide a glimpse into my journey as a developer. Whether you're here to explore my code, learn more about my skills, or simply get to know me better, I'm thrilled to have you!

## About Me

I'm Atilano Garcia (Though I go by Tilo), a passionate developer with a love for website design and making solutions that serve those who use it. This space serves as a digital playground where I experiment with ideas, contribute to open source, and document my learnings.

Feel free to browse around, check out my projects, and don't hesitate to reach out if you have any questions or collaboration ideas. Thanks for stopping by!

## Features

- **Project Showcase:** Explore my latest and greatest projects.
- **Resume and LinkedIn:** Learn about my skills, experience, and achievements.
- **Unified Authentication:** Secure passkey and magic link authentication system.
- **Personal AI:** Protected area accessible only with passkey authentication.
- **Enterprise Security:** Comprehensive security controls and protections.

## Authentication System

This website features a modern, unified authentication system that supports both passkey (WebAuthn) and magic link authentication with enterprise-grade security:

### Authentication Flow

1. **Unified Login Page** (`/login/`): Single entry point for all authentication
   - Enter your username to begin authentication
   - Users with passkeys will be prompted for passkey authentication
   - Users without passkeys will receive a magic link via email
   - Account lockout protection against brute force attacks

2. **Passkey Authentication**:
   - Secure, passwordless authentication using WebAuthn/FIDO2
   - Uses device biometrics (Face ID, Touch ID, Windows Hello) or security keys
   - Register passkeys at `/passkeys-register/` (requires initial login)
   - CSRF protection and secure session management

3. **Magic Link Authentication**:
   - Email-based authentication for users without passkeys
   - Secure token-based links with 15-minute expiration
   - HTTPS enforcement and rate limiting (5 per user, 10 per IP per hour)
   - Automatically redirects to passkey registration after login

### Security Features

- **🛡️ CSRF Protection**: All authentication endpoints protected against cross-site request forgery
- **🔒 Session Security**: Secure cookies, sliding expiration, automatic cleanup
- **🚫 Account Lockout**: Protection against brute force attacks (5 attempts = 15-min lockout)
- **📧 Magic Link Security**: HTTPS enforcement, rate limiting, secure token generation
- **🔍 Input Validation**: Comprehensive validation and XSS prevention
- **🌐 Security Headers**: CSP, X-Frame-Options, CORS configuration
- **📊 Security Monitoring**: Comprehensive logging of security events

### Protected Areas

- **Personal AI** (`/personal-ai/`): Requires passkey authentication
  - Automatically redirects unauthenticated users to login
  - Preserves intended destination after authentication

### Key URLs

- `/login/` - Unified login page (replaces old separate login/register pages)
- `/passkeys-register/` - Passkey registration (requires login)
- `/personal-ai/` - Protected personal AI area (requires passkey)
- `/logout/` - Logout (clears all session data)

## Security

This application implements enterprise-grade security controls to protect against common web vulnerabilities and attacks. For detailed security information, see:

- **[Security Documentation](security_documentation/SECURITY.md)** - Comprehensive security features and configuration
- **[Security Audit Report](security_documentation/SECURITY_AUDIT_REPORT.md)** - Complete vulnerability assessment and mitigations

### Security Highlights

- **🔐 Authentication Security**: WebAuthn/FIDO2 passkey authentication with CSRF protection
- **🛡️ Infrastructure Security**: Security headers, CORS configuration, account lockout
- **🔍 Input Security**: Comprehensive validation, XSS prevention, open redirect protection
- **📊 Monitoring**: Security event logging and failed attempt tracking
- **✅ Test Coverage**: 92 security tests ensuring all protections work correctly

### Security Standards Compliance

- **OWASP Top 10**: Protection against common web vulnerabilities
- **WebAuthn Specification**: Full FIDO2/WebAuthn compliance
- **Django Security**: Follows Django security best practices
- **NIST Framework**: Aligned with cybersecurity framework guidelines

### Video factory newsroom

`/projects/video-factory/` is a live 3D newsroom for the Almost Plausible video factory, which runs on Tilo's Mac. The Mac pushes signed snapshots to `/projects/video-factory/ingest`; the page polls `/projects/video-factory/state`. Everyone sees the newsroom. Owners (superusers, or usernames in `NEWSROOM_OWNERS`) signed in with a passkey also see the spend and get the controls: publish the queue, publish one waiting video (only one the Mac last reported as waiting), pause, resume. Everyone sees the TikTok numbers for each aired video. The Mac picks commands up on its next push and ignores any older than 2 minutes.

- `NEWSROOM_KEY`: the shared signing key, the same as `data/newsroom.key` on the Mac. Unset means nothing is accepted.
- `NEWSROOM_OWNERS`: optional, comma-separated usernames that count as owners besides superusers.
- State lives in two small JSON files under `NEWSROOM_DIR` (default: the temp folder), not the database, so there is no migration. A restart loses nothing that matters: the Mac sends everything again within seconds.
- `/projects/video-factory/report` is plain JSON for a reader that can only open an address: whether the factory runs, every film's latest numbers per platform, daily totals, what goes out next, and the Analyst's score and learnings. Everything in it is public (`mainwebsite/newsroom_report.py`).
- The files in `mainwebsite/static/newsroom/` are built in the video-factory repo (`newsroom/build.ts`). Don't edit them here.

## Configuration

This application is configured using environment variables. For local development, you can create a `.env` file in the project root.

### Environment Variables

The following table lists all the environment variables used by the application:

| Variable                      | Description                                                                 | Default Value                  | Required          |
| ----------------------------- | --------------------------------------------------------------------------- | ------------------------------ | ----------------- |
| `SECRET_KEY`                  | A long, random string used for cryptographic signing.                       | `None`                         | **Yes**           |
| `DEBUG`                       | Toggles debug mode. Set to `True` for development, `False` for production.  | `False`                        | **Yes**           |
| `EMAIL_HOST_USER`             | The username for the email account used to send magic links.                | `None`                         | In Production     |
| `EMAIL_HOST_PASSWORD`         | The password for the email account.                                         | `None`                         | In Production     |

#### Production Database (Aurora DSQL)

These variables are required only when `DEBUG` is set to `False`.

| Variable                      | Description                                                                 | Default Value                  | Required          |
| ----------------------------- | --------------------------------------------------------------------------- | ------------------------------ | ----------------- |
| `AWS_ACCESS_KEY_ID`           | Your AWS access key for an IAM user with `rds-db:connect` permissions.      | `None`                         | **Yes (Prod)**    |
| `AWS_SECRET_ACCESS_KEY`       | Your AWS secret access key for the IAM user.                                | `None`                         | **Yes (Prod)**    |
| `AURORA_DSQL_HOST`            | The hostname of the Aurora DSQL cluster.                                    | `None`                         | **Yes (Prod)**    |
| `AURORA_DSQL_DATABASE`        | The name of the database to connect to.                                     | `postgres`                     | No                |
| `AURORA_DSQL_USER`            | The database username.                                                      | `postgres`                     | No                |
| `AWS_REGION`                  | The AWS region where the database is located.                               | `us-east-2`                    | No                |
| `AURORA_DSQL_TOKEN_EXPIRES`   | The expiration time in seconds for the temporary database token.            | `60`                           | No                |

#### Optional Email Configuration

| Variable                      | Description                                                                 | Default Value                  | Required          |
| ----------------------------- | --------------------------------------------------------------------------- | ------------------------------ | ----------------- |
| `EMAIL_HOST`                  | The SMTP server host.                                                       | `smtp.gmail.com`               | No                |
| `EMAIL_PORT`                  | The port for the SMTP server.                                               | `587`                          | No                |
| `EMAIL_USE_TLS`               | Whether to use a TLS secure connection.                                     | `True`                         | No                |
| `DEFAULT_FROM_EMAIL`          | The default email address for automated emails.                             | `no-reply@atilanogarcia.com`   | No                |

## Getting Started

To view my website locally or contribute, follow the steps below:

1. **Clone the Repository:**
   ```bash
   git clone https://github.com/7cougar7/atilanogarciawebsite.git
   ```

2. **Navigate to the Project Directory:**
   ```bash
   cd atilanogarciawebsite
   ```
3. **Create Environment File**
   ```bash
   touch .env; echo 'SECRET_KEY="<secret_key>"\nDEBUG="True"' > .env
   ```
4. **Run the Web Application Locally:**
     ```bash
     source ./run_local_server.sh
     ```
     This will create a virtual environment for the website, install all necessary dependencies and pre-commit hooks, and start the server locally at https://localhost:8000/

5. **Explore and Contribute:**
   Feel free to explore the code, make changes, and submit pull requests. I welcome contributions and feedback!

## Frontend (React islands)

Interactive UI is built as React "islands" bundled with [Vite](https://vitejs.dev/) and
mounted into server-rendered Django templates. The source lives in `frontend/src/`; the
`{% vite_asset %}` template tag (`mainwebsite/templatetags/vite.py`) injects the built
bundle.

```bash
npm install        # install frontend deps (requires Node)
npm run build      # build to mainwebsite/static/dist/ (for local prod-style testing)
npm run dev        # optional: Vite dev server with hot reload
```

- **The build output (`mainwebsite/static/dist/`) is NOT committed** — it is gitignored
  and produced fresh at deploy time. `deployment_scripts/build_server.sh` fetches a
  pinned Node into the build environment (Render's Python runtime has no Node), runs
  `npm ci && npm run build`, and `collectstatic` publishes the result.
- For local development you usually don't need a build: if `dist/` is absent the
  `{% vite_asset %}` tag no-ops and the server-rendered fallback shows. Run `npm run build`
  when you want to exercise the actual React islands locally, then `collectstatic`.
- For hot reloading, run `npm run dev` and start Django with `VITE_DEV_MODE=true`; the tag
  loads from the Vite dev server instead of the build.
- Islands progressively enhance server-rendered markup: each mount point contains a
  fallback rendered from Django context, so content stays present for SEO and no-JS.

### Theming

Light/dark mode is driven by a `data-theme` attribute on `<html>` plus CSS custom
properties in `mainwebsite/static/mainwebsite/css/color_layout.css`. A small inline
script in `new_base.html` applies the saved theme before paint; the React `ThemeToggle`
island flips it and persists the `dark_mode` choice. (There is no per-element class
swapping — the historical `.dark-color` / `.*-fill` classes read theme tokens.)

### Visual verification (screenshots)

`tools/screenshots/` is an isolated Playwright project (kept out of the build
`package.json` so its browser download never touches deploys) for capturing pages in
both themes:

```bash
cd tools/screenshots && npm install && npx playwright install chromium
# in another shell: python manage.py runserver
node screenshot.mjs            # default pages, light + dark -> tools/screenshots/out/
node screenshot.mjs / /resume/ # specific paths
```

### Browser tests

Every pull request runs `.github/workflows/checks.yml`: code style, the Django tests, a
check for new vulnerable packages, and Playwright tests in Chromium and in WebKit (Safari's
engine), each at desktop and phone size. The Playwright tests are in
`tools/screenshots/tests/`:

- `pages.spec.mjs` opens every public page. Add new pages to its list.
- `looks.spec.mjs` compares the pages that hold still with `tests/__screenshots__/`.

If you changed a page on purpose, the comparison fails until you accept the new look.
Download the pictures the failed run made, look at them, and commit them:

```bash
gh run download <run id> -p "new-screenshots-*" -D /tmp/new
cp -r /tmp/new/*/* tools/screenshots/tests/__screenshots__/
```

Pictures made on a Mac or on Windows never match: fonts are drawn differently there.

## Contact

- **Email:** tilogarcia1@gmail.com
- **LinkedIn:** [Atilano (Tilo) Garcia](https://www.atilanogarcia.com/linkedin)

Your curiosity is valued. Excited about our future connection for more shared learning experiences! ✨
