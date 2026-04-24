# StateDocumentManagement

Корневой README для запуска и эксплуатации прототипа `ГосДокументооборот`.

Основной код и Kubernetes-манифесты находятся в каталоге `prototype/`.

## 1) Что нужно установить

Минимально для Windows:

- `Docker Desktop` (AMD64 для обычного x86_64 ПК)
- `kubectl`
- `minikube`
- `Python 3.11+` (для локальных скриптов оценки/тестов)

Проверка:

```powershell
docker version
kubectl version --client
minikube version
python --version
```

## 2) Быстрый запуск в Kubernetes (основной режим)

Все команды выполняйте из `prototype/`.

```powershell
cd .\prototype
```

### 2.1 Поднять minikube

Если Docker Desktop выделяет мало памяти, используйте 4-6 GB:

```powershell
minikube start --driver=docker --cpus=4 --memory=6144
kubectl get nodes
```

### 2.2 Собрать образ

```powershell
docker build -t gosdoc-prototype:latest .
```

### 2.3 Развернуть манифесты

```powershell
.\scripts\deploy-k8s.ps1
kubectl get pods -n docs
```

Дождитесь, пока поды станут `1/1 Running`.

## 3) Доступ к API

```powershell
minikube service api-gateway -n docs --url
```

Вы получите URL вида `http://127.0.0.1:53611`.

Важно: при `driver=docker` на Windows этот терминал должен оставаться открытым, пока нужен доступ по URL.

Проверка health:

```powershell
curl.exe http://127.0.0.1:53611/health
```

## 4) Базовый smoke-тест API

### 4.1 Загрузка документа

У endpoint `/documents/upload` обязательное поле `owner`.

```powershell
$base = "http://127.0.0.1:53611"
curl.exe -X POST "$base/documents/upload" `
  -F "owner=admin" `
  -F "file=@C:\Users\<USER>\Desktop\test.pdf"
```

Пример ответа:

```json
{"doc_id":"...","status":"queued_for_processing"}
```

### 4.2 Получить статус документа

```powershell
curl.exe "$base/documents/<DOC_ID>"
```

В рабочем потоке статус меняется до `processed`.

## 5) Мониторинг и наблюдаемость

### 5.1 Проверка подов и сервисов

```powershell
kubectl get pods -n docs
kubectl get svc -n docs
```

### 5.2 Prometheus

```powershell
kubectl port-forward -n docs svc/prometheus 9090:9090
```

Открыть: `http://localhost:9090`

### 5.3 Jaeger

```powershell
kubectl port-forward -n docs svc/jaeger 16686:16686
```

Открыть: `http://localhost:16686`

### 5.4 Elasticsearch

```powershell
kubectl port-forward -n docs svc/elasticsearch 9200:9200
```

Проверка:

```powershell
curl.exe http://localhost:9200
```

## 6) Как смотреть логи

### 6.1 По deployment

```powershell
kubectl logs -n docs deploy/api-gateway --tail=100
kubectl logs -n docs deploy/doc-service --tail=100
kubectl logs -n docs deploy/celery-worker --tail=100
kubectl logs -n docs deploy/immunity-engine --tail=100
```

### 6.2 В реальном времени

```powershell
kubectl logs -n docs deploy/doc-service -f
```

### 6.3 Если под падает

```powershell
kubectl get pods -n docs
kubectl logs -n docs <pod-name> --previous
kubectl describe pod -n docs <pod-name>
```

## 7) Типовые проблемы и решения

- `CrashLoopBackOff` у нескольких сервисов сразу  
  Обычно смотрите логи `doc-service`/`auth-service`: зависимые сервисы падают каскадом.

- `minikube ... memory ...`  
  Уменьшите память в команде старта, например `--memory=6144`, либо увеличьте Memory в Docker Desktop.

- `TLS handshake timeout` / `context deadline exceeded`  
  Перезапустите Docker Desktop, затем:
  ```powershell
  minikube stop
  minikube delete
  minikube start --driver=docker --cpus=4 --memory=6144
  ```

- Ошибка `curl: (26) Failed to open/read local data`  
  Неверный путь к файлу в `-F "file=@..."`.

## 8) Полезные команды эксплуатации

Перезапуск конкретных сервисов:

```powershell
kubectl rollout restart deploy -n docs api-gateway auth-service doc-service
```

Проверка rollout:

```powershell
kubectl rollout status deploy/doc-service -n docs
```

Остановка стенда:

```powershell
minikube stop
```

Полное удаление стенда:

```powershell
minikube delete
```

---

Подробный README самого прототипа: `prototype/README.md`.
