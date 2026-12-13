# Security policy

This plugin streams your microphone to Google and can control your desktop, so
security reports are taken seriously.

**Please report vulnerabilities privately** through GitHub's
[private vulnerability reporting](https://github.com/juan-LARRAYA/omarchy-gemini-voice/security/advisories/new)
instead of a public issue. Include the version (commit), the steps to
reproduce and what an attacker could achieve. You should get an answer within
a week.

Typical in-scope problems: prompt injection that escapes `wrapUntrusted()`,
bypasses of the URL/SSRF guards, command or argument injection in any tool,
API key leaks (logs, child processes, runtime files) and anything that works
around the off-by-default flags.
