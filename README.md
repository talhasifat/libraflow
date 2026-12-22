# LibraFlow

For the reviewed infrastructure, monitoring, backup and data pipeline procedures start with the [handover guide](docs/660719-aws-foundation.md) and [operations runbook](docs/06-runbook.md).

## Run with Docker Compose

Install Docker with the Compose plugin and Node.js 22.12 or newer for the local configuration script. Run these commands from the repository root.

```sh
node scripts/configure-compose.mjs
docker compose up --build --wait
```

Open [LibraFlow](http://127.0.0.1:8080/). Set `LIBRAFLOW_WEB_PORT` in the root `.env` to change the host port. The script generates a Git-ignored `.env` with local credentials and preserves it on subsequent runs. Keep it with the Compose volumes because PostgreSQL and MongoDB initialize their credentials when the volumes are first created.

Compose builds on the official PostgreSQL and MongoDB images by copying in the committed initialization scripts. Compose applies the Prisma and Alembic migrations before starting their respective APIs. NGINX serves the frontend and proxies the four API paths. The APIs, databases, and RabbitMQ communicate on the Compose network. Only the frontend publishes a host port, bound to loopback.

```sh
docker compose ps
docker compose logs --tail=50
docker compose exec book-service node src/seed.js
docker compose down
```

Seeding adds eight optional sample books. Run `docker compose down` when you want to stop the stack and retain its data.

To create a local librarian, open a shell with `docker compose exec user-service sh`, then run the following. Enter a password of 12 to 72 characters at the prompt.

```sh
printf 'Librarian password: '
read -rs librarian_password
printf '\n'
LIBRARIAN_NAME='Local Librarian' LIBRARIAN_EMAIL='librarian@example.test' \
  LIBRARIAN_PASSWORD="$librarian_password" node src/bootstrap.js
unset librarian_password
exit
```

## Image and registry names

The local Compose project is `libraflow-compose`, with separate containers and volumes from the host-based development setup. Each application image has its own multi-stage Dockerfile, uses digest-pinned base images, and runs as a non-root user. The frontend and Node.js APIs use Alpine. The Python APIs use Debian slim to support pinned binary wheels, including PyMongo. Local image tags default to `local` and can be set with `LIBRAFLOW_IMAGE_TAG`.

| Compose service | Dockerfile | AWS ECR repository name for deployment |
| --- | --- | --- |
| `frontend` | [frontend/Dockerfile](frontend/Dockerfile) | `trainee-<id>-libraflow-ecr-frontend` |
| `user-service` | [services/user-service/Dockerfile](services/user-service/Dockerfile) | `trainee-<id>-libraflow-ecr-user-service` |
| `book-service` | [services/book-service/Dockerfile](services/book-service/Dockerfile) | `trainee-<id>-libraflow-ecr-book-service` |
| `loan-service` | [services/loan-service/Dockerfile](services/loan-service/Dockerfile) | `trainee-<id>-libraflow-ecr-loan-service` |
| `notification-service` | [services/notification-service/Dockerfile](services/notification-service/Dockerfile) | `trainee-<id>-libraflow-ecr-notification-service` |

The ECR names follow section 3 of the AWS Guideline. Substitute the assigned trainee ID when creating ECR from infrastructure code and apply the required AWS tags, including `Environment=prod`. Use an immutable Git SHA tag and deploy by digest as specified in the [technical plan](docs/05_Technical_Specification_v1.md#6-container-registry-and-workloads). Compose provides the local build and integration workflow. Checkpoint 2 requires separate Kubernetes deployments for DEV and PROD.
