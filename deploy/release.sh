#!/usr/bin/env bash
# Runs on the server in /opt/calorize. Usage: release.sh deploy <tag> | release.sh rollback
set -euo pipefail
cd /opt/calorize
COMPOSE="docker compose -f docker-compose.prod.yml"

set_tag() {
  if grep -q '^IMAGE_TAG=' .env; then
    sed -i "s|^IMAGE_TAG=.*|IMAGE_TAG=$1|" .env
  else
    echo "IMAGE_TAG=$1" >> .env
  fi
}

current_tag() {
  local t
  t=$(grep '^IMAGE_TAG=' .env | tail -n1 | cut -d= -f2- || true)
  if [ -z "$t" ]; then
    local id
    id=$($COMPOSE ps -q app 2>/dev/null | head -n1 || true)
    [ -n "$id" ] && t=$(docker inspect --format '{{.Config.Image}}' "$id" | sed 's/.*://')
  fi
  echo "$t"
}

case "${1:-}" in
  deploy)
    tag="${2:?tag required}"
    current_tag > .previous-tag
    echo "Previous tag: $(cat .previous-tag || true)"
    set_tag "$tag"
    $COMPOSE pull app
    $COMPOSE up -d --remove-orphans
    ;;
  rollback)
    prev=$(cat .previous-tag 2>/dev/null || true)
    if [ -z "$prev" ]; then
      echo "No previous tag recorded (first deployment); nothing to roll back to."
      exit 0
    fi
    echo "Rolling back to $prev"
    set_tag "$prev"
    $COMPOSE up -d --remove-orphans
    ;;
  *)
    echo "usage: $0 deploy <tag> | rollback" >&2
    exit 2
    ;;
esac
