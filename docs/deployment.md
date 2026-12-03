# Deployment

The app runs at https://loot.kvarak.net on glader (a Raspberry Pi), set up like the other kvarak.net apps.

## How updates reach the server

1. Every push and pull request runs the tests (`make test`) in GitHub Actions ([ci.yml](../.github/workflows/ci.yml)).
2. On a push to `main`, the `app` image is published as `ghcr.io/kvarak/encounter-loot:latest` for `linux/amd64` and `linux/arm64`.
3. On glader, cron runs `update.sh` every 15 minutes. It pulls the image and recreates the container only when the image changed.

A code change is live within about 15 minutes of reaching `main`. The top right of every page shows the deployed version (`git describe`, passed to the image as `APP_VERSION` by CI and the Makefile). Sheet edits need no new image: the data is imported at run time (below).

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

The compose file sets `IMPORT_AT_RUNTIME: "1"` and `IMPORT_CACHE_DIR: /cache` (a named volume); `IMPORT_EVERY_HOURS` (default 24) sets how often.

- At start the app loads the committed data plus the last good import from the cache. Without a cache it has only Open5e and FCG until the first import finishes (about 6 minutes on the Pi, under a minute on a laptop).
- The import runs soon after start (or when the cache is `IMPORT_EVERY_HOURS` old), then every `IMPORT_EVERY_HOURS`, into a scratch copy in `/tmp`. Its data is used and cached only if it loads without errors.
- Only imported files are cached, so a new image's `data/` is always used. The cache records `IMPORT_VERSION` (`app/runtime_import.py`); raise it when the importers' output changes, and older caches are ignored.
- To start over: `docker compose down -v`.
