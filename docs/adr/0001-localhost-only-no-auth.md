# Localhost-only, with no authentication or rate limiting

weather-bot runs only on the owner's laptop, with its port bound to 127.0.0.1, and Members use it in that laptop's browser. Nobody else can reach it, so it has no passcode and no per-IP rate limit. Claude spending is capped only by the monthly limit set in the Anthropic Console.

## Consequences

Putting weather-bot online, even on the home network, would mean bringing back authentication, a rate limit and HTTPS. Browsers only allow location access on localhost or over HTTPS, so without HTTPS the browser-location default would stop working.
