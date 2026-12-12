#!/usr/bin/env bash
# Smoke test for a deployed JobCopilot. Usage: scripts/smoke_test.sh https://your-site.example
# Needs only curl. It creates one throwaway account, checks the main paths and deletes the
# account again, so nothing is left behind. It never uploads a resume.
set -u
BASE="${1:?Usage: smoke_test.sh https://your-site.example}"
BASE="${BASE%/}"
JAR="$(mktemp)"; trap 'rm -f "$JAR"' EXIT
FAIL=0
check() { # name expected actual
  if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1 (wanted $2, got $3)"; FAIL=1; fi
}
code() { curl -s -o /dev/null -w '%{http_code}' --max-time 60 "$@"; }

check "web home loads"             200 "$(code "$BASE/")"
check "privacy note loads"         200 "$(code "$BASE/privacy")"
check "api is alive"               200 "$(code "$BASE/api/health")"
check "api reaches the database"   200 "$(code "$BASE/api/health/ready")"
check "feed needs sign-in"         401 "$(code "$BASE/api/internships")"
check "metrics are private"        404 "$(code "$BASE/api/metrics")"

EMAIL="smoke-$(date +%s)-$RANDOM@example.com"
SIGNUP="$(curl -s --max-time 60 -c "$JAR" -H 'Content-Type: application/json' \
  -d "{\"name\":\"Smoke Test\",\"email\":\"$EMAIL\",\"password\":\"Smoke-test-$RANDOM-pass\"}" "$BASE/api/auth/signup")"
CSRF="$(printf '%s' "$SIGNUP" | sed -n 's/.*"csrf_token":"\([^"]*\)".*/\1/p')"
if [ -z "$CSRF" ]; then echo "FAIL  sign-up (no csrf token returned)"; exit 1; fi
echo "ok    sign-up"
check "session cookie works"       200 "$(code -b "$JAR" "$BASE/api/me")"
check "write without CSRF is refused" 403 "$(code -b "$JAR" -X DELETE -H 'Content-Type: application/json' -d '{"confirm":"DELETE"}' "$BASE/api/account")"
check "export works"               200 "$(code -b "$JAR" "$BASE/api/account/export")"
check "account deletion works"     204 "$(code -b "$JAR" -X DELETE -H "X-CSRF-Token: $CSRF" -H 'Content-Type: application/json' -d '{"confirm":"DELETE"}' "$BASE/api/account")"
check "deleted session is refused" 401 "$(code -b "$JAR" "$BASE/api/me")"

[ "$FAIL" = 0 ] && echo "All smoke checks passed." || echo "Some smoke checks FAILED."
exit "$FAIL"
