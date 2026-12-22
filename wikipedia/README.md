# Wikipedia with init and sidecar (exercise 5.4)

One pod serves a Wikipedia page with nginx. Three containers share an `emptyDir` volume:

- `fetch-kubernetes` (init container) downloads <https://en.wikipedia.org/wiki/Kubernetes> as `index.html` and exits.
  nginx starts only after it has succeeded.
- `random-page` (native sidecar: an init container with `restartPolicy: Always`, Kubernetes 1.29+) loops forever: it
  sleeps a random 300–900 s (`MIN_SECONDS`/`MAX_SECONDS`), then replaces `index.html` with
  <https://en.wikipedia.org/wiki/Special:Random>.
- `nginx` serves the volume read-only from `/usr/share/nginx/html`.

Both fetchers run `fetch.sh` from `manifests/configmap.yaml`. The script sends a descriptive `User-Agent` (Wikipedia
answers curl's default one with a 403), follows redirects, adds a `<base href>` so Wikipedia's root-relative CSS and links
work, and renames the file into place so nginx never serves a half-written page.

## Deployment

```bash
k3d cluster create wikipedia
kubectl apply -f wikipedia/manifests/
kubectl port-forward svc/wikipedia 8080:80
```

Open <http://localhost:8080>. Each fetch is logged with the page title:

```bash
kubectl logs deploy/wikipedia -c random-page -f
```

To see the page change without waiting minutes, shorten the interval:
`kubectl set env deploy/wikipedia -c random-page MIN_SECONDS=20 MAX_SECONDS=40`.
