# Exercise 5.3: Log app, the Service Mesh Edition

The log output app ([../../log_output](../../log_output)) in Istio's ambient mesh on a local k3d cluster, with a new greeter service whose traffic is split 75/25 between two versions.

This directory is a Kustomize overlay on `log_output/`. It changes only what differs from the GKE setup:

- The `exercises` namespace is enrolled in ambient mode and uses a waypoint ([waypoint.yaml](waypoint.yaml)).
- `my-gateway` uses Istio's gateway class instead of GKE's load balancer.
- Pingpong is a plain Deployment instead of an Argo Rollout, and the GKE health check is dropped.
- The images are built locally.
- The greeter is added ([greeter.yaml](greeter.yaml)): `greeter-v1` and `greeter-v2` run the same image ([greeter_app](../../log_output/greeter_app)) with a different `VERSION`. `greeter-svc` selects both, and `greeter-svc-1`/`greeter-svc-2` select one version each.
- [greeter-route.yaml](greeter-route.yaml) is an HTTPRoute with `greeter-svc` as its parent, so the waypoint sends 75% of the calls to `greeter-svc-1` and 25% to `greeter-svc-2`.
- Stamppong gets `GREETER_SERVICE_URL`, so it adds a `greetings:` line to its output. Without that variable, as on GKE, the output is unchanged.

## Cluster

Set up the cluster, Prometheus, Istio, the Gateway API CRDs and Kiali as in [../README.md](../README.md). The Bookinfo sample and its policies are not needed.

## Deploy

From the repo root:

```sh
for a in pingpong stamppong greeter; do docker build -t $a:local log_output/${a}_app; done
k3d image import -c istio pingpong:local stamppong:local greeter:local

kubectl create namespace exercises
kubectl -n exercises create secret generic postgres-secret \
  --from-literal=POSTGRES_DB=counterdb --from-literal=POSTGRES_USER=appuser \
  --from-literal=POSTGRES_PASSWORD=<password>

kubectl apply -k istio/log_output
```

## Try it

```sh
kubectl -n exercises port-forward svc/my-gateway-istio 8080:80 &
curl localhost:8080/            # ends with "greetings: Hello from version 1" (or 2)
for i in $(seq 200); do curl -s localhost:8080/ | grep greetings; done | sort | uniq -c
istioctl dashboard kiali        # Graph, namespace exercises
```

About three in four greetings should come from version 1. In Kiali's graph, the edges from `greeter-svc` to `greeter v1` and `greeter v2` should show about 75% and 25% of the requests.
