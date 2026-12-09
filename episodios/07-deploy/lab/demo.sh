#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

language=${1:-python}
case "$language" in python|go|rust) ;; *) echo "Uso: bash demo.sh [python|go|rust]" >&2; exit 2 ;; esac
for tool in docker kind kubectl python3; do
  command -v "$tool" >/dev/null || { echo "Instale $tool para rodar o laboratório local." >&2; exit 2; }
done

# Não utiliza contexto Kubernetes pessoal ou daemon Docker remoto.
unset DOCKER_HOST DOCKER_TLS_VERIFY DOCKER_CERT_PATH BUILDX_BUILDER BUILDKIT_HOST
export DOCKER_CONTEXT=default KIND_EXPERIMENTAL_PROVIDER=docker
endpoint=$(docker context inspect default --format '{{.Endpoints.docker.Host}}')
case "$endpoint" in unix:///*) ;; *) echo "Necessário Docker local com socket Unix." >&2; exit 2 ;; esac
docker info >/dev/null
tmp=$(mktemp -d "${TMPDIR:-/tmp}/sd-ep07.XXXXXXXX")
export KUBECONFIG="$tmp/kubeconfig"
token=$(python3 -c 'import secrets; print(secrets.token_hex(4))')
cluster=sd-ep07-$token
context=kind-$cluster
image=sd-ep07-$language-$token
namespace=sd-ep07-lab
sampler_pid=
created=0

k() { kubectl --kubeconfig "$KUBECONFIG" --context "$context" -n "$namespace" "$@"; }
stop_probe() {
  if [ -n "$sampler_pid" ]; then
    : > "$tmp/stop-probe"
    wait "$sampler_pid" || true
    sampler_pid=
  fi
}
cleanup() {
  stop_probe
  if [ "$created" -eq 1 ]; then kind delete cluster --name "$cluster" >&2 || true; fi
  for version in v1 v2 v3-bad; do docker image rm "$image:$version" >/dev/null 2>&1 || true; done
  rm -rf -- "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if kind get clusters | grep -Fxq "$cluster"; then
  echo "Nome de cluster já existe; não vou reutilizá-lo." >&2
  exit 2
fi
created=1
kind create cluster --name "$cluster" --config k8s/kind.yaml --kubeconfig "$KUBECONFIG" --wait 120s
if [ "$(kubectl --kubeconfig "$KUBECONFIG" config current-context)" != "$context" ]; then
  echo "Contexto local inesperado; interrompendo." >&2; exit 2
fi
api=$(kubectl --kubeconfig "$KUBECONFIG" config view --minify -o jsonpath='{.clusters[0].cluster.server}')
case "$api" in https://127.0.0.1:*) ;; *) echo "API Kubernetes não local; interrompendo." >&2; exit 2 ;; esac

for version in v1 v2 v3-bad; do
  docker build --build-arg "LAB_RELEASE=$version" -t "$image:$version" "./$language"
  kind load docker-image "$image:$version" --name "$cluster"
done
k apply -f k8s/namespace.yaml -f k8s/service.yaml -f k8s/probe.yaml
sed "s/sd-ep07-python:v1/$image:v1/" k8s/deployment.yaml | k apply -f -
k wait --for=condition=Ready pod/probe --timeout=120s
k rollout status deployment/seats --timeout=120s

probe() {
  # Exec usa o Pod cliente; o destino HTTP é o DNS do Service ClusterIP.
  k --request-timeout=10s exec pod/probe -- curl --noproxy '*' --fail --silent --show-error \
    --max-time 3 --dump-header - --output /dev/null http://seats:8080/healthz |
    awk 'tolower($1) == "x-lab-version:" { gsub(/\r/, "", $2); print $2; found=1 } END { if (!found) exit 1 }'
}
expect_version() {
  local expected=$1 actual i
  for i in {1..15}; do
    actual=$(probe) || actual=erro
    if [ "$actual" = "$expected" ]; then
      printf 'Service respondeu 200, X-Lab-Version=%s\n' "$actual"
      return 0
    fi
    sleep 1
  done
  printf 'Esperava %s no Service; recebi %s\n' "$expected" "$actual" >&2
  return 1
}
sample() {
  local version
  while [ ! -e "$tmp/stop-probe" ]; do
    if version=$(probe 2>> "$tmp/probe.stderr"); then
      printf '%s 200 %s\n' "$(date -u '+%H:%M:%S')" "$version"
    else
      printf '%s FALHA\n' "$(date -u '+%H:%M:%S')"
    fi
    sleep 1
  done
}

expect_version v1
sample > "$tmp/probe.log" &
sampler_pid=$!
echo "Atualização saudável: v1 → v2"
k set image deployment/seats "api=$image:v2"
k rollout status deployment/seats --timeout=120s
expect_version v2

echo "Atualização com readiness quebrada: v2 → v3-bad"
# Patch único: não existe intervalo em que a imagem ruim ganhe a probe antiga.
k patch deployment seats --type=strategic -p \
  "{\"spec\":{\"template\":{\"spec\":{\"containers\":[{\"name\":\"api\",\"image\":\"$image:v3-bad\",\"readinessProbe\":{\"httpGet\":{\"path\":\"/readyz-ausente\",\"port\":\"http\"}}}]}}}}"
if k rollout status deployment/seats --timeout=60s; then
  echo "A revisão ruim não deveria concluir." >&2; exit 1
fi
reason=$(k get deployment seats -o jsonpath='{.status.conditions[?(@.type=="Progressing")].reason}')
[ "$reason" = ProgressDeadlineExceeded ] || { echo "Falha inesperada: $reason" >&2; exit 1; }
k get pods -l app=seats -o json | python3 -c '
import json, sys
items = json.load(sys.stdin)["items"]
bad = [p for p in items if p["spec"]["containers"][0]["image"] == sys.argv[1]]
assert len(bad) == 1, f"Esperava um Pod da revisão ruim; encontrei {len(bad)}"
pod = bad[0]
assert pod["status"]["phase"] == "Running", pod["status"]["phase"]
condition = {c["type"]: c["status"] for c in pod["status"].get("conditions", [])}
assert condition.get("Ready") == "False", condition
print("v3-bad: Pod Running, Ready=False")
' "$image:v3-bad"
expect_version v2
k get pods,replicasets,endpointslices

echo "Rollback: volta ao template v2, inclusive ao caminho da probe"
k rollout undo deployment/seats
k rollout status deployment/seats --timeout=120s
path=$(k get deployment seats -o jsonpath='{.spec.template.spec.containers[0].readinessProbe.httpGet.path}')
[ "$path" = /healthz ] || { echo "Rollback não restaurou a probe." >&2; exit 1; }
expect_version v2
stop_probe
cat "$tmp/probe.log"
if ! awk 'NF { n++; if ($2 != "200" || ($3 != "v1" && $3 != "v2")) bad++ } END { exit !(n > 0 && !bad) }' "$tmp/probe.log"; then
  cat "$tmp/probe.stderr" >&2
  echo "Amostragem incompleta ou com falha; verifique o resultado, não presuma disponibilidade." >&2
  exit 1
fi
echo "Sem falha nas amostras do Service; isso não é garantia de zero indisponibilidade."
