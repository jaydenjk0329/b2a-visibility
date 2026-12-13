# Run a private workspace

Shortlist is a single-user application. Everyone with access to its server can read stored reports and invoke any configured provider. Keep the service on a trusted machine with a private filesystem. Public hosting requires access control, per-user data isolation, rate and spend controls, and a review of browser and network isolation.

## Start and stop

From the project root, use Docker Compose with support for optional env files. The app, FastAPI and Chromium run in a single image. The port mapping binds only to IPv4 loopback. Reserve enough memory for concurrent browsers when running shopper simulations.

```sh
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:4620/api/health
docker compose logs --tail 50 app
```

Open [the app](http://127.0.0.1:4620/). To stop, run `docker compose down`. The bind-mounted `runs/` directory survives container removal. Avoid running a second copy of the application against the same directory. One worker manages active shopper sessions in memory.

If the server is on a machine you control, run the same Compose setup on that machine. Leave the public firewall closed for this application. Open a local tunnel from your laptop, substituting your own SSH destination.

```sh
ssh -N -L 127.0.0.1:4620:127.0.0.1:4620 user@your-private-host
```

Use the same loopback URL on your laptop. End the tunnel with Ctrl+C. The [upstream hackathon deployment](https://github.com/slxng1758/hackptonf26/tree/33116a2c909d064d1f806c0c1d7ff7bec80e8ca7/deploy) was specific to a public demo and has been retired in this fork.

## Optional providers

Only create `.env` when you need it. Copy [.env.example](../.env.example) once, keep its permissions private and configure only the providers you intend to use. A supplied key signals availability to the UI. The first request may still fail if the key lacks model access or the account has no quota.

```sh
test -e .env || cp .env.example .env
chmod 600 .env
```

After editing the file, run `docker compose up -d --force-recreate` or restart the native API. Set provider spending limits before enabling paid features. A web search can make several queries, and a shopper test can run multiple model families, browsers and analysis steps. A saved question set and imported replies have no provider cost. The selected APIs receive the question text. OpenAI, Perplexity and Claude use web search. Gemini measures mentions and reviewed recommendations with search off. Keep the dialog open during a manual batch. Stopping prevents future requests. The active request can still finish and incur charges. An optional OpenAI review sends excerpts and buyer context, including draft text when selected. The separate evaluation suite and opt-in tracing have their own data handling and costs.

### Daily monitoring

A saved key alone never starts a schedule. Approve each finite schedule in **Monitor**. The API worker uses the same SQLite file and needs a running server and system time-zone data. Use one API worker. The [monitoring guide](monitoring.md#approve-and-stop-a-schedule) covers the clock, partial failures and usage limits. To stop collection across projects, set `SHORTLIST_MONITOR_DISABLED=1` and restart. Never restore a backup with old active schedules into a second live server with provider credentials. Start with collection disabled and check the saved approvals first.

## Data and backup

- `runs/visibility.sqlite3` stores audit inputs, extracted excerpts, checks, task progress, linked-page research, AI reviews, saved question sets, answers, user reviews, saved product rows, fixed-source tests and their rankings, independent search demand and any stored performance periods. The database also contains approved schedules, run history, alert acknowledgments and a workspace-wide count of reserved attempts per UTC day. Deleting a project does not reset the daily counter. Raw fetched HTML is not retained in the audit database. Files are unencrypted by this app.
- The workspace API processes the contents of a site outcomes file during preview and validation. It stores only the matching totals and metadata on save. Use aggregate reports without visitor details. Full audit JSON includes owner data. GEO print and text exports require an explicit selection to include site outcome periods. Tests that you copy into an outside chat will be processed by that service.
- For AI referral orders, the local API reads only the seven template columns. It saves daily totals by session source, period metadata and per-audit order fingerprints for duplicate checks. No raw order IDs or input files are retained in the database. Report JSON and print omit these revenue records. Export a selected period from **Monitor → Revenue**.
- Standalone robots.txt tests and multi-item catalog previews are processed on this server and left out of the audit database. Download any work you want to keep. A single product row saved in the feed editor is attached to its audit.
- Removing an audit from History removes that report and its attached data. Other versions, shopper runs, downloaded exports, provider logs and backups are independent. Treat JSON, PDFs, source URLs and screenshots as sensitive.
- Shopper runs, generated stores, local memory and screenshots use other files under `runs/`. The optional MongoDB integration can also persist simulation data remotely. Keep separate backups if enabled.
- To take a consistent local backup, finish active tests, stop the app and copy the entire `runs/` directory to private storage. Restore with the application stopped. Keep `.env` separately. Both are excluded from Git and the image build context.

## If a check is unavailable

For protected, login-only or very large pages, use a public landing page or paste a draft. A missing browser comparison can mean Chromium or its dependencies are unavailable, the site timed out or blocked the reader, or the page needs scripts outside the allowed set. The native setup uses `.venv/bin/playwright install chromium`. The Docker image bundles the matching browser.

The reader accepts public HTTP(S) destinations on standard ports and limits redirects, response sizes and scripts. Only audit pages you have permission to inspect. Keep credentials out of input URLs. Remote search results, website claims and shopper observations always need human review.
