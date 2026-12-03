# Deployment

The app runs at https://loot.kvarak.net on glader (a Raspberry Pi), set up like the other kvarak.net apps. See the [README](../README.md) for an overview.

## How updates reach the server

1. Every push and pull request runs the tests (`make test`) in GitHub Actions ([ci.yml](../.github/workflows/ci.yml)).
2. On a push to `main`, the `app` image is published as `ghcr.io/kvarak/encounter-loot:latest` for `linux/amd64` and `linux/arm64`.
3. On glader, cron runs `update.sh` every 15 minutes. It pulls the image and recreates the container only when the image changed.

So a code change is live within about 15 minutes of reaching `main`. The image holds only the committed data (Open5e, FCG and the word tables); the imported data comes from the sheets at run time (below), so sheet edits need no new image.

## Files

| File | On glader | Purpose |
|---|---|---|
| [deploy/docker-compose.yml](../deploy/docker-compose.yml) | `~/repos/encounter-loot/docker-compose.yml` | the container: port `127.0.0.1:8100`, read-only except the `cache` volume, no capabilities, healthcheck on `/health`, run-time import on |
| [deploy/update.sh](../deploy/update.sh) | `~/repos/encounter-loot/update.sh` | pull and recreate if changed |
| [deploy/nginx.conf](../deploy/nginx.conf) | `/etc/nginx/sites-available/loot.kvarak.net` | reverse proxy; certbot adds TLS |

`GOATCOUNTER_URL` in the compose file turns on pageview counting at stats.kvarak.net, like the other apps. Without it nothing is counted.

## First-time setup on glader

```sh
mkdir -p ~/repos/encounter-loot && cd ~/repos/encounter-loot
# copy docker-compose.yml and update.sh from deploy/ here, then:
docker compose up -d
( crontab -l; echo '#encounter-loot update'; echo '*/15 * * * * PATH=/usr/local/bin:/usr/bin:/bin /home/kvarak/repos/encounter-loot/update.sh >> /home/kvarak/repos/encounter-loot/update.log 2>&1' ) | crontab -
sudo cp nginx.conf /etc/nginx/sites-available/loot.kvarak.net
sudo ln -s /etc/nginx/sites-available/loot.kvarak.net /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d loot.kvarak.net
```

`*.kvarak.net` already points to glader, so no DNS change is needed.

## Run-time import

The app fetches its imported data itself. The compose file sets `IMPORT_AT_RUNTIME: "1"` and `IMPORT_CACHE_DIR: /cache`, with a named volume `cache` mounted there; `IMPORT_EVERY_HOURS` (default 24) sets how often.

- At start, the app loads the committed data from the image plus the last good import from the cache. Without a cache (the very first start) it has only the custom data until the first import finishes, and the records that need imported items show as errors meanwhile.
- A background job imports the equipment sheet, the rules pages (downloaded from GitHub) and the loot generator sheets into a scratch copy in `/tmp` (a tmpfs), then loads it. It runs soon after start, or when the cached import gets `IMPORT_EVERY_HOURS` old, and then every `IMPORT_EVERY_HOURS`.
- The new data is used, and saved to the cache, only if it loads without errors. Otherwise the current data stays and the reason is shown.
- Only imported files are cached, so a new image with new data in `data/` still uses it. The cache records the importer version (`IMPORT_VERSION` in `app/runtime_import.py`); a cache from an older importer is ignored and a fresh import runs soon after start.
- Every page shows where its data came from at the top right ("Loot sheets: 8 sources, 673 items, loaded 2 Dec 14:23 UTC · reload"); hover for the source names. `GET /api/data-status` returns the same as JSON, with `source` set to `repository`, `cache` or `live import`.
- The **reload** link starts an import right away. It shows "reloading…" until done; reload the page to use the new data. Clicks while an import runs, or within 5 minutes of the last attempt, are ignored, since anyone can click it.

A full import takes under a minute on a laptop; expect a few minutes on the Pi. To start over, remove the volume (`docker compose down -v`).

## Notes

- Quick items are never stored.
- There is no login. Everything on the site is public, as are the API routes.
