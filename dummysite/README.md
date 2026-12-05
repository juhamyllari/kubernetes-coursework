# DummySite (exercise 5.1)

A `DummySite` custom resource and a controller for it. Creating a `DummySite` with a `website_url` makes the
controller fetch that page and serve a copy of it from the cluster.

```yaml
apiVersion: stable.dwk/v1
kind: DummySite
metadata:
  name: example
spec:
  website_url: https://example.com/
```

## How it works
- `manifests/crd.yaml` defines the `DummySite` type (group `stable.dwk`, version `v1`, namespaced, short name `ds`).
  `spec.website_url` is a required string.
- `controller/controller.py` watches DummySites in its own namespace (a plain `watch.Watch().stream`, Python `kubernetes` client).
  On `ADDED` it downloads the page and creates a ConfigMap (the HTML), a Deployment (nginx with the ConfigMap mounted as
  its web root) and a Service, all named `dummysite-<name>`.
- The created objects have an `ownerReferences` entry pointing at the DummySite, so deleting the DummySite deletes them too.
  The controller has no delete code.
- The fetch sends its own `User-Agent`, because some sites (Wikipedia, for one) reject Python's default one with a 403.
- A `<base href>` tag is inserted into the HTML so relative links (CSS, images) load from the original site.
- `manifests/rbac.yaml`: ServiceAccount, Role and RoleBinding. The Role allows get/list/watch on `dummysites` and create on
  `configmaps`, `services` and `deployments`, in the `default` namespace only.

## Deployment
Tested on k3d, so the image is loaded into the cluster directly instead of going through a registry:

```bash
k3d cluster create dummysite
docker build -t dummysite-controller:dev dummysite/controller
k3d image import dummysite-controller:dev -c dummysite

kubectl apply -f dummysite/manifests/crd.yaml
kubectl apply -f dummysite/manifests/rbac.yaml
kubectl apply -f dummysite/manifests/deployment.yaml
kubectl apply -f dummysite/manifests/example.yaml
```

View the copy with `kubectl port-forward svc/dummysite-example 8080:80` and open <http://localhost:8080>.
Delete the DummySite (`kubectl delete -f dummysite/manifests/example.yaml`) and the site disappears with it.
A port-forward is tied to one pod, so after deleting and re-applying the DummySite it must be restarted.

## Limitations
- Editing `website_url` of an existing DummySite does nothing (`MODIFIED` events are ignored).
- If the fetch fails the controller logs the error and does not retry until it is restarted
  (`kubectl rollout restart deploy/dummysite-controller` replays existing DummySites).
- The page must fit in a ConfigMap (1 MiB).
- Only one namespace is watched (`NAMESPACE`, set from the pod's own namespace).

## Gotcha: DNS for example.com
On my home network the router's DNS did not resolve `example.com` (or `example.org`), so the controller's fetch failed with
`Name or service not known`. Public resolvers worked, so I pointed the k3d cluster's CoreDNS at them
(`forward . 1.1.1.1 8.8.8.8` in the `coredns` ConfigMap in `kube-system`, then restarted CoreDNS).
