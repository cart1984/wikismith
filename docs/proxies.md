# mcpedia behind another proxy

The [README](../README.md#https)'s `compose.https.yaml` gives mcpedia a Caddy of its own, on mcpedia's port. This page is for when there's a proxy already, or should be one for several services. One Caddy in front of mcpedia and other services was tried all in one compose file, with Caddy's own certificate authority; the separate folder below is the same idea, untried as written. Your own proxy hasn't been tried with mcpedia.

## One Caddy shared with other services

If the server also runs other web services, one Caddy in front of all of them is tidier: one place for certificates and the DNS token, and addresses without a port (`https://wiki.example.com`). The same goes if you already run Caddy. That Caddy lives in its own folder, outside wikismith's, and reaches mcpedia over a Docker network both join:

```bash
docker network create proxy
```

In wikismith's folder, leave `compose.https.yaml` out and add a `compose.override.yaml`:

```yaml
services:
  mcpedia:
    ports: !reset []                      # only Caddy reaches it
    networks: [default, proxy]
    environment:
      WIKISMITH_PUBLIC_URL: https://wiki.example.com
      WIKISMITH_TRUSTED_PROXIES: "*"      # believe Caddy's X-Forwarded-* headers
networks:
  proxy:
    external: true
```

And in Caddy's own folder, a `compose.yaml` that joins the same network and publishes ports 443 (and 80, for redirects), and a `Caddyfile` with a site for mcpedia next to those of your other services:

```
wiki.example.com {
	tls {
		dns cloudflare {env.CLOUDFLARE_API_TOKEN}
	}
	reverse_proxy mcpedia:8765
}
```

For the DNS provider's add-on, wikismith's [`caddy/Dockerfile`](../caddy/Dockerfile) builds the official image with it, without wikismith's own settings check (`docker build --target base-with-dns --build-arg CADDY_DNS=cloudflare -t caddy-cloudflare caddy`), or see [Caddy's instructions](https://caddyserver.com/docs/build). For Caddy's own certificate authority instead, write `tls internal` and [trust its root certificate](../README.md#https) on each client.

## Your own proxy

Any other proxy should work too (nginx, Traefik, `tailscale serve`), if it passes on the `Host` the client sent and says HTTPS with `X-Forwarded-Proto` (nginx needs `proxy_set_header` lines for both), passes everything at the root of one address, and doesn't buffer responses (`/mcp` streams some). Set `WIKISMITH_PUBLIC_URL` to the address clients connect to and, if the proxy isn't on the same machine, `WIKISMITH_TRUSTED_PROXIES` to its address; keep mcpedia's own port reachable only by the proxy.

If the proxy sends its own name for the server instead of the client's, mcpedia answers `421` with a hint ([names](interfaces.md#names)).
