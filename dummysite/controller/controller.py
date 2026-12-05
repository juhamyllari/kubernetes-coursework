import os
import re
import urllib.request

from kubernetes import client, config, watch
from kubernetes.client.rest import ApiException

GROUP = "stable.dwk"
VERSION = "v1"
PLURAL = "dummysites"

# The controller only watches (and creates things in) its own namespace,
# which matches the namespaced Role we will give it.
NAMESPACE = os.environ.get("NAMESPACE", "default")
NGINX_IMAGE = os.environ.get("NGINX_IMAGE", "nginx:1.27-alpine")
USER_AGENT = "dummysite-controller/1.0 (Kubernetes coursework)"


def load_kube_config():
    try:
        config.load_incluster_config()  # running as a pod
    except config.ConfigException:
        config.load_kube_config()  # running on a dev machine


def fetch_html(url):
    # Some sites (e.g. Wikipedia) reject Python's default User-Agent with 403.
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=15) as response:
        html = response.read().decode("utf-8", errors="replace")
    # Relative links (CSS, images) would break when served from our own
    # address. A <base> tag makes the browser resolve them against the
    # original site instead.
    base_tag = f'<base href="{url}">'
    if re.search(r"<head[^>]*>", html, flags=re.IGNORECASE):
        return re.sub(
            r"(<head[^>]*>)", r"\1" + base_tag, html, count=1, flags=re.IGNORECASE
        )
    return base_tag + html


def build_resources(dummysite, html):
    name = dummysite["metadata"]["name"]
    labels = {"app": f"dummysite-{name}"}

    # Makes Kubernetes delete these objects when the DummySite is deleted.
    owner = client.V1OwnerReference(
        api_version=f"{GROUP}/{VERSION}",
        kind="DummySite",
        name=name,
        uid=dummysite["metadata"]["uid"],
        controller=True,
        block_owner_deletion=True,
    )

    def meta():
        return client.V1ObjectMeta(
            name=f"dummysite-{name}", labels=labels, owner_references=[owner]
        )

    configmap = client.V1ConfigMap(metadata=meta(), data={"index.html": html})

    deployment = client.V1Deployment(
        metadata=meta(),
        spec=client.V1DeploymentSpec(
            replicas=1,
            selector=client.V1LabelSelector(match_labels=labels),
            template=client.V1PodTemplateSpec(
                metadata=client.V1ObjectMeta(labels=labels),
                spec=client.V1PodSpec(
                    containers=[
                        client.V1Container(
                            name="nginx",
                            image=NGINX_IMAGE,
                            ports=[client.V1ContainerPort(container_port=80)],
                            volume_mounts=[
                                client.V1VolumeMount(
                                    name="site", mount_path="/usr/share/nginx/html"
                                )
                            ],
                        )
                    ],
                    volumes=[
                        client.V1Volume(
                            name="site",
                            config_map=client.V1ConfigMapVolumeSource(
                                name=f"dummysite-{name}"
                            ),
                        )
                    ],
                ),
            ),
        ),
    )

    service = client.V1Service(
        metadata=meta(),
        spec=client.V1ServiceSpec(
            selector=labels,
            ports=[client.V1ServicePort(port=80, target_port=80)],
        ),
    )

    return configmap, deployment, service


def create_if_missing(create_fn, body):
    """Create an object; if it already exists (409), leave it alone."""
    try:
        create_fn(NAMESPACE, body)
    except ApiException as e:
        if e.status != 409:
            raise
        print(f"  {body.metadata.name} already exists, skipping", flush=True)


def handle_added(dummysite):
    name = dummysite["metadata"]["name"]
    url = dummysite["spec"]["website_url"]
    print(f"DummySite {name}: fetching {url}", flush=True)

    try:
        html = fetch_html(url)
    except Exception as e:
        print(f"DummySite {name}: could not fetch {url}: {e}", flush=True)
        return

    configmap, deployment, service = build_resources(dummysite, html)
    core = client.CoreV1Api()
    apps = client.AppsV1Api()
    create_if_missing(core.create_namespaced_config_map, configmap)
    create_if_missing(apps.create_namespaced_deployment, deployment)
    create_if_missing(core.create_namespaced_service, service)
    print(f"DummySite {name}: done", flush=True)


def main():
    load_kube_config()
    custom = client.CustomObjectsApi()
    print(f"Watching DummySites in namespace {NAMESPACE}", flush=True)

    while True:
        try:
            # On (re)connect the API replays every existing object as ADDED,
            # which is why handle_added must be safe to run twice.
            for event in watch.Watch().stream(
                custom.list_namespaced_custom_object,
                GROUP,
                VERSION,
                NAMESPACE,
                PLURAL,
            ):
                if event["type"] == "ADDED":
                    handle_added(event["object"])
                # DELETED needs no code: ownerReferences make Kubernetes
                # garbage-collect the ConfigMap, Deployment and Service.
        except Exception as e:
            # Watches time out regularly; reconnect.
            print(f"Watch ended ({e}), reconnecting", flush=True)


if __name__ == "__main__":
    main()
