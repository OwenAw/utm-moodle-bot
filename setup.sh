#!/bin/sh
# Run "sh setup.sh" to set up the bot on macOS or Linux.
cd "$(dirname "$0")" || exit 1
if ! python3 -c "import sys; sys.exit(sys.version_info < (3, 9))" 2>/dev/null; then
    echo "Python 3.9 or newer is needed: https://www.python.org/downloads/"
    exit 1
fi
exec python3 moodle_bot.py setup
