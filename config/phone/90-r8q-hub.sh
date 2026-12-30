#!/bin/sh
# Only the operator's interactive SSH login. Zero returns to the normal shell.
case $- in
    *i*)
        if [ -n "${SSH_TTY-}" ] && [ -t 0 ] && [ -t 1 ] &&
           [ -z "${TMUX-}" ] && [ -z "${SSH_ORIGINAL_COMMAND-}" ] &&
           [ "$(id -un)" = operator ] && [ -x /usr/local/bin/hub ]; then
            /usr/local/bin/hub || :
        fi
        ;;
esac
