#!/usr/bin/env bash
# Triage - one-command setup and run for any machine with (or ready for) Docker.
#
#   ./run.sh            # set up if needed, then start everything
#   ./run.sh up         # same
#   ./run.sh down       # stop the stack
#   ./run.sh restart    # restart
#   ./run.sh logs       # follow logs
#   ./run.sh status     # container status
#   ./run.sh help       # this text
#
# It is idempotent: on a machine where the project is already set up it just
# starts/keeps the stack running and prints the links.

set -euo pipefail

cd "$(dirname "$0")"

GREEN="$(printf '\033[0;32m')"; YELLOW="$(printf '\033[0;33m')"; RED="$(printf '\033[0;31m')"
CYAN="$(printf '\033[0;36m')"; BOLD="$(printf '\033[1m')"; OFF="$(printf '\033[0m')"
say()  { printf "${CYAN}==>${OFF} %s\n" "$*"; }
ok()   { printf "${GREEN} ok ${OFF} %s\n" "$*"; }
warn() { printf "${YELLOW} !! ${OFF} %s\n" "$*"; }
die()  { printf "${RED} xx ${OFF} %s\n" "$*" >&2; exit 1; }

ACTION="${1:-up}"

usage() {
  cat <<EOF
${BOLD}Triage - setup & run${OFF}

  ./run.sh [command]

Commands:
  up        Set up (first time) and start the stack. Default.
  down      Stop the stack (keeps data volumes).
  restart   Restart the stack.
  logs      Follow container logs.
  status    Show container status.
  help      Show this help.

Environment:
  NO_BUILD=1   Skip the image build on 'up' (faster when nothing changed).

First run on a new machine:
  1. installs nothing without asking: if Docker is missing you are offered
     the right install command for your OS (or told what to do).
  2. creates backend/backend.env from backend.env.example if missing.
  3. builds and starts 11 containers (5 demo services, Postgres, Redis,
     traffic generator, monitor, backend, frontend).
  4. seeds the demo architecture diagram + runbooks on an empty instance.

No LLM key is required: without one the diagnosis engine runs deterministically.
Add a key in backend/backend.env (or later in Settings -> Model) to use a model.
EOF
}

# ---------------------------------------------------------------- docker ---
docker_ok() { command -v docker >/dev/null 2>&1; }

install_docker() {
  local os
  os="$(uname -s)"
  if [ "$os" = "Darwin" ]; then
    warn "Install Docker Desktop for macOS: https://docs.docker.com/desktop/install/mac-install/"
    return 1
  fi
  local id=""
  [ -f /etc/os-release ] && id="$(. /etc/os-release && echo "$ID")"
  case "$id" in
    ubuntu|debian|linuxmint|pop)
      say "Installing Docker with apt (you may be asked for your password)"
      sudo apt-get update
      sudo apt-get install -y docker.io docker-compose-v2 || sudo apt-get install -y docker.io docker-compose-plugin
      sudo systemctl enable --now docker || true
      ;;
    arch|manjaro|endeavouros)
      say "Installing Docker with pacman"
      sudo pacman -S --needed --noconfirm docker docker-compose
      sudo systemctl enable --now docker || true
      ;;
    fedora|rhel|centos)
      say "Installing Docker with dnf"
      sudo dnf install -y docker docker-compose-plugin
      sudo systemctl enable --now docker || true
      ;;
    *)
      warn "Unknown distro. Install Docker Engine + Compose plugin: https://docs.docker.com/engine/install/"
      return 1
      ;;
  esac
  docker_ok
}

ensure_docker() {
  if ! docker_ok; then
    warn "Docker was not found on this machine."
    read -r -p "Try to install it automatically? [y/N] " answer
    case "$answer" in
      y|Y) install_docker || die "Could not install Docker. See https://docs.docker.com/engine/install/" ;;
      *) die "Docker is required. Install it from https://docs.docker.com/engine/install/ and rerun ./run.sh" ;;
    esac
  fi

  if ! docker info >/dev/null 2>&1; then
    warn "Docker is installed but the daemon is not running."
    if [ "$(uname -s)" = "Darwin" ]; then
      say "Opening Docker Desktop..."
      open -a Docker >/dev/null 2>&1 || true
    else
      say "Trying: sudo systemctl start docker"
      sudo systemctl start docker || true
    fi
    for _ in $(seq 1 30); do
      docker info >/dev/null 2>&1 && break
      sleep 2
    done
    docker info >/dev/null 2>&1 || die "Docker daemon is still not reachable. Start Docker and rerun."
  fi
  docker compose version >/dev/null 2>&1 || die "The Docker Compose plugin is missing (docker compose). Install docker-compose-plugin."
}

# ------------------------------------------------------------------ ports ---
port_busy() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null && exec 3>&- && return 0 || return 1; }

check_ports() {
  local busy=""
  for p in 5173 8090 8001; do
    if port_busy "$p"; then busy="$busy $p"; fi
  done
  [ -z "$busy" ] && return 0
  if curl -fsS http://localhost:5173 2>/dev/null | grep -q "Triage"; then
    return 0   # our own stack is already running on those ports
  fi
  warn "Port(s)${busy} already in use by something else."
  warn "Stop that process, or change the host ports in docker-compose.yml, then rerun."
}

# -------------------------------------------------------------------- env ---
ensure_env() {
  if [ ! -f backend/backend.env ]; then
    cp backend/backend.env.example backend/backend.env
    warn "Created backend/backend.env from the example (no LLM key yet)."
    warn "Add LLM_BASE_URL / LLM_API_KEY / LLM_MODEL to use a model, or set it later in Settings -> Model."
  fi
}

# ------------------------------------------------------------------ start ---
seed_if_empty() {
  local docs
  docs="$(curl -fsS http://localhost:8090/api/docs 2>/dev/null || echo '[]')"
  if [ "$docs" = "[]" ]; then
    say "Seeding demo architecture diagram and runbooks"
    curl -fsS -X POST http://localhost:8090/api/demo/seed >/dev/null && ok "Demo docs seeded"
  fi
}

links() {
  cat <<EOF

  ${BOLD}${GREEN}Triage is running${OFF}

  Dashboard   http://localhost:5173
  Injector    http://localhost:5173/injector.html
  Backend API http://localhost:8090
  Demo app    http://localhost:8001/checkout

  Break something: open the Injector and pick a scenario.
  Stop everything: ./run.sh down
EOF
}

do_up() {
  ensure_docker
  check_ports
  ensure_env

  if [ "${NO_BUILD:-0}" = "1" ]; then
    say "Starting the stack (no build)"
    docker compose up -d
  else
    say "Building and starting the stack (first run pulls images, takes a few minutes)"
    docker compose up -d --build
  fi

  say "Waiting for the backend to become healthy"
  local ready=0
  for _ in $(seq 1 90); do
    if curl -fsS http://localhost:8090/api/health >/dev/null 2>&1; then ready=1; break; fi
    sleep 2
  done
  [ "$ready" = "1" ] || die "Backend did not answer in time. Check: docker compose logs backend"
  ok "Backend healthy"

  seed_if_empty
  links
}

# ------------------------------------------------------------------ main ---
case "$ACTION" in
  up)       do_up ;;
  down)     ensure_docker; say "Stopping the stack"; docker compose down ;;
  restart)  ensure_docker; docker compose restart ;;
  logs)     ensure_docker; docker compose logs -f --tail=80 ;;
  status)   ensure_docker; docker compose ps ;;
  help|-h|--help) usage ;;
  *)        usage; exit 1 ;;
esac
