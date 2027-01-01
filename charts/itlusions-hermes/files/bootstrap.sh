#!/bin/bash
# Sets up the Hermes profile, its plugins and Claude Code on the data volume. Runs at every pod start.
#
# Only what is missing is added. Profile files, .env values and sign-ins are never overwritten.
# Markers record what the chart did, so something the user removed or disabled stays that way.
# Every failure is a WARNING and the script exits 0, so the agent still starts.
set -uo pipefail

H=${HERMES_HOME:-/opt/data}
hermes=/opt/hermes/.venv/bin/hermes
failed=0

# The git token is only for the fetch: no other program started here inherits it.
git_auth=${PROFILE_GIT_AUTH:-}
unset PROFILE_GIT_AUTH

log() { echo "bootstrap: $*"; }
warn() { echo "WARNING: bootstrap: $*" >&2; failed=1; }

# Copies the profile distribution at the pinned ref to $1. The token reaches git through the
# environment, so it is not in any argument list, git config file or remote URL.
fetch_source() (
  set -e
  dest=$1
  work=$(mktemp -d)
  trap 'rm -rf "$work"' EXIT
  export GIT_TERMINAL_PROMPT=0
  if [ -n "$git_auth" ]; then
    export PROFILE_GIT_AUTH="$git_auth"
    host=$(printf '%s' "$PROFILE_REPOSITORY" | sed -E 's#^([a-z]+://[^/]+).*#\1#')
    export GIT_CONFIG_COUNT=2
    export GIT_CONFIG_KEY_0=credential.helper GIT_CONFIG_VALUE_0=
    export GIT_CONFIG_KEY_1="credential.$host.helper"
    export GIT_CONFIG_VALUE_1='!f() { test "$1" = get || return 0; printf "%s=%s\n" username x-access-token password "$PROFILE_GIT_AUTH"; }; f'
  fi
  git init -q "$work/repo"
  git -C "$work/repo" remote add origin "$PROFILE_REPOSITORY"
  timeout 180 git -C "$work/repo" fetch -q --depth 1 origin "$PROFILE_REF"
  git -C "$work/repo" checkout -q FETCH_HEAD
  src="$work/repo/$PROFILE_PATH"
  if [ ! -f "$src/distribution.yaml" ]; then
    echo "no distribution.yaml in '$PROFILE_PATH' at $PROFILE_REF" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$dest")"
  rm -rf "$dest.new"
  cp -R "$src" "$dest.new"
  rm -rf "$dest.new/.git" "$dest"
  mv "$dest.new" "$dest"
)

# Installs the profile when it is not there. The fetched distribution stays on the volume, so
# `hermes profile update` has a source to read; a new ref only refreshes that source.
setup_profile() {
  local source="$H/.chart-bootstrap/source/$PROFILE_NAME"
  local want="$PROFILE_REPOSITORY $PROFILE_PATH $PROFILE_REF"
  local have force=""
  have=$(cat "$source.ref" 2>/dev/null)
  # Left when the container was killed during an install, so the agent has not run since: redo it.
  [ -e "$source.installing" ] && force=--force

  if [ -e "$P" ] && [ -z "$force" ]; then
    if [ -z "$have" ]; then
      log "profile $PROFILE_NAME already exists and was not installed by the chart; left as is"
    elif [ "$have" != "$want" ]; then
      fetch_source "$source"
      if [ $? -ne 0 ]; then
        warn "could not fetch the new profile ref; profile $PROFILE_NAME is unchanged"
      else
        printf '%s\n' "$want" >"$source.ref"
        log "new profile source fetched. Apply it with: hermes profile update $PROFILE_NAME"
      fi
    else
      log "profile $PROFILE_NAME is installed"
    fi
    return
  fi

  if [ "$have" != "$want" ] || [ ! -f "$source/distribution.yaml" ]; then
    fetch_source "$source"
    if [ $? -ne 0 ]; then
      warn "could not fetch the profile; restart the pod to retry"
      return
    fi
    printf '%s\n' "$want" >"$source.ref"
  fi
  : >"$source.installing"
  if timeout 600 "$hermes" profile install "$source" --name "$PROFILE_NAME" -y $force </dev/null; then
    rm -f "$source.installing"
    log "profile $PROFILE_NAME installed"
  else
    # Remove what this run created, and the marker, so a later start never forces over a profile.
    [ -z "$force" ] && rm -rf "$P"
    rm -f "$source.installing"
    warn "profile install failed; restart the pod to retry"
  fi
}

# Prints the installed commit of a plugin, or nothing when it is not installed.
plugin_revision() {
  /opt/hermes/.venv/bin/python -I - "$P/plugins/.install-metadata.json" "$1" <<'PY'
import json, sys
try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        entries = json.load(handle)
except (OSError, ValueError):
    entries = {}
name = sys.argv[2]
for key, entry in entries.items():
    if name in (key, (entry.get("catalog") or {}).get("name"), entry.get("source")):
        print(entry.get("revision") or "unknown")
        break
PY
}

