> **Exercise 5.3:** the log app in this mesh, with a 75/25 greeter split, is in [log_output](log_output). It uses the cluster set up below.

# Exercise 5.2: Istio ambient mode on k3d

Follows the Istio ambient [getting started](https://istio.io/latest/docs/ambient/getting-started/) guide up to "Clean up", with Istio 1.32.2.

## Cluster

A separate k3d cluster with Traefik disabled, so it doesn't compete with Istio's gateways:

```sh
k3d cluster create istio --api-port 6550 --k3s-arg '--disable=traefik@server:*' --wait
```

## Prometheus

Kiali needs Prometheus. Installed with Helm into `monitoring`:

```sh
helm install prom prometheus-community/prometheus -n monitoring --create-namespace \
  --set server.global.scrape_interval=15s
```

The chart's default scrape interval is 1m. Kiali's graph defaults to "Last 1m", and a rate over one minute needs at least two samples, so with the default interval the graph stays empty even though the metrics exist.

## Istio

Download the release (outside this repo) and put `istioctl` on the PATH:

```sh
curl -L https://istio.io/downloadIstio | sh -
cd istio-1.32.2
export PATH=$PWD/bin:$PATH
```

Install the ambient profile:

```sh
istioctl install --set profile=ambient --set values.global.platform=k3d \
  --set values.cni.cniBinDir=/var/lib/rancher/k3s/data/cni --skip-confirmation
```

`values.global.platform=k3d` alone isn't enough on k3s v1.35. It installs the `istio-cni` plugin to `/bin`, but this k3s looks for CNI plugins in `/var/lib/rancher/k3s/data/cni`. Ztunnel then sticks in `ContainerCreating` with `failed to find plugin "istio-cni"`. The broken CNI config also blocks every new pod, so the fix is to recreate the cluster and install with `cniBinDir` set as above.

Gateway API CRDs (k3s doesn't ship them once Traefik is disabled):

```sh
kubectl get crd gateways.gateway.networking.k8s.io &> /dev/null || \
  kubectl apply --server-side -f https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.7.0/experimental-install.yaml
```

## Bookinfo, Kiali, policies

Run these from the Istio release directory. The repo's [manifests](.) are referenced with `$REPO`:

```sh
kubectl apply -f samples/bookinfo/platform/kube/bookinfo.yaml -f samples/bookinfo/platform/kube/bookinfo-versions.yaml
kubectl apply -f samples/bookinfo/gateway-api/bookinfo-gateway.yaml
kubectl annotate gateway bookinfo-gateway networking.istio.io/service-type=ClusterIP
kubectl label namespace default istio.io/dataplane-mode=ambient
```

Kiali uses the sample `samples/addons/kiali.yaml`, with the Prometheus URL added to its config:

```yaml
prometheus:
  enabled: true
  url: http://prom-prometheus-server.monitoring:80
```

Then:

```sh
kubectl port-forward svc/bookinfo-gateway-istio 8080:80 &
for i in $(seq 1 100); do curl -sSI -o /dev/null http://localhost:8080/productpage; done
istioctl dashboard kiali

kubectl apply -f $REPO/istio/01-productpage-ztunnel.yaml     # L4: only the gateway may reach productpage
kubectl apply -f samples/curl/curl.yaml
istioctl waypoint apply --enroll-namespace --wait
kubectl apply -f $REPO/istio/02-productpage-waypoint.yaml    # L7: curl may only GET
kubectl apply -f $REPO/istio/03-productpage-ztunnel-with-waypoint.yaml
kubectl apply -f $REPO/istio/04-reviews-route.yaml           # 90/10 split reviews-v1/v2
```
