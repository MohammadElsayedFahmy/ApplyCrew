# Security

ApplyCrew drives a browser that is signed in to your accounts, so security reports matter a lot.

## Reporting a problem

Please don't open a public issue for a security problem. Use **Security → Report a vulnerability** on this repository instead. Only the maintainer sees it.

Say what you found, how to reproduce it, and what someone could do with it. You'll get an answer as soon as it has been looked at, and credit in the changelog if you'd like it.

## What counts

- A way for a web page, email or job post to make the agents act on its instructions
- A way to reach the control panel, terminals or the crew's browser from outside your computer or from inside the container
- Anything that leaks a CV, profile, sign-in or API key

Only the latest version is supported. Update with `git pull` and `docker compose up -d --build`.