setup_plugins() {
  local name ref marker applied installed
  mkdir -p "$P/.chart-bootstrap/plugins" "$P/.chart-bootstrap/enabled"

  while read -r name ref; do
    [ -n "$name" ] || continue
    marker="$P/.chart-bootstrap/plugins/${name//[^A-Za-z0-9._-]/_}"
    applied=$(cat "$marker" 2>/dev/null)
    installed=$(plugin_revision "$name")
    if [ "$installed" = "$ref" ]; then
      printf '%s\n' "$ref" >"$marker"
    elif [ -n "$installed" ]; then
      # Moving a pin needs --force, which also overrides the plugin security scan: left to the user.
      warn "plugin $name is at $installed, the values pin $ref. Move it with: hermes -p $PROFILE_NAME plugins install $name --force --ref $ref"
    elif [ "$applied" = "$ref" ]; then
      log "plugin $name was removed after the chart installed it; not installed again"
    elif timeout 600 "$hermes" -p "$PROFILE_NAME" plugins install "$name" --ref "$ref" --enable --yes-deps </dev/null; then
      printf '%s\n' "$ref" >"$marker"
      log "plugin $name installed at $ref"
    else
      warn "could not install plugin $name; restart the pod to retry"
    fi
  done <<<"${PROFILE_PLUGINS:-}"

  # Enabled once: a plugin the user disables later stays disabled.
  while read -r name; do
    [ -n "$name" ] || continue
    marker="$P/.chart-bootstrap/enabled/${name//[^A-Za-z0-9._-]/_}"
    [ -e "$marker" ] && continue
    if timeout 120 "$hermes" -p "$PROFILE_NAME" plugins enable "$name" --no-allow-tool-override </dev/null; then
      : >"$marker"
    else
      warn "could not enable plugin $name"
    fi
  done <<<"${PROFILE_ENABLE_PLUGINS:-}"
}

# Adds the federated provider once. A changed port is followed only while the value is the chart's.
setup_federation() {
  local key=providers.anthropic-federated marker="$P/.chart-bootstrap/federation-url" current ok=1
  mkdir -p "$P/.chart-bootstrap"
  current=$("$hermes" -p "$PROFILE_NAME" config get "$key.base_url" 2>/dev/null) || current=""
  if [ -z "$current" ]; then
    "$hermes" -p "$PROFILE_NAME" config set "$key.base_url" "$FEDERATION_URL" &&
      "$hermes" -p "$PROFILE_NAME" config set "$key.api_mode" anthropic_messages &&
      "$hermes" -p "$PROFILE_NAME" config set "$key.api_key" federated-by-proxy || ok=0
  elif [ "$current" != "$FEDERATION_URL" ] && [ "$current" = "$(cat "$marker" 2>/dev/null)" ]; then
    "$hermes" -p "$PROFILE_NAME" config set "$key.base_url" "$FEDERATION_URL" || ok=0
  else
    return
  fi
  if [ "$ok" -eq 1 ]; then
    printf '%s\n' "$FEDERATION_URL" >"$marker"
  else
    warn "could not add the anthropic-federated provider to profile $PROFILE_NAME"
  fi
}

# Installed when missing or when the pinned version in the values changes.
setup_claude_code() {
  local prefix="$H/.npm-global" marker="$H/.chart-bootstrap/claude-code" link="$H/.local/bin/claude"
  local bin="$prefix/bin/claude"
  mkdir -p "$H/.chart-bootstrap" "$H/.local/bin"
  if [ "$(cat "$marker" 2>/dev/null)" != "$CLAUDE_CODE_VERSION" ] || [ ! -x "$bin" ]; then
    # --allow-scripts: without it npm skips the step that puts the binary in place.
    if npm_config_cache=/tmp/npm-cache npm_config_update_notifier=false \
      timeout 600 npm install -g --no-fund --no-audit --prefix "$prefix" \
      --allow-scripts=@anthropic-ai/claude-code "@anthropic-ai/claude-code@$CLAUDE_CODE_VERSION" &&
      "$bin" --version; then
      printf '%s\n' "$CLAUDE_CODE_VERSION" >"$marker"
    else
      warn "could not install Claude Code $CLAUDE_CODE_VERSION; restart the pod to retry"
    fi
    rm -rf /tmp/npm-cache
  else
    log "Claude Code $CLAUDE_CODE_VERSION is installed"
  fi
  if [ -x "$bin" ] && [ ! -e "$link" ] && [ ! -L "$link" ]; then
    ln -s "$bin" "$link" || warn "could not link $link"
  fi
}

# Adds KEY=value to an .env file only when the key is not in it.
env_default() {
  local file=$1 key=$2 value=$3
  grep -Eq "^[[:space:]]*(export[[:space:]]+)?$key=" "$file" 2>/dev/null && return 0
  (
    umask 077
    [ -s "$file" ] && [ -n "$(tail -c 1 "$file")" ] && echo >>"$file"
    printf '%s=%s\n' "$key" "$value" >>"$file"
  ) || warn "could not add $key to $file"
}

mkdir -p "$H/.chart-bootstrap"
P=""
if [ -n "${PROFILE_NAME:-}" ]; then
  P="$H/profiles/$PROFILE_NAME"
  setup_profile
fi

if [ -n "${CLAUDE_CODE_VERSION:-}" ]; then
  setup_claude_code
fi

if [ -n "$P" ] && [ ! -d "$P" ]; then
  warn "profile $PROFILE_NAME is not there: plugins and profile settings are skipped"
else
  if [ -n "$P" ]; then
    setup_plugins
    if [ -n "${FEDERATION_URL:-}" ]; then
      setup_federation
    fi
  fi
  # The gateway runs with HOME=/root, so Claude Code needs to be told where its sign-in is.
  if [ -n "${CLAUDE_CODE_VERSION:-}" ]; then
    home="${P:-$H}"
    mkdir -p "$home/home"
    env_default "$home/.env" CLAUDE_CONFIG_DIR "$home/home/.claude"
  fi
fi

if [ "$failed" -ne 0 ]; then
  log "finished with warnings; the agent starts anyway"
else
  log "done"
fi
exit 0
