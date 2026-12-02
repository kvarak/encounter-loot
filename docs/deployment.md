# Deployment

The app runs at https://loot.kvarak.net on glader (a Raspberry Pi), set up like the other kvarak.net apps. See the [README](../README.md) for an overview.

## How updates reach the server

1. Every push and pull request runs the tests (`make test`) in GitHub Actions ([ci.yml](../.github/workflows/ci.yml)).
2. On a push to `main`, the `app` image is published as `ghcr.io/kvarak/encounter-loot:latest` for `linux/amd64` and `linux/arm64`.
3. On glader, cron runs `update.sh` every 15 minutes. It pulls the image and recreates the container only when the image changed.

So a change is live within about 15 minutes of reaching `main`. The data is part of the image: re-run `make import-loot` or `make import-equipment`, commit and push to publish new data.

## Files

| File | On glader | Purpose |
|---|---|---|
| [deploy/docker-compose.yml](../deploy/docker-compose.yml) | `~/repos/encounter-loot/docker-compose.yml` | the container: port `127.0.0.1:8100`, read-only, no capabilities, healthcheck on `/health` |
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

## Notes

- Drafts live in memory (the 20 most recent). A new image or a restart loses them; quick items are never stored.
- There is no login. Everything on the site is public, as are the API routes.
