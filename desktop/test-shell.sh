#!/bin/sh
# Login shell of the tests: prints a greeting, then knows one more folder.
echo "Welcome"
PATH="/opt/agents/bin:/usr/bin"
eval "$2"
