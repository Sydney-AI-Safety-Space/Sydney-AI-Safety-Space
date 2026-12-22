#!/usr/bin/env bash
# Checks that the contact form on the live site can send a message.
#
# It reads the form's address from the page, then opens that address, which
# says whether a message would be sent now. That sends none, so this emails
# nobody, and asking again is harmless. It does not show that an email reaches
# the inbox.
#
# The last line of output starts with the result:
#   OK           ready, and answered before the page would have said it was slow
#   SLOW         ready, but later than that
#   UNREADABLE   ready, but our page would not be allowed to read the answer
#   NOT WORKING  no such answer: refused, unreachable, or something else there
#   NOT TESTED   no contact form on the page
# One OK in three tries is enough. Without one, the last try decides.
# Exits 0 for OK, 1 for the rest. See "Contact Form" in CLAUDE.md.
set -euo pipefail

SITE_URL="${SITE_URL:-https://sydneyaisafetyspace.org/}"
# In seconds, the same as SLOW_AFTER and GIVE_UP_AFTER in the page script.
SLOW_AFTER="${SLOW_AFTER:-15}"
GIVE_UP_AFTER="${GIVE_UP_AFTER:-60}"
ATTEMPTS="${ATTEMPTS:-3}"
RETRY_DELAY="${RETRY_DELAY:-30}"
ORIGIN="https://sydneyaisafetyspace.org"

finish() {
    echo "$1: $2"
    [[ "$1" == OK ]]
    exit
}

# Retried, so one blip in GitHub Pages does not raise a week-long alarm.
page=$(curl --fail --silent --show-error --location --max-time 30 \
    --retry 2 --retry-all-errors "$SITE_URL") ||
    finish "NOT TESTED" "could not load $SITE_URL"

# The first <form class="contact-form"> on the page, whatever order its
# attributes are in.
action=$(python3 -c '
import sys
from html.parser import HTMLParser

class FormFinder(HTMLParser):
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form" and "contact-form" in (attrs.get("class") or "").split():
            print(attrs.get("action") or "")
            raise SystemExit

FormFinder().feed(sys.stdin.read())
' <<<"$page")

[[ -n "$action" ]] ||
    finish "NOT TESTED" "$SITE_URL has no <form class=\"contact-form\"> with an action"
echo "Form posts to $action"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

for attempt in $(seq 1 "$ATTEMPTS"); do
    (( attempt == 1 )) || sleep "$RETRY_DELAY"
    : >"$work/body"
    : >"$work/headers"
    timing=$(curl --silent --show-error --proto '=http,https' --max-time "$GIVE_UP_AFTER" \
        --header "Origin: $ORIGIN" \
        --output "$work/body" --dump-header "$work/headers" --stderr "$work/error" \
        --write-out '%{http_code} %{time_total}' "$action") || true
    read -r code seconds <<<"$timing"
    ready=$(jq -r 'objects | .ready == true' "$work/body" 2>/dev/null) || true
    # A browser lets our page read the answer only if this header names our
    # site, or any site.
    readable=$(tr -d '\r' <"$work/headers" |
        sed -n 's/^access-control-allow-origin: *//Ip')
    # One line of what came back: outside text, bound for a GitHub issue.
    answer=$(head -c 300 "$work/body" | tr -s '[:cntrl:]' ' ')
    result="HTTP $code after $seconds s: ${answer:-$(tr -s '[:cntrl:]' ' ' <"$work/error")}"

    if [[ "$code" != 200 || "$ready" != true ]]; then
        verdict="NOT WORKING"
    elif [[ "$readable" != "$ORIGIN" && "$readable" != "*" ]]; then
        verdict="UNREADABLE"
    elif (( ${seconds%.*} >= SLOW_AFTER )); then
        verdict="SLOW"
    else
        verdict="OK"
    fi
    echo "Attempt $attempt of $ATTEMPTS, $verdict: $result"
    [[ "$verdict" != OK ]] || break
done

finish "$verdict" "$result"
