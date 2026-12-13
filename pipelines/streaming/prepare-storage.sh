#!/bin/sh
set -eu

prepare_directory() {
    if [ -L "$1" ]; then
        printf 'Storage directory must not be a symlink: %s\n' "$1" >&2
        exit 1
    fi
    mkdir -p -- "$1"
    if ! gosu spark sh -c '[ -r "$1" ] && [ -w "$1" ] && [ -x "$1" ]' sh "$1"; then
        chown spark:spark -- "$1"
        chmod u+rwx -- "$1"
    fi
}

case "${1:-}" in
    streaming)
        prepare_directory /opt/ivy
        prepare_directory /checkpoints
        prepare_directory /checkpoints/simulation-events-v1
        prepare_directory /storage/raw/simulation-events-v1
        prepare_directory /storage/quarantine/simulation-events-v1
        ;;
    weather)
        prepare_directory /storage/raw/weather
        prepare_directory /storage/quarantine/weather
        ;;
    *)
        printf 'Expected streaming or weather storage mode.\n' >&2
        exit 2
        ;;
esac

shift
exec gosu spark "$@"
