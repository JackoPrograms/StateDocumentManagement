# ГосДокументооборот — прототип по `методика.md`

**Целевое развёртывание: только Kubernetes** (как в методике: minikube для разработки или полноценный кластер). Оркестрация через **Docker Compose** в репозитории **не является** способом, соответствующим пункту методики про Kubernetes; compose оставлен опционально для машин без кластера (см. конец файла).

Стек: **Python (FastAPI), PostgreSQL, Redis, Celery, Kubernetes, Prometheus, Elasticsearch, Jaeger (OpenTelemetry), Qdrant, Locust, LLM/RAG (опционально).**

## Состав (в кластере)

| Компонент | Назначение |
| --- | --- |
| `api-gateway` | Вход, проксирование |
| `auth-service` | JWT (mock) |
| `doc-service` | Multipart, метаданные **PostgreSQL `docdb`**, **Celery** `doc:processing` |
| `celery-worker` | Обработка, `doc:processed` / уведомления |
| `celery-exporter` | `celery_queue_length{queue="doc:processing"}` (p7) |
| `postgres-exporter` | p8: `pg_stat_database_numbackends` |
| `kube-state-metrics` | Метрики для PromQL (реплики и др.) |
| `notification-service` / `external-adapter` / `report-service` | Как в методике |
| `prometheus` | Сбор `/metrics` |
| `jaeger` (OTLP :4317) | Трассировка |
| `elasticsearch` | Логи для семантического слоя |
| `immunity-engine` | Prometheus + (при настройке) ES/Jaeger, Qdrant, RAG, **Kubernetes API** при `EXECUTE_K8S_REACTION=1` |

Манифесты: [k8s/](k8s/).

---

## Развёртывание в Kubernetes (основной путь)

### 1. Сборка образа приложения

Из каталога `prototype/`:

```bash
docker build -t gosdoc-prototype:latest .
```

### 2. Доставка образа в кластер

**minikube:**

```bash
minikube image load gosdoc-prototype:latest
```

**kind:**

```bash
kind load docker-image gosdoc-prototype:latest --name <cluster>
```

### 3. Применение манифестов

**Linux / macOS / Git Bash:**

```bash
cd prototype
chmod +x scripts/deploy-k8s.sh
./scripts/deploy-k8s.sh
```

**Windows (PowerShell):**

```powershell
cd prototype
.\scripts\deploy-k8s.ps1
```

**Вручную (тот же порядок):**

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap-env.yaml
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/infrastructure.yaml
kubectl apply -f k8s/monitoring-jaeger-prometheus.yaml
kubectl apply -f k8s/elasticsearch.yaml
kubectl apply -f k8s/applications.yaml
```

### 4. Проверка и доступ к API

```bash
kubectl get pods -n docs
kubectl get svc -n docs
```

**minikube** — внешний URL шлюза:

```bash
minikube service api-gateway -n docs --url
```

Нагрузочный тест **Locust** указывайте на этот URL (`--host`).

### 5. Prometheus / Jaeger / Elasticsearch (в namespace `docs`)

Проброс портов или `kubectl port-forward` по сервисам `prometheus`, `jaeger`, `elasticsearch` в `docs`.

---

## Переменные среды (часть)

| Переменная | Смысл |
| --- | --- |
| `USE_PROMETHEUS` | 1: брать P(t) с Prometheus |
| `FALLBACK_METRICS_SNAPSHOT` | 1: fallback на `/internal/metrics-snapshot` при пустых сериях |
| `USE_SENTENCE_TRANSFORMER` | 1: Sentence Transformers (тяжёлая загрузка) |
| `OPENAI_API_KEY` | RAG/LLM |
| `EXECUTE_K8S_REACTION` | в ConfigMap для k8s задано **1** — реакции через Kubernetes API |

Уточнение по **Deckhouse Kubernetes Platform** (Росгеолфонд): в репозитории используется **стандартный Kubernetes API** и манифесты; перенос на DKP — вопрос политик кластера и CI/CD, не кода методики.

---

## Оценка эффективности (P1–P3)

На машине с Python (можно вне кластера, если есть данные):

```bash
cd prototype
python scripts/evaluate_p1_p3.py scripts/sample_incidents.jsonl
```

## LLM-сценарий staging (опция)

```bash
set OPENAI_API_KEY=...
python scripts/llm_staging_scenario.py
```

## Тренировка труб по истории Prometheus

Из пода или dev-машины с доступом к `http://prometheus.docs:9090` (или port-forward):

```bash
set PROMETHEUS_URL=http://localhost:9090
set TRAIN_DAYS=7
python -m immunity.train_prometheus_history
```

---

## Опционально: Docker Compose (без Kubernetes)

Файл [docker-compose.yml](docker-compose.yml) поднимает те же сервисы **без** kube-apiserver. Это **не** эквивалент методического требования «оркестрация Kubernetes»; используйте только если кластер временно недоступен.

```bash
docker compose up --build
```

---

## Структура репозитория

- [services/](services/) — микросервисы, [services/instrumentation.py](services/instrumentation.py)  
- [celery_app.py](celery_app.py) / [worker/tasks.py](worker/tasks.py) — Celery  
- [immunity/](immunity/) — детектор, Qdrant, RAG, реакция  
- [k8s/](k8s/) — **единственный целевой** способ развёртывания по методике  
- [scripts/deploy-k8s.sh](scripts/deploy-k8s.sh) / [scripts/deploy-k8s.ps1](scripts/deploy-k8s.ps1)  
- [config/prometheus.yml](config/prometheus.yml)  
- [locustfile.py](locustfile.py)  
- [scripts/evaluate_p1_p3.py](scripts/evaluate_p1_p3.py)  
